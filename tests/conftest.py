from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

CONFIG = """
[site]
title = "Test Site"
domain = "https://example.test"
author = "Tester"
email = "tester AT example DOT com"
theme = "mdo"
default_category = "blog"

[categories.blog]
uri_template = "/blog/%y/%m/%d/%t/"
category_index = true
show_meta = true
show_comment = true

[categories.recipes]
uri_template = "/recipes/%t/"
category_index = true
show_meta = true
show_comment = true

[categories.index]
uri_template = "/"
category_index = false

[categories.about]
uri_template = "/about/"
category_index = false
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip())
    return path


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    write(tmp_path / "site.toml", CONFIG)
    write(
        tmp_path / "index.md",
        """\
        ---
        share: true
        title: Home
        category: index
        permalink: /
        ---

        Welcome home.
        """,
    )
    write(
        tmp_path / "about.md",
        """\
        ---
        share: true
        title: About
        category: about
        permalink: /about/
        toc: true
        number-sections: true
        ---

        ## About Me

        Hello.
        """,
    )
    write(
        tmp_path / "blog" / "Hello World.md",
        """\
        ---
        share: true
        title: Hello World
        date: 2021-02-03 Wed
        category: blog
        permalink: /blog/2021/02/03/hello-world/
        tags:
          - recipes        python
        ---

        A first post with a [[About|link]].
        """,
    )
    write(
        tmp_path / "blog" / "Draft.md",
        """\
        ---
        share: false
        title: Draft
        category: blog
        ---

        Not published.
        """,
    )
    write(
        tmp_path / "recipes" / "Soup.md",
        """\
        ---
        share: true
        title: Soup
        date: 2020-08-26 Wed
        category: recipes
        permalink: /recipes/soup/
        tags:
          - recipes
          - vegan
          - soup
        ---

        ## Ingredients

        - 1 onion

        ## Method

        ```bash
        cook
        ```
        """,
    )
    write(tmp_path / "README.md", "not a page\n")
    return tmp_path
