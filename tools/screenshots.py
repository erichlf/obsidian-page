#!/usr/bin/env python3
"""Compare screenshots of the vendored reference with a fresh build.

Development-only: needs Playwright and its Chromium browser. The footer and
the last-modification span are hidden because they intentionally differ, then
the remaining pixels must match within a small tolerance.

The reference is the 2022 site, so pages whose text was edited since then
still fail. Use ``--only`` while working on a page, and treat diffs on pages
changed in the vault as expected.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import tempfile
import threading
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

from obsidian_page.build import build_site
from obsidian_page.config import load_config

REFERENCE = Path(__file__).parent.parent / "tests" / "fixtures" / "reference"
SITE = Path.home() / "workspace" / "erichlf.github.io"

HIDE = """() => {
  const selectors = [
    '.footer',
    'span[title="last modification date"]',
  ];
  for (const selector of selectors) {
    for (const node of document.querySelectorAll(selector)) {
      node.style.visibility = 'hidden';
    }
  }
}"""

BLOCK = ("**/*disqus*", "**/*mathjax*", "**/*google*")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def serve(directory: Path, port: int) -> http.server.ThreadingHTTPServer:
    handler = functools.partial(QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def pages(reference: Path) -> list[str]:
    found = sorted(
        "/" if rel == "." else f"/{rel}/"
        for rel in (
            str(path.parent.relative_to(reference)) for path in reference.rglob("index.html")
        )
    )
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=SITE)
    parser.add_argument("--reference", type=Path, default=REFERENCE)
    parser.add_argument("--only", action="append", default=None)
    parser.add_argument("--max-px", type=int, default=200)
    parser.add_argument("--tolerance", type=int, default=16)
    args = parser.parse_args()

    config = load_config(args.vault / "site.toml")
    with tempfile.TemporaryDirectory(prefix="obsidian-page-shots-") as temp:
        out = Path(temp) / "out"
        build_site(config, out)
        serve(args.reference, 8101)
        serve(out, 8102)

        if args.only:
            targets = args.only
        else:
            # Skip reference pages that publishing prunes, such as the old
            # split tag pages. They would just compare against a 404.
            targets = [
                path
                for path in pages(args.reference)
                if (out / path.strip("/") / "index.html").exists()
            ]
        failures = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            for pattern in BLOCK:
                context.route(pattern, lambda route: route.abort())
            page = context.new_page()
            for index, path in enumerate(targets):
                for _ in range(3):
                    shots = {}
                    for port, tag in ((8101, "ref"), (8102, "new")):
                        page.goto(
                            f"http://127.0.0.1:{port}{path}",
                            wait_until="networkidle",
                        )
                        page.evaluate(HIDE)
                        page.evaluate("document.fonts.ready")
                        page.wait_for_timeout(50)
                        file = Path(temp) / f"{index}-{tag}.png"
                        page.screenshot(path=file, full_page=True)
                        shots[tag] = file
                    old = Image.open(shots["ref"]).convert("RGB")
                    new = Image.open(shots["new"]).convert("RGB")
                    if old.size == new.size:
                        break
                if old.size != new.size:
                    failures.append((path, f"size {old.size} != {new.size}"))
                    continue
                diff = ImageChops.difference(old, new)
                pixels = getattr(diff, "get_flattened_data", diff.getdata)()
                changed = sum(
                    1 for pixel in pixels if max(pixel) > args.tolerance
                )
                if changed > args.max_px:
                    failures.append((path, f"{changed} px differ"))
                print(f"{index:3} {path} {'ok' if changed <= args.max_px else 'FAIL'}")
            browser.close()

        for path, reason in failures:
            print(f"FAIL {path}: {reason}")
        return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
