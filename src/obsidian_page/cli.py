"""Command line interface."""

from __future__ import annotations

import argparse
import datetime as dt
import http.server
import shutil
import sys
import tempfile
from pathlib import Path

from .build import build_site
from .config import Config, load_config
from .model import expand_uri
from .publish import publish

NEW_SITE = """[site]
title = "{title}"
subtitle = ""
domain = "http://localhost:8000"
author = ""
email = ""
theme = "mdo"
default_category = "blog"

[git]
source_branch = "source"
html_branch = "main"
remote = "origin"

[categories.blog]
uri_template = "/blog/%y/%m/%d/%t/"
category_index = true
show_meta = true
show_comment = true
sort_by = "date"

[categories.recipes]
uri_template = "/recipes/%t/"
category_index = true
show_meta = true
show_comment = true
sort_by = "date"

[categories.index]
uri_template = "/"
category_index = false

[categories.about]
uri_template = "/about/"
category_index = false
"""


def config_for(root: Path, path: str | None) -> Config:
    config_path = Path(path) if path else root / "site.toml"
    if not config_path.exists():
        raise SystemExit(f"no config at {config_path}")
    return load_config(config_path)


def cmd_build(args) -> int:
    vault = Path(args.vault).resolve()
    config = config_for(vault, args.config)
    out = Path(args.output)
    if not out.is_absolute():
        out = Path.cwd() / out
    if out.exists() and args.clean:
        shutil.rmtree(out)
    files = build_site(config, out)
    print(f"built {len(files)} files into {out}")
    return 0


def cmd_publish(args) -> int:
    root = Path.cwd()
    config = config_for(root, args.config)
    print(publish(config, push=args.push, dry_run=args.dry_run))
    return 0


def cmd_preview(args) -> int:
    root = Path.cwd()
    config = config_for(root, args.config)
    with tempfile.TemporaryDirectory(prefix="obsidian-page-preview-") as temp:
        out = Path(temp)
        build_site(config, out)
        handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(
            *a, directory=str(out), **kw
        )
        server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
        print(f"serving {out} at http://127.0.0.1:{args.port}/")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    return 0


def cmd_new(args) -> int:
    root = Path.cwd()
    config = config_for(root, args.config)
    category = args.category
    today = dt.date.today().isoformat()
    permalink = expand_uri(
        config.category(category).uri_template, today, args.title, Path("post.md")
    )
    filename = root / category / (args.title.replace("/", "-") + ".md")
    filename.parent.mkdir(parents=True, exist_ok=True)
    if filename.exists():
        raise SystemExit(f"{filename} already exists")
    lines = [
        "---",
        f"share: true",
        f"title: {args.title}",
        f"author: {config.author}",
        f"email: {config.email}",
        f"date: {today}",
        "tags:",
        f"- {category}",
        f"category: {category}",
        f"permalink: {permalink}",
        "---",
        "",
        f"# {args.title}",
        "",
        "",
    ]
    filename.write_text("\n".join(lines))
    print(filename)
    return 0


def cmd_new_site(args) -> int:
    root = Path(args.path)
    if root.exists() and any(root.iterdir()):
        raise SystemExit(f"{root} is not empty")
    root.mkdir(parents=True, exist_ok=True)
    (root / "site.toml").write_text(NEW_SITE.format(title=root.name))
    (root / "index.md").write_text(
        "---\nshare: true\ntitle: Index\ncategory: index\npermalink: /\n---\n\n"
        "Welcome.\n"
    )
    (root / "about.md").write_text(
        "---\nshare: true\ntitle: About\ncategory: about\npermalink: /about/\n---\n\n"
        "About me.\n"
    )
    print(root)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="obsidian-page", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="build the static site")
    build.add_argument("vault", nargs="?", default=".")
    build.add_argument("-o", "--output", default="public")
    build.add_argument("--config")
    build.add_argument("--clean", action="store_true")
    build.set_defaults(func=cmd_build)

    pub = sub.add_parser("publish", help="publish to the HTML branch")
    pub.add_argument("--push", action="store_true", default=None)
    pub.add_argument("--dry-run", action="store_true")
    pub.add_argument("--config")
    pub.set_defaults(func=cmd_publish)

    preview = sub.add_parser("preview", help="build and serve locally")
    preview.add_argument("--port", type=int, default=8000)
    preview.add_argument("--config")
    preview.set_defaults(func=cmd_preview)

    new = sub.add_parser("new", help="create a new post")
    new.add_argument("category")
    new.add_argument("title")
    new.add_argument("--config")
    new.set_defaults(func=cmd_new)

    new_site = sub.add_parser("new-site", help="scaffold a new site")
    new_site.add_argument("path")
    new_site.set_defaults(func=cmd_new_site)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
