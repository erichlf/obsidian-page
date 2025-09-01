"""Markdown and Obsidian syntax support."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from markdown_it import MarkdownIt
from markdown_it.token import Token
from mdit_py_plugins.anchors import anchors_plugin
from markdown_it.common.utils import escapeHtml

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.S)


@dataclass
class Document:
    frontmatter: dict
    body: str


def parse_document(path: Path) -> Document:
    text = path.read_text(encoding="utf-8")
    match = FRONTMATTER_RE.match(text)
    if not match:
        return Document({}, text)
    frontmatter = yaml.safe_load(match.group(1)) or {}
    return Document(frontmatter, text[match.end() :])


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_-]+", "-", text) or "section"


def _wikilink(state, silent: bool) -> bool:
    src = state.src
    pos = state.pos
    embed = src.startswith("![[", pos)
    if not embed and not src.startswith("[[", pos):
        return False
    start = pos + (3 if embed else 2)
    end = src.find("]]", start)
    if end == -1 or "\n" in src[start:end]:
        return False
    inner = src[start:end]
    target, _, alias = inner.partition("|")
    target = target.strip()
    if not target:
        return False
    resolve = state.env.get("resolve")
    href = resolve(target) if resolve else None
    if not href:
        href = "/" + slugify(target) + "/"
    if not silent:
        open_token = state.push("link_open", "a", 1)
        open_token.attrs = {"href": href}
        if embed:
            open_token.attrSet("class", "embed")
        text = state.push("text", "", 0)
        text.content = (alias or target).strip()
        state.push("link_close", "a", -1)
    state.pos = end + 2
    return True


def _highlight(state, silent: bool) -> bool:
    src = state.src
    pos = state.pos
    if not src.startswith("==", pos):
        return False
    end = src.find("==", pos + 2)
    if end == -1 or "\n" in src[pos + 2 : end]:
        return False
    if not silent:
        state.push("mark_open", "mark", 1)
        text = state.push("text", "", 0)
        text.content = src[pos + 2 : end]
        state.push("mark_close", "mark", -1)
    state.pos = end + 2
    return True


def _comment(state, silent: bool) -> bool:
    src = state.src
    pos = state.pos
    if not src.startswith("%%", pos):
        return False
    end = src.find("%%", pos + 2)
    if end == -1:
        return False
    if not silent:
        token = state.push("text", "", 0)
        token.content = ""
    state.pos = end + 2
    return True


def _render_fence(self, tokens: list[Token], idx: int, options, env) -> str:
    token = tokens[idx]
    info = token.info.strip().split()[0] if token.info.strip() else ""
    lang = re.sub(r"[^\w+-]", "", info)
    code = escapeHtml(token.content)
    return f'<pre class="src src-{lang}">{code}</pre>\n'


CALLOUT_RE = re.compile(
    r"<blockquote>\s*<p>\[!(\w+)\][ \t]*([^\n<]*)\n?(.*?)</p>\s*</blockquote>",
    re.S,
)


def _callouts(html_text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        kind = match.group(1).lower()
        title = match.group(2).strip() or kind.capitalize()
        body = match.group(3).strip()
        return (
            f'<div class="callout callout-{kind}">'
            f'<p class="callout-title">{html.escape(title)}</p>'
            f"<p>{body}</p></div>"
        )

    return CALLOUT_RE.sub(replace, html_text)


URL_RE = re.compile(r"https?://[^\s<>\"]+")


def _link_bare_urls(state) -> None:
    """Turn bare http(s) URLs into links, matching org export.

    Only absolute URLs; org did not linkify bare domains or emails, and
    URLs inside existing links or code spans are left alone.
    """
    tokens = state.tokens
    if not any(t.type == "text" and "http" in t.content for t in tokens):
        return
    out: list[Token] = []
    link_level = 0
    for token in tokens:
        if token.type == "link_open":
            link_level += 1
        elif token.type == "link_close":
            link_level -= 1
        if token.type != "text" or link_level:
            out.append(token)
            continue
        content = token.content
        pos = 0
        for match in URL_RE.finditer(content):
            url = match.group(0).rstrip(".,;:!?)\"'")
            if len(url) <= 8:
                continue
            if match.start() > pos:
                before = Token("text", "", 0)
                before.content = content[pos : match.start()]
                out.append(before)
            open_token = Token("link_open", "a", 1)
            open_token.attrs = {"href": url}
            out.append(open_token)
            text = Token("text", "", 0)
            text.content = url
            out.append(text)
            out.append(Token("link_close", "a", -1))
            pos = match.start() + len(url)
        if pos < len(content):
            rest = Token("text", "", 0)
            rest.content = content[pos:]
            out.append(rest)
    state.tokens[:] = out


LI_PRE_RE = re.compile(
    r'<li>((?:(?!</li>|<p>).)*?)(<pre class="src [^>]*">)', re.S
)


def _list_pre_paragraphs(html_text: str) -> str:
    """Wrap a list item's leading text in <p> when a code block follows.

    Org exports such an item as a paragraph plus the block while keeping the
    rest of the list tight; CommonMark has no per-item equivalent.
    """

    def replace(match: re.Match[str]) -> str:
        lead = match.group(1).strip()
        if not lead:
            return match.group(0)
        return f"<li>\n<p>{lead}</p>\n{match.group(2)}"

    return LI_PRE_RE.sub(replace, html_text)


def make_markdown(resolve=None) -> MarkdownIt:
    md = MarkdownIt("default", {"html": True, "typographer": False})
    md.inline.ruler.before("link", "wikilink", _wikilink)
    md.inline.ruler2.push("bare_urls", _link_bare_urls)
    md.inline.ruler.before("emphasis", "highlight", _highlight)
    md.inline.ruler.before("emphasis", "obsidian_comment", _comment)
    md.add_render_rule("fence", _render_fence)
    md.add_render_rule("heading_open", _render_heading_open)
    md.use(anchors_plugin, min_level=1, max_level=6, slug_func=slugify)
    return md


def number_headings(tokens: list[Token]) -> None:
    """Store org-style section numbers ("1.", "1.1.") on heading tokens."""
    levels = [int(token.tag[1:]) for token in tokens if token.type == "heading_open"]
    if not levels:
        return
    base = min(levels)
    counts: list[int] = []
    for token in tokens:
        if token.type != "heading_open":
            continue
        index = int(token.tag[1:]) - base
        counts = counts[: index + 1]
        while len(counts) <= index:
            counts.append(0)
        counts[index] += 1
        token.meta["number"] = ".".join(str(count) for count in counts) + "."


def _render_heading_open(self, tokens: list[Token], idx: int, options, env) -> str:
    token = tokens[idx]
    rendered = self.renderToken(tokens, idx, options, env)
    number = token.meta.get("number")
    if not number:
        return rendered
    return f'{rendered}<span class="section-number-{token.tag[1:]}">{number}</span> '


def render(
    md: MarkdownIt, body: str, resolve=None, number_sections: bool = False
) -> str:
    env = {"resolve": resolve} if resolve else {}
    tokens = md.parse(body, env)
    if number_sections:
        number_headings(tokens)
    html_text = md.renderer.render(tokens, md.options, env)
    html_text = re.sub(r'<a href="mailto:[^"]*">(.*?)</a>', r"\1", html_text)
    html_text = _list_pre_paragraphs(html_text)
    return _callouts(html_text)


def render_inline(md: MarkdownIt, text: str) -> str:
    return md.renderInline(text)


def strip_markup(md: MarkdownIt, text: str) -> str:
    rendered = md.renderInline(text)
    plain = re.sub(r"<[^>]+>", "", rendered)
    return html.unescape(plain).strip()


def excerpt(md: MarkdownIt, body: str, limit: int = 200) -> str:
    tokens = md.parse(body, {})
    for i, token in enumerate(tokens):
        if token.type == "paragraph_open" and i + 1 < len(tokens):
            plain = strip_markup(md, tokens[i + 1].content)
            if len(plain) > limit:
                plain = plain[:limit].rsplit(" ", 1)[0] + "…"
            return plain
    return ""


def toc(md: MarkdownIt, body: str, number: bool = False) -> str:
    tokens = md.parse(body, {})
    items: list[tuple[int, str, str]] = []
    for i, token in enumerate(tokens):
        if token.type != "heading_open":
            continue
        level = int(token.tag[1:])
        text = tokens[i + 1].content
        items.append((level, slugify(text), strip_markup(md, text)))
    if not items:
        return ""
    numbers: dict[int, str] = {}
    if number:
        numbered = [token for token in tokens if token.type == "heading_open"]
        number_headings(numbered)
        for index, token in enumerate(numbered):
            numbers[index] = token.meta["number"]
    base = min(level for level, _, _ in items)
    out = [
        '<div id="table-of-contents" role="doc-toc">',
        "<h2>Table of Contents</h2>",
        '<div id="text-table-of-contents" role="doc-toc">',
    ]
    current = base
    out.append("<ul>")
    for position, (level, anchor, text) in enumerate(items):
        while level > current:
            out.append("<ul>")
            current += 1
        while level < current:
            out.append("</li></ul>")
            current -= 1
        if out[-1].startswith("<li>"):
            out.append("</li>")
        prefix = f"{numbers[position]} " if numbers else ""
        out.append(
            f'<li><a href="#{anchor}">{html.escape(prefix + text)}</a>'
        )
    out.append("</li>")
    while current > base:
        out.append("</ul>")
        current -= 1
    out.append("</ul></div></div>")
    return "\n".join(out)
