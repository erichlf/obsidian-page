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
