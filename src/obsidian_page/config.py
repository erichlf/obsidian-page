"""Configuration loading for obsidian-page."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Category:
    name: str
    uri_template: str = "/%t/"
    category_index: bool = False
    show_meta: bool = False
    show_comment: bool = False
    sort_by: str = "date"
    label: str = ""


@dataclass
class Config:
    root: Path
    title: str = "Untitled"
    subtitle: str = ""
    domain: str = "http://localhost:8000"
    author: str = ""
    email: str = ""
    description: str = ""
    timezone: str = "America/New_York"
    theme: str = "mdo"
    theme_root: str = ""
    github: str = ""
    avatar: str = ""
    default_category: str = "blog"
    source_branch: str = "source"
    html_branch: str = "main"
    remote: str = "origin"
    message: str = "Update published html files, committed by obsidian-page."
    push: bool = False
    assets_dir: str = "assets"
    assets_mode: str = "referenced"
    disqus: str = ""
    giscus: dict = field(default_factory=dict)
    duoshuo: str = ""
    hashover: bool = False
    google_analytics: str = ""
    categories: dict[str, Category] = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    @property
    def theme_dir(self) -> Path:
        if self.theme_root:
            return self.root / self.theme_root / self.theme
        return Path(__file__).parent / "themes" / self.theme

    @property
    def nav_categories(self) -> list[Category]:
        return [c for c in self.categories.values() if c.category_index]

    def category(self, name: str) -> Category:
        if name not in self.categories:
            self.categories[name] = Category(name=name)
        return self.categories[name]


def load_config(path: Path) -> Config:
    data = tomllib.loads(path.read_text())
    site = data.get("site", {})
    git = data.get("git", {})
    assets = data.get("assets", {})
    comments = data.get("comments", {})
    analytics = data.get("analytics", {})
    config = Config(
        root=path.parent,
        title=site.get("title", "Untitled"),
        subtitle=site.get("subtitle", ""),
        domain=site.get("domain", "http://localhost:8000"),
        author=site.get("author", ""),
        email=site.get("email", ""),
        description=site.get("description", ""),
        timezone=site.get("timezone", "America/New_York"),
        theme=site.get("theme", "mdo"),
        theme_root=site.get("theme_root", ""),
        github=site.get("github", ""),
        avatar=site.get("avatar", ""),
        default_category=site.get("default_category", "blog"),
        source_branch=git.get("source_branch", "source"),
        html_branch=git.get("html_branch", "main"),
        remote=git.get("remote", "origin"),
        message=git.get(
            "message", "Update published html files, committed by obsidian-page."
        ),
        push=bool(git.get("push", False)),
        assets_dir=assets.get("dir", "assets"),
        assets_mode=assets.get("mode", "referenced"),
        disqus=comments.get("disqus", ""),
        giscus=comments.get("giscus", {}),
        duoshuo=comments.get("duoshuo", ""),
        hashover=bool(comments.get("hashover", False)),
        google_analytics=analytics.get("google", ""),
        raw=data,
    )
    for name, table in data.get("categories", {}).items():
        config.categories[name] = Category(
            name=name,
            uri_template=table.get("uri_template", f"/{name}/%t/"),
            category_index=bool(table.get("category_index", False)),
            show_meta=bool(table.get("show_meta", False)),
            show_comment=bool(table.get("show_comment", False)),
            sort_by=table.get("sort_by", "date"),
            label=table.get("label", name.capitalize()),
        )
    return config
