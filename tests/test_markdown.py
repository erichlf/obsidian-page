from __future__ import annotations

from obsidian_page.markdown import make_markdown, render, slugify, toc


def md():
    return make_markdown()


def test_headings_are_html() -> None:
    html = render(md(), "## Ingredients\n")
    assert html.startswith('<h2 id="ingredients">Ingredients</h2>')


def test_toc_is_nested_and_linked() -> None:
    out = toc(md(), "## One\n\n### Two\n\n## Three\n")
    assert '<li><a href="#one">One</a>' in out
    assert '<li><a href="#two">Two</a>' in out
    assert out.count("<ul>") == 2


def test_toc_can_number_sections() -> None:
    out = toc(md(), "## One\n\n### Two\n\n## Three\n", number=True)
    assert '<li><a href="#one">1. One</a>' in out
    assert '<li><a href="#two">1.1. Two</a>' in out
    assert '<li><a href="#three">2. Three</a>' in out


def test_highlight_wikilink_comment_and_embed() -> None:
    html = render(
        md(),
        "A ==marked== word, [[Target|alias]], %%gone%%, ![[image.png]].",
    )
    assert "<mark>marked</mark>" in html
    assert '<a href="/target/">alias</a>' in html
    assert "gone" not in html
    assert 'class="embed"' in html


def test_callout_becomes_block() -> None:
    html = render(md(), "> [!note] Read this\n> Body text.\n")
    assert 'class="callout callout-note"' in html
    assert "Body text." in html


def test_bare_urls_are_linked_but_domains_and_email_are_not() -> None:
    html = render(
        md(),
        "See https://example.com/a. Write to git@example.com or visit github.io.",
    )
    assert '<a href="https://example.com/a">' in html
    assert "mailto:" not in html
    assert 'href="http://github.io"' not in html


def test_slugify_keeps_words() -> None:
    assert slugify("About Erich L Foster") == "about-erich-l-foster"
