#!/usr/bin/env python3
"""One-time migration from the org-based vault to CommonMark frontmatter.

Reads the old org snapshot from git to recover permalinks, dates, and TOC
settings, converts org bodies to CommonMark, and adds the frontmatter fields
that obsidian-page needs.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import textwrap
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n?", re.S)
TITLE_RE = re.compile(r"^#\+TITLE:\s*(.*?)\s*$", re.M)
URI_RE = re.compile(r"^#\+URI:\s*(.*?)\s*$", re.M)
DATE_RE = re.compile(r"^#\+DATE:\s*(.*?)\s*$", re.M)
OPTIONS_RE = re.compile(r"^#\+OPTIONS:\s*(.*?)\s*$", re.M)
DESCRIPTION_RE = re.compile(r"^#\+DESCRIPTION:\s*(.*?)\s*$", re.M)
KEYWORDS_RE = re.compile(r"^#\+KEYWORDS:\s*(.*?)\s*$", re.M)
TAGS_RE = re.compile(r"^#\+TAGS:\s*(.*?)\s*$", re.M)
HEADING_RE = re.compile(r"^(\*+)\s+(.*)$", re.M)
ISO_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")


@dataclass
class OldPage:
    path: str
    title: str
    uri: str | None
    date: str | None
    toc: bool
    number: bool
    description: str | None
    keywords: str | None
    tags: tuple[str, ...]


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def normalize_title(title: str) -> str:
    return " ".join(title.split())


def tag_slug(tag: str) -> str:
    return re.sub(r"[^\w-]+", "-", tag.strip().lower()).strip("-") or "tag"


def prefer_old_tags(tags: list[str], old_tags: tuple[str, ...]) -> list[str]:
    """Use the org spelling for tags the Obsidian conversion hyphenated."""
    by_slug = {tag_slug(tag): tag for tag in old_tags}
    out: list[str] = []
    for tag in tags:
        tag = by_slug.get(tag_slug(str(tag)), str(tag))
        if tag not in out:
            out.append(tag)
    return out


def category_for(path: Path) -> str:
    if path.name == "index.md":
        return "index"
    if path.name == "about.md":
        return "about"
    return path.parts[0]


def repair_frontmatter(text: str) -> str:
    """Turn a bare tag line into a list item before parsing.

    Seven files have a tag with a space on a line without "- ", which makes
    the frontmatter invalid YAML.
    """
    match = FRONTMATTER_RE.match(text)
    if not match:
        return text
    out: list[str] = []
    in_tags = False
    for line in match.group(1).splitlines():
        if re.match(r"^\s*-\s+", line):
            out.append(line)
        elif re.match(r"^[A-Za-z_-]+:", line):
            in_tags = line.split(":", 1)[0].strip() == "tags"
            out.append(line)
        elif in_tags and line.strip():
            out.append(f"  - {line.strip()}")
        else:
            out.append(line)
    return f"---\n{chr(10).join(out)}\n---\n" + text[match.end() :]


def parse_frontmatter(text: str) -> tuple[dict, str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    return yaml.safe_load(match.group(1)) or {}, text[match.end() :]


def load_old_pages(repo: Path, ref: str) -> dict[tuple[str, str], OldPage]:
    pages: dict[tuple[str, str], OldPage] = {}
    names = git(repo, "ls-tree", "-r", "--name-only", ref).splitlines()
    for name in names:
        if not name.endswith(".org"):
            continue
        text = git(repo, "show", f"{ref}:{name}")
        title_match = TITLE_RE.search(text)
        if not title_match:
            continue
        title = normalize_title(title_match.group(1))
        uri_match = URI_RE.search(text)
        date_match = DATE_RE.search(text)
        options_match = OPTIONS_RE.search(text)
        description_match = DESCRIPTION_RE.search(text)
        keywords_match = KEYWORDS_RE.search(text)
        tags_match = TAGS_RE.search(text)
        tags = (
            tuple(
                tag.strip()
                for tag in re.split(r"[:,]+", tags_match.group(1))
                if tag.strip()
            )
            if tags_match
            else ()
        )
        toc = True
        number = True
        if options_match:
            options = options_match.group(1)
            if re.search(r"\btoc:nil\b", options):
                toc = False
            if re.search(r"\bnum:nil\b", options):
                number = False
        category = (
            "index"
            if name == "index.org"
            else "about"
            if name == "about.org"
            else name.split("/")[0]
        )
        key = (category, title)
        page = OldPage(
            path=name,
            title=title,
            uri=uri_match.group(1) if uri_match else None,
            date=date_match.group(1) if date_match else None,
            toc=toc,
            number=number,
            description=description_match.group(1) if description_match else None,
            keywords=keywords_match.group(1) if keywords_match else None,
            tags=tags,
        )
        if key in pages:
            raise SystemExit(f"duplicate old page for {key}: {pages[key].path}, {name}")
        pages[key] = page
    return pages


def slugify(text: str) -> str:
    text = re.sub(r"[.!?'\"]", "", text)
    return re.sub(r"[ .,:;/\\]+", "-", text).lower()


def expand_uri(uri: str, date: str | None, title: str) -> str:
    match = ISO_DATE_RE.search(date or "")
    if match:
        year, month, day = match.group(1).split("-")
    else:
        year = month = day = ""
    expanded = (
        uri.replace("%y", year)
        .replace("%m", month)
        .replace("%d", day)
        .replace("%t", slugify(title))
    )
    if not expanded.startswith("/"):
        expanded = "/" + expanded
    if not expanded.endswith("/"):
        expanded += "/"
    return expanded


def first_added(repo: Path, path: str, ref: str | None = None) -> str | None:
    args = ["log"]
    if ref:
        args.append(ref)
    args += ["--follow", "--diff-filter=A", "--format=%cs", "--", path]
    dates = git(repo, *args).splitlines()
    return dates[-1] if dates else None


def convert_inline(text: str) -> str:
    protected: list[str] = []

    def protect(value: str) -> str:
        protected.append(value)
        return f"\x00{len(protected) - 1}\x00"

    text = re.sub(r"`[^`\n]+`", lambda m: protect(m.group(0)), text)
    text = re.sub(r"~~([^~\n]+)~", lambda m: protect(f"`~{m.group(1)}`"), text)
    text = re.sub(r"~([^~\n]+)~", lambda m: protect(f"`{m.group(1)}`"), text)
    text = re.sub(r"=([^=\n]+)=", lambda m: protect(f"`{m.group(1)}`"), text)
    text = text.replace("---", "\u2014").replace("--", "\u2013")
    text = re.sub(r"\[\[([^\]]+)\]\[([^\]]+)\]\]", r"[\2](\1)", text)

    def restore(match: re.Match[str]) -> str:
        return protected[int(match.group(1))]

    return re.sub(r"\x00(\d+)\x00", restore, text)


def normalize_item(line: str) -> str:
    """Normalize list markers the way org renders them.

    Bullets padded with many spaces collapse to one space, and ordered
    items always start at 1 so a list interrupted by a paragraph can start
    again, matching org's export of each list separately.
    """
    match = re.match(r"^(\s*)([-+*])\s{2,}(\S.*)$", line)
    if match:
        marker = "-" if match.group(2) in "+*" else match.group(2)
        return f"{match.group(1)}{marker} {match.group(3)}"
    match = re.match(r"^(\s*)\d+([.)])\s+(\S.*)$", line)
    if match:
        return f"{match.group(1)}1{match.group(2)} {match.group(3)}"
    return line


def item_content_indent(line: str) -> int | None:
    match = re.match(r"^(\s*)([-+*]|\d+[.)])([ \t]+)", line)
    if not match:
        return None
    return len(match.group(1)) + len(match.group(2)) + len(match.group(3))


def org_to_markdown(body: str) -> str:
    lines = body.replace("\r\n", "\n").splitlines()
    out: list[str] = []
    src: list[str] = []
    in_src = in_quote = False
    src_lang = ""
    src_indent = 0
    prev_item = False
    list_indent: int | None = None

    for line in lines:
        begin_src = re.match(r"^\s*#\+BEGIN_SRC\s*(\S*)", line, re.I)
        begin_quote = re.match(r"^\s*#\+BEGIN_QUOTE\b", line, re.I)
        end_block = re.match(r"^\s*#\+END_(SRC|QUOTE)\b", line, re.I)

        if begin_src:
            in_src = True
            src = []
            src_lang = begin_src.group(1)
            src_indent = len(line) - len(line.lstrip())
            prev_item = False
            continue
        if in_src:
            if end_block:
                in_src = False
                indent = (
                    list_indent
                    if list_indent is not None and src_indent >= list_indent
                    else 0
                )
                if indent:
                    pad = " " * indent
                    out.append(f"{pad}```{src_lang}")
                else:
                    pad = ""
                    out.append(f"```{src_lang}")
                for code in textwrap.dedent("\n".join(src)).splitlines():
                    out.append(f"{pad}{code}" if code else "")
                out.append(f"{pad}```")
            else:
                src.append(line)
            continue
        if begin_quote:
            in_quote = True
            prev_item = False
            continue
        if in_quote:
            if end_block:
                in_quote = False
                out.append("")
            else:
                out.append(f"> {normalize_item(line)}" if line else ">")
            continue

        heading = HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            out.append("")
            out.append(f"{'#' * (level + 1)} {convert_inline(heading.group(2))}")
            out.append("")
            prev_item = False
            list_indent = None
            continue

        if line.strip() == ":":
            out.append("")
            out.append('<pre class="example">')
            out.append("")
            out.append("</pre>")
            out.append("")
            prev_item = False
            continue

        is_item = bool(re.match(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]", line))
        if (
            prev_item
            and line.strip()
            and not line[:1].isspace()
            and not is_item
            and not line.startswith("|")
        ):
            out.append("")
        normalized = normalize_item(line)
        out.append(convert_inline(normalized))
        prev_item = is_item
        if is_item:
            list_indent = item_content_indent(normalized)
        elif line.strip() and not line[:1].isspace():
            list_indent = None

    text = "\n".join(out)
    # Org keeps a list tight even when a blank line separates two items;
    # markdown treats that as a loose list, so drop such separators.
    text = re.sub(
        r"(?m)(^[ \t]*(?:[-*+]|\d+[.)])[ \t].*)\n\n(?=[ \t]*(?:[-*+]|\d+[.)])[ \t])",
        r"\1\n",
        text,
    )
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip("\n") + "\n"


def migrate(vault: Path, repo: Path, ref: str, write: bool) -> dict:
    old_pages = load_old_pages(repo, ref)
    report: dict = {"pages": [], "missing": []}
    used: set[tuple[str, str]] = set()

    for path in sorted(vault.rglob("*.md")):
        rel = path.relative_to(vault)
        if any(part.startswith(".") for part in rel.parts) or rel.name == "README.md":
            continue
        original = path.read_text()
        text = repair_frontmatter(original)
        frontmatter, body = parse_frontmatter(text)
        title = normalize_title(str(frontmatter.get("title", "")))
        if not title:
            continue
        category = category_for(rel)
        key = (category, title)
        old = old_pages.get(key)
        if old is None:
            report["missing"].append({"path": str(rel), "key": list(key)})
            continue
        used.add(key)

        if category == "index":
            permalink = "/"
        elif category == "about":
            permalink = "/about/"
        else:
            if not old.uri:
                report["missing"].append({"path": str(rel), "reason": "no #+URI"})
                continue
            permalink = expand_uri(old.uri, old.date, title)

        if category == "recipes":
            # The subrepo history does not include the recipes repository's
            # commits, but each recipe's #+DATE is the day it was added there.
            match = ISO_DATE_RE.search(old.date or "")
            updated = match.group(1) if match else ""
        else:
            added = [
                date
                for date in (
                    first_added(repo, str(rel)),
                    first_added(repo, old.path, ref),
                )
                if date
            ]
            updated = min(added) if added else ""
        has_heading = bool(HEADING_RE.search(body))
        frontmatter["category"] = category
        frontmatter["permalink"] = permalink
        frontmatter["sort-key"] = old.path
        if old.description:
            frontmatter["description"] = old.description
        if old.keywords:
            frontmatter["keywords"] = old.keywords
        if updated:
            frontmatter["updated"] = updated
        if old.toc and has_heading:
            frontmatter["toc"] = True
        if old.number and has_heading:
            frontmatter["number-sections"] = True

        tags = prefer_old_tags(list(frontmatter.get("tags") or []), old.tags)
        if tags:
            frontmatter["tags"] = tags

        if old.description:
            lines = body.lstrip("\n").split("\n", 1)
            if lines[0].strip() == old.description.strip() and len(lines) > 1:
                body = lines[1].lstrip("\n")

        new_body = org_to_markdown(body)
        dumped = yaml.safe_dump(
            frontmatter,
            sort_keys=False,
            allow_unicode=True,
            default_flow_style=False,
        )
        new_text = f"---\n{dumped}---\n\n{new_body}"
        changed = new_text != original
        report["pages"].append(
            {
                "path": str(rel),
                "title": title,
                "category": category,
                "permalink": permalink,
                "updated": updated,
                "old_path": old.path,
                "changed": changed,
            }
        )
        if write and changed:
            path.write_text(new_text)

    report["unused_old"] = sorted(
        f"{old.path} ({key[0]}: {key[1]})"
        for key, old in old_pages.items()
        if key not in used and key not in {("index", "Index")}
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path, help="markdown vault to migrate")
    parser.add_argument(
        "--git-repo",
        type=Path,
        required=True,
        help="repository holding the old org history and the vault paths",
    )
    parser.add_argument("--old-ref", default="f9a7efb^", help="old org snapshot")
    parser.add_argument("--write", action="store_true", help="write changes")
    parser.add_argument("--report", type=Path, help="write a JSON report")
    args = parser.parse_args()

    report = migrate(args.vault, args.git_repo, args.old_ref, args.write)
    print(
        f"{len(report['pages'])} pages, "
        f"{sum(p['changed'] for p in report['pages'])} changed, "
        f"{len(report['missing'])} unresolved"
    )
    for page in report["pages"]:
        mark = "*" if page["changed"] else " "
        print(
            f"{mark} {page['category']:<7} {page['permalink']:<52} "
            f"{page['updated']}  {page['path']}"
        )
    for missing in report["missing"]:
        print("MISSING", missing, file=sys.stderr)
    for unused in report["unused_old"]:
        print("UNUSED", unused, file=sys.stderr)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    return 1 if report["missing"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
