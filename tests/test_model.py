from __future__ import annotations

from pathlib import Path

from obsidian_page.config import load_config
from obsidian_page.model import Site, as_date, normalize_permalink, tag_slug

from conftest import CONFIG, write


def site(vault: Path) -> Site:
    return Site(load_config(vault / "site.toml"))


def test_dates_accept_org_suffix() -> None:
    assert as_date("2021-10-28 Thu").isoformat() == "2021-10-28"
    assert as_date("nonsense") is None


def test_permalinks_are_normalized() -> None:
    assert normalize_permalink("Recipes/Soup") == "/Recipes/Soup/"
    assert normalize_permalink("/") == "/"


def test_tag_slug_matches_old_site() -> None:
    assert tag_slug("egg substitute") == "egg-substitute"
    assert tag_slug("high-protein") == "high-protein"


def test_pages_exclude_readme_and_unshared(vault: Path) -> None:
    titles = [page.title for page in site(vault).pages]
    assert "Draft" not in titles
    assert sorted(titles) == ["About", "Hello World", "Home", "Soup"]


def test_category_tag_is_dropped(vault: Path) -> None:
    pages = {page.title: page for page in site(vault).pages}
    assert pages["Soup"].tags == ["vegan", "soup"]
    assert pages["Hello World"].tags == ["recipes", "python"]


def test_category_index_sorted_newest_first(vault: Path) -> None:
    model = site(vault)
    assert [page.title for page in model.by_category["blog"]] == ["Hello World"]
    assert [page.title for page in model.by_category["recipes"]] == ["Soup"]


def test_page_context_matches_org_meta(vault: Path) -> None:
    model = site(vault)
    pages = {page.title: page for page in model.pages}
    about = model.page_context(pages["About"])
    soup = model.page_context(pages["Soup"])
    assert about["tag-links"] == "N/A"
    assert '<a href="/tags/vegan/">vegan</a>' in soup["tag-links"]
    assert soup["disqus-id"] == "/recipes/soup"
    assert soup["disqus-url"] == "https://example.test/recipes/soup"


def test_about_renders_toc_with_section_numbers(vault: Path) -> None:
    pages = {page.title: page for page in site(vault).pages}
    about = pages["About"]
    assert "1. About Me" in about.content
    assert '<span class="section-number-2">1.</span>' in about.content


def test_wikilink_resolves_to_permalink(vault: Path) -> None:
    pages = {page.title: page for page in site(vault).pages}
    assert 'href="/about/"' in pages["Hello World"].content


def test_tag_order_follows_org_file_order(tmp_path: Path) -> None:
    write(tmp_path / "site.toml", CONFIG)
    pages = {
        "a": ("recipes/a.org", ["alpha", "shared"]),
        "b": ("recipes/b.org", ["beta"]),
        "c": ("recipes/c.org", ["alpha", "gamma"]),
    }
    for name, (sort_key, tags) in pages.items():
        tag_lines = "".join(f"- {tag}\n" for tag in tags)
        write(
            tmp_path / "recipes" / f"{name}.md",
            "---\n"
            "share: true\n"
            f"title: {name.upper()}\n"
            "category: recipes\n"
            f"permalink: /recipes/{name}/\n"
            f"sort-key: {sort_key}\n"
            "tags:\n"
            f"{tag_lines}"
            "---\n\n"
            "Body.\n",
        )
    model = site(tmp_path)
    assert model.tag_order == ["shared", "beta", "gamma", "alpha"]
    assert [p.title for p in model.by_tag["alpha"]] == ["C", "A"]


def test_tags_group_by_slug_and_prefer_spaced_label(tmp_path: Path) -> None:
    write(tmp_path / "site.toml", CONFIG)
    write(
        tmp_path / "recipes" / "one.md",
        """\
        ---
        share: true
        title: One
        category: recipes
        permalink: /recipes/one/
        tags: [middle-eastern]
        ---

        Body.
        """,
    )
    write(
        tmp_path / "recipes" / "two.md",
        """\
        ---
        share: true
        title: Two
        category: recipes
        permalink: /recipes/two/
        tags: [middle eastern]
        ---

        Body.
        """,
    )
    model = site(tmp_path)
    assert list(model.by_tag) == ["middle-eastern"]
    assert len(model.by_tag["middle-eastern"]) == 2
    assert model.tag_labels["middle-eastern"] == "middle eastern"


def test_code_fence_uses_org_page_markup(vault: Path) -> None:
    pages = {page.title: page for page in site(vault).pages}
    assert '<pre class="src src-bash">cook\n</pre>' in pages["Soup"].content
