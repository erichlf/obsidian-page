from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from obsidian_page.build import build_site, rss
from obsidian_page.config import load_config
from obsidian_page.model import Site


def test_build_writes_pages_indexes_and_manifest(tmp_path: Path, vault: Path) -> None:
    files = build_site(load_config(vault / "site.toml"), tmp_path / "out")
    names = set(files)
    assert {
        "index.html",
        "about/index.html",
        "blog/2021/02/03/hello-world/index.html",
        "recipes/soup/index.html",
        "blog/index.html",
        "recipes/index.html",
        "tags/vegan/index.html",
        "tags/index.html",
        "rss.xml",
        ".obsidian-page-manifest.json",
        "media/css/main.css",
    } <= names
    assert not any(name.startswith("blog/draft") for name in names)
    manifest = json.loads((tmp_path / "out" / ".obsidian-page-manifest.json").read_text())
    assert manifest["files"] == sorted(set(files) - {".obsidian-page-manifest.json"})


def test_tag_index_lists_every_tag(vault: Path) -> None:
    files = build_site(load_config(vault / "site.toml"), Path(vault) / "out")
    html = files["tags/index.html"]
    assert isinstance(html, str)
    for tag in ("python", "vegan", "soup"):
        assert f'/tags/{tag}/' in html


def test_rss_uses_rfc_822_dates_and_descriptions(vault: Path) -> None:
    model = Site(load_config(vault / "site.toml"))
    xml = rss(model)
    assert "<pubDate>" in xml
    stamp = dt.datetime(2021, 2, 3).strftime("%a, %d %b %Y")
    assert stamp in xml
    assert "<![CDATA[A first post with a link.]]>" in xml
    assert xml.index("Hello World") < xml.index("Soup")


def test_second_build_is_byte_identical(vault: Path, tmp_path: Path) -> None:
    config = load_config(vault / "site.toml")
    first = build_site(config, tmp_path / "one")
    second = build_site(config, tmp_path / "two")
    assert first == second
    for name in first:
        assert (tmp_path / "one" / name).read_bytes() == (
            tmp_path / "two" / name
        ).read_bytes()


def test_footer_links_obsidian_page(vault: Path) -> None:
    files = build_site(load_config(vault / "site.toml"), Path(vault) / "out")
    html = files["index.html"]
    assert isinstance(html, str)
    assert (
        '<a href="https://github.com/erichlf/obsidian-page">obsidian-page</a>'
        in html
    )
    assert "org-page" not in html


def test_giscus_renders_in_mdo_footer(vault: Path, tmp_path: Path) -> None:
    config_path = vault / "site.toml"
    config_path.write_text(
        config_path.read_text()
        + '\n[comments.giscus]\n'
        'repo = "erichlf/erichlf.github.io"\n'
        'repo_id = "R_123"\n'
        'category = "Announcements"\n'
        'category_id = "DIC_123"\n'
        "strict = true\n"
        "reactions_enabled = false\n"
    )
    files = build_site(load_config(config_path), tmp_path / "out")
    html = files["blog/2021/02/03/hello-world/index.html"]
    assert isinstance(html, str)
    assert 'src="https://giscus.app/client.js"' in html
    assert 'data-repo="erichlf/erichlf.github.io"' in html
    assert 'data-category="Announcements"' in html
    assert 'data-category-id="DIC_123"' in html
    assert 'data-mapping="pathname"' in html
    assert 'data-strict="1"' in html
    assert 'data-reactions-enabled="0"' in html
    assert 'data-theme="preferred_color_scheme"' in html


def test_obsidian_theme_build(vault: Path, tmp_path: Path) -> None:
    config_path = vault / "site.toml"
    config_path.write_text(
        config_path.read_text().replace('theme = "mdo"', 'theme = "obsidian"')
    )
    files = build_site(load_config(config_path), tmp_path / "out")
    assert {
        "index.html",
        "about/index.html",
        "blog/2021/02/03/hello-world/index.html",
        "recipes/soup/index.html",
        "blog/index.html",
        "recipes/index.html",
        "tags/python/index.html",
        "tags/index.html",
        "rss.xml",
        "media/css/main.css",
        "media/js/theme-toggle.js",
    } <= set(files)

    toggle_button = (
        '<button type="button" class="theme-toggle" hidden '
        'aria-label="Toggle dark mode" aria-pressed="false">'
    )
    pages = [html for name, html in files.items() if name.endswith(".html")]
    assert pages
    for html in pages:
        assert isinstance(html, str)
        assert "localStorage" in html
        assert "data-theme" in html
        assert 'localStorage.getItem("obsidian-theme")' in html
        assert 'setAttribute("data-theme"' in html
        assert (
            '<meta name="viewport" content="width=device-width, initial-scale=1"'
            in html
        )
        assert 'addEventListener("change"' in html
        assert toggle_button in html
        assert '<script src="/media/js/theme-toggle.js"></script>' in html
        assert "/media/js/main.js" not in html
        assert "jquery" not in html.lower()
        assert "prettify" not in html.lower()
        assert "MathJax" not in html
        assert 'src="http' not in html
        assert 'src="//' not in html

    post = files["blog/2021/02/03/hello-world/index.html"]
    assert isinstance(post, str)
    assert "2021-02-03" in post
    assert "prettify.css" not in post
    assert '/media/css/main.css' in post

    css = files["media/css/main.css"]
    assert isinstance(css, bytes)
    css = css.decode()
    assert ":root" in css
    assert 'html[data-theme="dark"]' in css
    assert "@media (prefers-color-scheme: dark)" in css
    assert ':root:not([data-theme="light"])' in css
    for selector in (
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "a",
        "table",
        "pre.src",
        "mark",
        "#table-of-contents",
        "#text-table-of-contents",
        "section-number",
        ".callout-note",
        ".callout-warning",
        ".callout-danger",
        "max-width: 700px",
        "font-size: 16px",
        "line-height: 1.5",
        "max-width: 100%",
        "position: fixed",
        "bottom: 1rem",
        "right: 1rem",
        "::before",
        "[hidden]",
    ):
        assert selector in css, selector
    for value in (
        "--background-primary: #ffffff",
        "--background-secondary: #f2f3f5",
        "--text-normal: #2e3338",
        "--text-muted: #888888",
        "--text-faint: #999999",
        "--interactive-accent: #7b6cd9",
        "--text-accent: #705dcf",
        "--background-modifier-border: #dddddd",
        "--code-background: #f5f6f8",
        "--background-primary: #202020",
        "--background-secondary: #161616",
        "--text-normal: #dcddde",
        "--text-muted: #999999",
        "--text-faint: #666666",
        "--interactive-accent: #483699",
        "--text-accent: #7f6df2",
        "--background-modifier-border: #333333",
        "--code-background: #1a1a1a",
    ):
        assert value in css, value

    js = files["media/js/theme-toggle.js"]
    assert isinstance(js, bytes)
    js = js.decode()
    for token in (
        "postMessage",
        "giscus",
        "setConfig",
        "iframe.giscus-frame",
        "localStorage",
        "obsidian-theme",
        "try",
        'addEventListener("storage"',
        "event.key",
        "event.newValue",
    ):
        assert token in js, token
    storage = js.index('addEventListener("storage"')
    assert 'setAttribute("data-theme"' in js[storage:]
    assert "updateButton()" in js[storage:]
    assert 'localStorage.setItem("obsidian-theme"' in js

    again = build_site(load_config(config_path), tmp_path / "again")
    assert set(again) == set(files)
    for name in files:
        assert (tmp_path / "out" / name).read_bytes() == (
            tmp_path / "again" / name
        ).read_bytes()

    config_path.write_text(
        config_path.read_text()
        + '\n[comments]\n'
        'duoshuo = "test"\n'
        '\n[comments.giscus]\n'
        'repo = "erichlf/erichlf.github.io"\n'
        'repo_id = "R_123"\n'
        'category = "Announcements"\n'
        'category_id = "DIC_123"\n'
    )
    with_giscus = build_site(load_config(config_path), tmp_path / "giscus")
    post_giscus = with_giscus["blog/2021/02/03/hello-world/index.html"]
    assert isinstance(post_giscus, str)
    assert 'src="https://giscus.app/client.js"' in post_giscus
    assert 'data-theme="preferred_color_scheme"' in post_giscus
    assert "https://static.duoshuo.com/embed.js" in post_giscus
    assert "http://static.duoshuo.com" not in post_giscus
