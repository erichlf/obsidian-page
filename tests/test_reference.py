"""Integration checks against the vendored org-page output.

These need the real vault and its git history, so they skip when the site
checkout is absent (for example in CI).
"""

from __future__ import annotations

import html
import re
from pathlib import Path

import pytest

from obsidian_page.build import build_site
from obsidian_page.config import load_config

REFERENCE = Path(__file__).parent / "fixtures" / "reference"
SITE = Path.home() / "workspace" / "erichlf.github.io"

pytestmark = pytest.mark.skipif(
    not (SITE / "site.toml").exists(), reason="site checkout is not available"
)


def built(tmp_path: Path) -> dict[str, str | bytes]:
    return build_site(load_config(SITE / "site.toml"), tmp_path / "out")


# The old exporter left these behind. They have no source page in the vault,
# and several are split tag pages ("middle", "eastern") that are now grouped
# under one slug. Publishing prunes them.
STALE = {
    "blog/2020/09/27/untitled/index.html",
    "tags/cream/index.html",
    "tags/eastern/index.html",
    "tags/egg/index.html",
    "tags/free/index.html",
    "tags/gluten/index.html",
    "tags/high/index.html",
    "tags/ice/index.html",
    "tags/keta/index.html",
    "tags/meat/index.html",
    "tags/meats/index.html",
    "tags/middle/index.html",
    "tags/new/index.html",
    "tags/protein/index.html",
    "tags/substitute/index.html",
    "tags/veggie-meats/index.html",
    "tags/veggie/index.html",
    "tags/whole-wheat/index.html",
}


def test_reference_paths_are_generated(tmp_path: Path) -> None:
    files = set(built(tmp_path))
    reference = {
        str(path.relative_to(REFERENCE))
        for path in REFERENCE.rglob("*")
        if path.is_file()
    }
    reference -= {"README", "src/site/notes/index.md"}
    assert reference - files == STALE


def test_reference_tag_index_order(tmp_path: Path) -> None:
    files = built(tmp_path)
    tag_html = files["tags/index.html"]
    assert isinstance(tag_html, str)

    def names(markup: str) -> list[str]:
        return [
            html.unescape(name)
            for name in re.findall(r'<li><a href="/tags/[^"]+">([^<]+) \(\d+\)</a></li>', markup)
        ]

    old = names((REFERENCE / "tags" / "index.html").read_text())
    new = names(tag_html)
    # New posts can add tags, which the index prepends. The tags in the
    # reference must keep their org-page relative order.
    assert [name for name in new if name in set(old)] == old
