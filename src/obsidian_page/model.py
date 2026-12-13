"""Site model: pages, categories, tags, indexes, and feeds."""

from __future__ import annotations

import datetime as dt
import html
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config
from .markdown import (
    Document,
    make_markdown,
    parse_document,
    render,
    slugify,
    strip_markup,
    toc as build_toc,
)

ISO_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


@dataclass
class Page:
    source: Path
    rel: str
    frontmatter: dict
    body: str
    category: str
    permalink: str = "/"
    title: str = ""
    author: str = ""
    email: str = ""
    date: str = ""
    updated: str = ""
    tags: list[str] = field(default_factory=list)
    description: str = ""
    keywords: str = ""
    content: str = ""
    attachments: dict[str, Path] = field(default_factory=dict)

    @property
    def output_path(self) -> str:
        if self.permalink == "/":
            return "index.html"
        return self.permalink.strip("/") + "/index.html"

    @property
    def is_published(self) -> bool:
        return self.frontmatter.get("share", True) is not False


def as_date(value) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    match = ISO_DATE_RE.search(str(value or ""))
    if not match:
        return None
    return dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))


def iso_date(value) -> str:
    date = as_date(value)
    return date.isoformat() if date else ""


def tag_slug(tag: str) -> str:
    return re.sub(r"[^\w-]+", "-", tag.strip().lower()).strip("-") or "tag"


def giscus_flag(value, default: str) -> str:
    """Giscus expects "0"/"1", but TOML users write true/false."""
    if value is None:
        return default
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value)


class Title(str):
    """A string that also answers to .title inside a mustache section.

    The themes render {{#title}}<h1>{{title}}</h1>{{/title}}. With a plain
    string, chevron resolves the inner name against the string and finds
    str.title instead of the page title.
    """

    @property
    def title(self) -> str:
        return str(self)


def git_date(root: Path, rel: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "log", "-1", "--format=%cs", "--", rel],
            capture_output=True,
            text=True,
        )
    except OSError:
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def normalize_permalink(value: str) -> str:
    value = "/" + value.strip("/") + "/"
    return "/" if value == "//" else value


def expand_uri(template: str, date: str, title: str, source: Path) -> str:
    parsed = as_date(date)
    values = {
        "%y": parsed.strftime("%Y") if parsed else "",
        "%m": parsed.strftime("%m") if parsed else "",
        "%d": parsed.strftime("%d") if parsed else "",
        "%t": slugify(title),
        "%f": source.stem + ".html",
    }
    for token, replacement in values.items():
        template = template.replace(token, replacement)
    return normalize_permalink(template)


def is_page(path: Path, vault: Path) -> bool:
    rel = path.relative_to(vault)
    if any(part.startswith(".") for part in rel.parts):
        return False
    return not (rel == Path("README.md") or rel.name.startswith("."))


def load_pages(config: Config) -> list[Page]:
    pages: list[Page] = []
    for path in sorted(config.root.rglob("*.md")):
        if not is_page(path, config.root):
            continue
        document: Document = parse_document(path)
        frontmatter = document.frontmatter
        if frontmatter.get("share", True) is False:
            continue
        rel = str(path.relative_to(config.root))
        parts = path.relative_to(config.root).parts
        category = frontmatter.get("category") or (
            "index"
            if path.name == "index.md"
            else "about"
            if path.name == "about.md"
            else parts[0]
        )
        title = str(frontmatter.get("title") or path.stem)
        date = iso_date(frontmatter.get("date"))
        permalink = frontmatter.get("permalink")
        if permalink:
            permalink = normalize_permalink(str(permalink))
        else:
            permalink = expand_uri(
                config.category(category).uri_template, date, title, path
            )
        updated = iso_date(frontmatter.get("updated")) or git_date(
            config.root, rel
        )
        tags = []
        for raw in frontmatter.get("tags") or []:
            for tag in re.split(r"\s{2,}", str(raw)):
                if tag and tag != category:
                    tags.append(tag)
        pages.append(
            Page(
                source=path,
                rel=rel,
                frontmatter=frontmatter,
                body=document.body,
                category=category,
                permalink=permalink,
                title=title,
                author=str(frontmatter.get("author") or config.author),
                email=str(frontmatter.get("email") or config.email),
                date=date,
                updated=updated,
                tags=tags,
                description=str(frontmatter.get("description") or ""),
                keywords=str(frontmatter.get("keywords") or ""),
            )
        )
    return pages


def org_key(page: Page) -> str:
    """The old org path, used to reproduce org-page's file ordering."""
    return str(page.frontmatter.get("sort-key") or page.permalink).lower()


def sort_posts(pages: list[Page]) -> list[Page]:
    """Newest first, then org path order (org-page's category order)."""
    by_path = sorted(pages, key=org_key)
    return sorted(by_path, key=lambda p: p.date or "0000-00-00", reverse=True)


class Site:
    def __init__(self, config: Config):
        self.config = config
        self.pages = load_pages(config)
        self.md = make_markdown()
        self.by_category: dict[str, list[Page]] = {}
        for page in self.pages:
            self.by_category.setdefault(page.category, []).append(page)
        for pages in self.by_category.values():
            pages[:] = sort_posts(pages)
        # Group tags by their URL slug so "middle eastern" and
        # "middle-eastern" share one page.  Keep the authored spelling for
        # display, preferring a spaced variant when both occur.
        #
        # org-page builds its tag table by walking the file list backwards and
        # prepending each unseen tag, so the index comes out in file order and
        # each tag's posts come out in reverse file order.  Reproduce that with
        # the old org path (``sort-key``) as the file order.
        self.by_tag: dict[str, list[Page]] = {}
        self.tag_labels: dict[str, str] = {}
        self.tag_order: list[str] = []
        for page in sorted(self.pages, key=org_key, reverse=True):
            labels: list[str] = []
            seen: list[str] = []
            for tag in page.tags:
                key = tag_slug(tag)
                label = self.tag_labels.get(key)
                if label is None or (" " in tag and " " not in label):
                    label = self.tag_labels[key] = tag
                if key in seen:
                    continue
                seen.append(key)
                labels.append(label)
                self.by_tag.setdefault(key, []).append(page)
                if key not in self.tag_order:
                    self.tag_order.insert(0, key)
            page.tags = labels
        self.lookup: dict[str, str] = {}
        for page in self.pages:
            self.lookup.setdefault(page.source.stem.lower(), page.permalink)
            self.lookup.setdefault(page.title.lower(), page.permalink)
        for page in self.pages:
            self.render_page(page)

    def resolve(self, target: str) -> str | None:
        key = target.strip().lower()
        if key in self.lookup:
            return self.lookup[key]
        stem = Path(key).stem
        return self.lookup.get(stem)

    def render_page(self, page: Page) -> None:
        body, attachments = self.attachments(page)
        page.attachments = attachments
        number = bool(page.frontmatter.get("number-sections"))
        content = render(self.md, body, self.resolve, number_sections=number)
        if page.frontmatter.get("toc"):
            table = build_toc(self.md, page.body, number=number)
            if table:
                content = table + "\n" + content
        page.content = content

    def attachments(self, page: Page) -> tuple[str, dict[str, Path]]:
        """Copy referenced local files and rewrite their links.

        Assets publish under /<assets-dir>/<permalink>/ so every page keeps
        stable links to its own files.
        """
        if self.config.assets_mode == "none":
            return page.body, {}
        found: dict[str, Path] = {}
        prefix = f"/{self.config.assets_dir.strip('/')}{page.permalink}"

        def local_file(target: str) -> Path | None:
            if re.match(r"^[a-zA-Z][\w+.-]*:|^#|^/", target):
                return None
            for base in (page.source.parent, self.config.root):
                candidate = (base / target).resolve()
                if candidate.is_file():
                    return candidate
            return None

        def add(target: str) -> str | None:
            source = local_file(target)
            if source is None:
                return None
            found[f"{self.config.assets_dir.strip('/')}{page.permalink}{source.name}"] = source
            return prefix + source.name

        def md_link(match: re.Match[str]) -> str:
            target = match.group(2)
            url = add(target)
            return f"{match.group(1)}({url})" if url else match.group(0)

        def embed(match: re.Match[str]) -> str:
            target = match.group(1)
            url = add(target)
            return f"![{Path(target).name}]({url})" if url else match.group(0)

        body = re.sub(r"(!?\[[^\]]*\])\(([^)]+)\)", md_link, page.body)
        body = re.sub(r"!\[\[([^\]]+)\]\]", embed, body)
        return body, found

    def base_context(self, page_title: str) -> dict:
        config = self.config
        return {
            "page-title": page_title,
            "site-main-title": config.title,
            "site-sub-title": config.subtitle,
            "site-domain": re.sub(r"^https?://", "", config.domain).rstrip("/"),
            "github": config.github,
            "avatar": config.avatar,
            "author": config.author,
            "email": config.email,
            "description": "",
            "keywords": "",
            "creator-info": "obsidian-page",
            "generator-url": "https://github.com/erichlf/obsidian-page",
            "nav-categories": [
                {
                    "category-uri": f"/{category.name}/",
                    "category-name": category.label,
                }
                for category in config.nav_categories
            ],
        }

    def page_context(self, page: Page) -> dict:
        config = self.config
        category = config.category(page.category)
        site_title = config.title
        page_title = f"{strip_markup(self.md, page.title)} - {site_title}"
        context = self.base_context(page_title)
        giscus = config.giscus
        giscus_repo = str(giscus.get("repo", ""))
        giscus_repo_id = str(giscus.get("repo_id", ""))
        giscus_category = str(giscus.get("category", ""))
        giscus_category_id = str(giscus.get("category_id", ""))
        context.update(
            {
                "title": Title(strip_markup(self.md, page.title)),
                "author": page.author,
                "description": page.description,
                "keywords": page.keywords,
                "date": page.date,
                "mod-date": page.updated,
                # org-page renders "N/A" when a page has no tags.
                "tag-links": ", ".join(
                    f'<a href="/tags/{tag_slug(tag)}/">{html.escape(tag)}</a>'
                    for tag in page.tags
                )
                or "N/A",
                "show-meta": category.show_meta,
                "show-comment": category.show_comment,
                "disqus-comment": bool(config.disqus),
                "disqus-shortname": config.disqus,
                # Match org-page's thread URL, which dropped the trailing slash.
                "disqus-id": page.permalink.rstrip("/"),
                "disqus-url": config.domain.rstrip("/") + page.permalink.rstrip("/"),
                "giscus-comment": bool(
                    giscus_repo
                    and giscus_repo_id
                    and giscus_category
                    and giscus_category_id
                ),
                "giscus-repo": giscus_repo,
                "giscus-repo-id": giscus_repo_id,
                "giscus-category": giscus_category,
                "giscus-category-id": giscus_category_id,
                "giscus-mapping": str(giscus.get("mapping", "pathname")),
                "giscus-strict": giscus_flag(giscus.get("strict"), "0"),
                "giscus-reactions-enabled": giscus_flag(
                    giscus.get("reactions_enabled"), "1"
                ),
                "giscus-emit-metadata": giscus_flag(
                    giscus.get("emit_metadata"), "0"
                ),
                "giscus-input-position": str(
                    giscus.get("input_position", "bottom")
                ),
                "giscus-theme": str(giscus.get("theme", "preferred_color_scheme")),
                "giscus-lang": str(giscus.get("lang", "en")),
                "giscus-loading": str(giscus.get("loading", "lazy")),
                "duoshuo-comment": bool(config.duoshuo),
                "duoshuo-shortname": config.duoshuo,
                "hashover-comment": config.hashover,
                "google-analytics": bool(config.google_analytics),
                "google-analytics-id": config.google_analytics,
            }
        )
        return context

    def category_context(self, name: str) -> dict:
        category = self.config.category(name)
        context = self.base_context(
            f"{category.label} Index - {self.config.title}"
        )
        context.update(
            {
                "cat-name": category.label,
                "posts": [
                    {
                        "date": page.date,
                        "post-uri": page.permalink,
                        "post-title": strip_markup(self.md, page.title),
                    }
                    for page in self.by_category.get(name, [])
                ],
            }
        )
        return context

    def tag_context(self, name: str) -> dict:
        label = self.tag_labels.get(name, name)
        context = self.base_context(f"Tag: {label} - {self.config.title}")
        context.update(
            {
                "tag-name": label,
                "posts": [
                    {
                        "post-uri": page.permalink,
                        "post-title": strip_markup(self.md, page.title),
                    }
                    for page in self.by_tag.get(name, [])
                ],
            }
        )
        return context

    def tag_index_context(self) -> dict:
        context = self.base_context(f"Tag Index - {self.config.title}")
        context.update(
            {
                "tags": [
                    {
                        "tag-uri": f"/tags/{name}/",
                        "tag-name": self.tag_labels.get(name, name),
                        "count": len(self.by_tag[name]),
                    }
                    for name in self.tag_order
                ]
            }
        )
        return context

    def index_context(self) -> dict:
        context = self.base_context(self.config.title)
        categories = []
        for index, category in enumerate(self.config.nav_categories, start=1):
            posts = self.by_category.get(category.name, [])
            if not posts:
                continue
            categories.append(
                {
                    "id": index,
                    "category": category.label,
                    "posts": [
                        {
                            "post-uri": page.permalink,
                            "post-title": strip_markup(self.md, page.title),
                        }
                        for page in posts
                    ],
                }
            )
        context["categories"] = categories
        return context
