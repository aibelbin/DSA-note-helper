"""Git sync for the notes vault."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SyncResult:
    ok: bool
    message: str


def _git(repo: Path, *args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _err_text(proc: subprocess.CompletedProcess) -> str:
    text = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()
    return text[-500:] if text else f"git exited with code {proc.returncode}"


def is_repo(repo: Path) -> bool:
    return (repo / ".git").exists()


def pull(repo: Path, timeout: int = 60) -> SyncResult:
    """Pull the notes repo before start. Report conflicts instead of guessing."""
    if not is_repo(repo):
        return SyncResult(False, f"Notes folder is not a git repo: {repo}")
    remote = _git(repo, "remote")
    if remote.returncode != 0 or not remote.stdout.strip():
        return SyncResult(False, f"Notes repo has no remote: {repo}")
    try:
        status = _git(repo, "status", "--porcelain", timeout=timeout)
        if status.returncode == 0 and status.stdout.strip():
            add = _git(repo, "add", "-A", timeout=timeout)
            if add.returncode != 0:
                return SyncResult(False, f"git add failed: {_err_text(add)}")
            commit = _git(repo, "commit", "-m", "notes: local edits", timeout=timeout)
            if commit.returncode != 0 and "nothing to commit" not in _err_text(commit).lower():
                return SyncResult(False, f"could not commit local notes: {_err_text(commit)}")
        proc = _git(repo, "pull", "--rebase", timeout=timeout)
    except subprocess.TimeoutExpired:
        return SyncResult(False, "git pull timed out")
    if proc.returncode == 0:
        return SyncResult(True, "pulled latest notes")
    text = _err_text(proc)
    lowered = text.lower()
    if (
        "couldn't find remote ref" in lowered
        or "no such remote ref" in lowered
        or "no such ref was fetched" in lowered
    ):
        return SyncResult(True, "remote is empty")
    if "conflict" in lowered or "could not apply" in lowered:
        return SyncResult(False, "notes have a merge conflict. Fix it in the notes repo with git, then restart.")
    return SyncResult(False, f"git pull failed: {text}")


def commit_and_push(
    repo: Path, message: str, files: list[str] | None = None, timeout: int = 60
) -> SyncResult:
    """Commit notes and push to fox. A failed push keeps the local commit."""
    if not is_repo(repo):
        return SyncResult(False, f"Notes folder is not a git repo: {repo}")
    to_add = files if files else ["."]
    try:
        add = _git(repo, "add", *to_add, timeout=timeout)
        if add.returncode != 0:
            return SyncResult(False, f"git add failed: {_err_text(add)}")
        commit = _git(repo, "commit", "-m", message, timeout=timeout)
        if commit.returncode != 0:
            text = _err_text(commit).lower()
            if "nothing to commit" in text or "nothing added to commit" in text:
                return SyncResult(True, "nothing to commit")
            return SyncResult(False, f"git commit failed: {_err_text(commit)}")
        push = _git(repo, "push", "-u", "origin", "HEAD", timeout=timeout)
        if push.returncode != 0:
            return SyncResult(
                False, f"push failed (the commit stays local): {_err_text(push)}"
            )
        return SyncResult(True, "saved, committed and pushed")
    except subprocess.TimeoutExpired:
        return SyncResult(False, "git timed out")
