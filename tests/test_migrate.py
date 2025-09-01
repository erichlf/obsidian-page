import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from migrate import (  # noqa: E402
    category_for,
    convert_inline,
    expand_uri,
    org_to_markdown,
    prefer_old_tags,
    repair_frontmatter,
)


def test_inline_code_and_org_links():
    assert convert_inline("run ~dd~ and [[https://x.test][docs]]") == (
        "run `dd` and [docs](https://x.test)"
    )


def test_wikilinks_stay_wikilinks():
    assert convert_inline("use [[Flax Egg|Flax Eggs]]") == "use [[Flax Egg|Flax Eggs]]"


def test_leading_tilde_in_org_code():
    assert convert_inline("in ~~/.gdfuse/X~ now") == "in `~/.gdfuse/X` now"


def test_dashes_convert_but_not_inside_code():
    assert convert_inline("True story-- it happened") == "True story\u2013 it happened"
    assert convert_inline("`a--b`") == "`a--b`"


def test_org_to_markdown_blocks():
    body = """* Ingredients
- 2 C Flour

** Method
#+BEGIN_SRC bash
echo hi
#+END_SRC

#+BEGIN_QUOTE
quoted
#+END_QUOTE
"""
    assert org_to_markdown(body) == (
        "## Ingredients\n\n- 2 C Flour\n\n### Method\n\n```bash\necho hi\n```\n\n"
        "> quoted\n"
    )


def test_fixed_width_colon_is_preserved_as_empty_example():
    assert org_to_markdown(":\n  text\n") == (
        '<pre class="example">\n\n</pre>\n\n  text\n'
    )


def test_expand_uri():
    assert expand_uri("/blog/%y/%m/%d/post", "2020-08-19 Wed", "Post") == (
        "/blog/2020/08/19/post/"
    )
    assert expand_uri("/Recipes/Bread/Bagels", None, "Bagels") == (
        "/Recipes/Bread/Bagels/"
    )


def test_category_for():
    assert category_for(Path("index.md")) == "index"
    assert category_for(Path("about.md")) == "about"
    assert category_for(Path("recipes/Bagels.md")) == "recipes"


def test_prefer_old_tags_restores_spaced_spelling():
    assert prefer_old_tags(
        ["recipes", "gluten-free", "middle-eastern", "new"],
        ("bread", "gluten free", "middle eastern"),
    ) == ["recipes", "gluten free", "middle eastern", "new"]


def test_prefer_old_tags_dedupes_after_normalizing():
    assert prefer_old_tags(
        ["middle eastern", "middle-eastern"], ("middle eastern",)
    ) == ["middle eastern"]


def test_repair_frontmatter_fixes_bare_tag():
    broken = "---\ntags:\n  - bread\nmiddle eastern\n---\nbody\n"
    fixed = repair_frontmatter(broken)
    assert "  - middle eastern" in fixed
    assert fixed.endswith("---\nbody\n")
