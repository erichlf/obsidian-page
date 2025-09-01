from __future__ import annotations

import json
import subprocess
from pathlib import Path

from obsidian_page.config import load_config
from obsidian_page.publish import publish

from conftest import CONFIG, write


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "site"
    repo.mkdir()
    git(repo, "init", "-b", "source")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Tester")
    git(repo, "config", "commit.gpgsign", "false")
    write(repo / "site.toml", CONFIG)
    write(
        repo / "index.md",
        """\
        ---
        share: true
        title: Home
        category: index
        permalink: /
        ---

        Welcome.
        """,
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "source")
    git(repo, "checkout", "-b", "main")
    write(repo / "README", "keep me\n")
    write(repo / "src" / "site" / "note.md", "keep me too\n")
    write(repo / "stale" / "old.html", "gone\n")
    manifest = {"generator": "obsidian-page", "files": ["stale/old.html"]}
    (repo / ".obsidian-page-manifest.json").write_text(json.dumps(manifest))
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "html")
    git(repo, "checkout", "source")
    return repo


def test_publish_prunes_stale_files_and_keeps_protected(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    summary = publish(load_config(repo / "site.toml"))
    assert "updated" in summary
    files = set(git(repo, "ls-tree", "-r", "--name-only", "main").splitlines())
    assert "index.html" in files
    assert "README" in files
    assert "src/site/note.md" in files
    assert ".obsidian-page-manifest.json" in files
    assert "stale/old.html" not in files


def test_publish_without_manifest_prunes_tracked_output(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    git(repo, "checkout", "main")
    (repo / ".obsidian-page-manifest.json").unlink()
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "drop manifest")
    git(repo, "checkout", "source")
    publish(load_config(repo / "site.toml"))
    files = set(git(repo, "ls-tree", "-r", "--name-only", "main").splitlines())
    assert "index.html" in files
    assert "README" in files
    assert "src/site/note.md" in files
    assert "stale/old.html" not in files


def test_second_publish_creates_no_commit(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    publish(load_config(repo / "site.toml"))
    before = git(repo, "rev-parse", "main").strip()
    summary = publish(load_config(repo / "site.toml"))
    assert summary == "no changes on main"
    assert git(repo, "rev-parse", "main").strip() == before
