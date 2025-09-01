"""Publish the built site to the HTML branch through a temporary worktree."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from .build import MANIFEST, PROTECTED, build_site
from .config import Config


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def old_manifest(root: Path) -> list[str]:
    path = root / MANIFEST
    if path.exists():
        try:
            return json.loads(path.read_text()).get("files", [])
        except (ValueError, OSError):
            return []
    # First publish over an org-page site: treat every tracked file as
    # generated so stale output is pruned.  Protected paths are skipped below.
    tracked = git(root, "ls-files", check=False)
    return tracked.stdout.splitlines() if tracked.returncode == 0 else []


def prune(root: Path, previous: list[str], current: set[str]) -> list[str]:
    removed = []
    for rel in previous:
        if rel in current or rel.startswith(PROTECTED) or rel == MANIFEST:
            continue
        path = root / rel
        if path.is_file():
            path.unlink()
            removed.append(rel)
            parent = path.parent
            while parent != root and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
    return removed


def ensure_branch(repo: Path, branch: str, remote: str) -> None:
    """Create a local branch from the remote before adding a worktree.

    Actions checks out only the triggering branch, so the HTML branch often
    exists as a remote-tracking ref but not locally.
    """
    local = git(repo, "rev-parse", "--verify", f"refs/heads/{branch}", check=False)
    remote_ref = git(
        repo, "rev-parse", "--verify", f"refs/remotes/{remote}/{branch}", check=False
    )
    if local.returncode != 0 and remote_ref.returncode == 0:
        git(repo, "branch", branch, f"{remote}/{branch}")


def publish(config: Config, push: bool | None = None, dry_run: bool = False) -> str:
    repo = config.root
    push = config.push if push is None else push
    ensure_branch(repo, config.html_branch, config.remote)
    with tempfile.TemporaryDirectory(prefix="obsidian-page-") as temp:
        worktree = Path(temp) / "site"
        worktree.parent.mkdir(parents=True, exist_ok=True)
        git(repo, "worktree", "add", "--force", str(worktree), config.html_branch)
        try:
            previous = old_manifest(worktree)
            files = build_site(config, worktree)
            removed = prune(worktree, previous, set(files))
            git(worktree, "add", "-A")
            changed = git(worktree, "diff", "--cached", "--quiet", check=False)
            has_changes = changed.returncode == 1
            if has_changes and not dry_run:
                git(worktree, "commit", "-m", config.message)
            if has_changes and push and not dry_run:
                git(worktree, "push", config.remote, config.html_branch)
            action = "would update" if dry_run else "updated"
            summary = (
                f"{action} {len(files)} files on {config.html_branch}, "
                f"removed {len(removed)}"
            )
            if not has_changes:
                summary = f"no changes on {config.html_branch}"
            return summary
        finally:
            git(repo, "worktree", "remove", "--force", str(worktree), check=False)
