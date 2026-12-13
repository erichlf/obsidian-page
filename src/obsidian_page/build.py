"""Build the static site into an output directory."""

from __future__ import annotations

import datetime as dt
import json
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import Config
from .markdown import excerpt
from .model import Site, as_date, sort_posts, strip_markup, tag_slug
from .theme import Theme

MANIFEST = ".obsidian-page-manifest.json"
PROTECTED = ("README", "src/", ".github/")


def _write(root: Path, rel: str, data: str | bytes) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8", newline="")


def rss(site: Site, limit: int = 10) -> str:
    config = site.config
    domain = config.domain.rstrip("/")
    tz = ZoneInfo(config.timezone)
    items = [
        page
        for page in site.pages
        if page.date and page.category not in ("index", "about")
    ]
    items = sort_posts(items)
    # Use the newest post instead of the current clock so builds are
    # reproducible and publishing only commits real changes.
    newest = as_date(items[0].date) if items else None
    now = dt.datetime.combine(
        newest or dt.date(1970, 1, 1), dt.time(0, 0), tzinfo=tz
    )
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<rss version="2.0">',
        "  <channel>",
        f"    <title>{_xml(config.title)}</title>",
        f"    <link>{_xml(domain)}</link>",
        f"    <description>{_xml(config.description)}</description>",
        f"    <pubDate>{format_datetime(now)}</pubDate>",
        f"    <lastBuildDate>{format_datetime(now)}</lastBuildDate>",
        "    <docs>http://www.rssboard.org/rss-specification</docs>",
        "    <generator>obsidian-page static site generator "
        "(https://github.com/erichlf/obsidian-page)</generator>",
    ]
    for page in items[:limit]:
        date = as_date(page.date)
        stamp = format_datetime(
            dt.datetime.combine(date, dt.time(0, 0), tzinfo=tz)
        ) if date else ""
        link = domain + page.permalink
        title = strip_markup(site.md, page.title)
        description = (
            page.description or excerpt(site.md, page.body)
        ).replace("]]>", "]]&gt;")
        lines += [
            "    <item>",
            f"      <title>{_xml(title)}</title>",
            f"      <link>{_xml(link)}</link>",
            f"      <description><![CDATA[{description}]]></description>",
            f"      <pubDate>{stamp}</pubDate>",
            f"      <guid>{_xml(link)}</guid>",
            "    </item>",
        ]
    lines += ["  </channel>", "</rss>", ""]
    return "\n".join(lines)


def _xml(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_site(site: Site) -> tuple[dict[str, str | bytes], Theme]:
    config = site.config
    theme = Theme(config)
    files: dict[str, str | bytes] = {}

    for page in site.pages:
        context = site.page_context(page)
        context["content"] = page.content
        content = theme.render("post.mustache", context)
        files[page.output_path] = theme.container(context, content)
        for rel, source in page.attachments.items():
            files[rel] = source.read_bytes()

    for name in site.by_category:
        category = config.category(name)
        if not category.category_index:
            continue
        context = site.category_context(name)
        content = theme.render("category-index.mustache", context)
        files[f"{name}/index.html"] = theme.container(context, content)

    for tag in site.by_tag:
        context = site.tag_context(tag)
        content = theme.render("tag.mustache", context)
        files[f"tags/{_tag_path(tag)}/index.html"] = theme.container(context, content)

    context = site.tag_index_context()
    content = theme.render("tag-index.mustache", context)
    files["tags/index.html"] = theme.container(context, content)

    if "index" not in site.by_category:
        context = site.index_context()
        content = theme.render("index.mustache", context)
        files["index.html"] = theme.container(context, content)

    files["rss.xml"] = rss(site)

    for source, rel in theme.resources():
        files[rel] = source.read_bytes()

    return files, theme


def _tag_path(tag: str) -> str:
    return tag_slug(tag)


def build_site(config: Config, out: Path) -> dict[str, str | bytes]:
    site = Site(config)
    files, _ = render_site(site)
    manifest = {"generator": "obsidian-page", "files": sorted(files)}
    files[MANIFEST] = json.dumps(manifest, indent=2) + "\n"
    for rel, data in files.items():
        _write(out, rel, data)
    return files
