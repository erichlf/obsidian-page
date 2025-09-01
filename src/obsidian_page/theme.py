"""Mustache theme rendering."""

from __future__ import annotations

from pathlib import Path

import chevron

from .config import Config

TAG_INDEX_FALLBACK = """<div>
  <div class="post">
    <h1>Tag Index</h1>
    <ul class="org-ul">
      {{#tags}}
        <li><a href="{{tag-uri}}">{{tag-name}} ({{count}})</a></li>
      {{/tags}}
    </ul>
  </div>
</div>
"""


class Theme:
    def __init__(self, config: Config):
        self.config = config
        self.dir = config.theme_dir
        self.templates = self.dir / "templates"

    def template(self, name: str) -> str:
        path = self.templates / name
        if path.exists():
            return path.read_text(encoding="utf-8")
        if name == "tag-index.mustache":
            return TAG_INDEX_FALLBACK
        raise FileNotFoundError(f"theme {self.config.theme} has no {name}")

    def render(self, name: str, context: dict) -> str:
        return chevron.render(self.template(name), context)

    def container(self, context: dict, content: str) -> str:
        wrapper = dict(context)
        wrapper["header"] = self.render("header.mustache", context)
        wrapper["nav"] = self.render("nav.mustache", context)
        wrapper["footer"] = self.render("footer.mustache", context)
        wrapper["content"] = content
        return chevron.render(self.template("container.mustache"), wrapper)

    def resources(self) -> list[tuple[Path, str]]:
        resources = self.dir / "resources"
        if not resources.exists():
            return []
        return [
            (path, f"media/{path.relative_to(resources).as_posix()}")
            for path in sorted(resources.rglob("*"))
            if path.is_file()
        ]
