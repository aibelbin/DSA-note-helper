import subprocess
from pathlib import Path

from dsa_notes import sync


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)


def _setup_remote(tmp_path: Path) -> tuple[Path, Path, Path]:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    work = tmp_path / "work"
    subprocess.run(["git", "clone", str(remote), str(work)], check=True, capture_output=True)
    _git(work, "config", "user.email", "test@localhost")
    _git(work, "config", "user.name", "Test")
    return remote, work, tmp_path


def test_commit_and_push_then_pull(tmp_path: Path):
    remote, work, base = _setup_remote(tmp_path)
    (work / "hello.md").write_text("hi\n", encoding="utf-8")
    result = sync.commit_and_push(work, "notes: test")
    assert result.ok, result.message
    assert "pushed" in result.message

    other = base / "other"
    subprocess.run(["git", "clone", str(remote), str(other)], check=True, capture_output=True)
    assert (other / "hello.md").read_text(encoding="utf-8") == "hi\n"

    (work / "two.md").write_text("2\n", encoding="utf-8")
    assert sync.commit_and_push(work, "notes: two").ok
    assert sync.pull(other).ok
    assert (other / "two.md").read_text(encoding="utf-8") == "2\n"


def test_push_failure_keeps_local_commit(tmp_path: Path):
    remote, work, base = _setup_remote(tmp_path)
    _git(work, "remote", "set-url", "origin", str(base / "does-not-exist.git"))
    (work / "note.md").write_text("x\n", encoding="utf-8")
    result = sync.commit_and_push(work, "notes: local")
    assert not result.ok
    assert "push failed" in result.message
    log = subprocess.run(
        ["git", "log", "--oneline", "-1"], cwd=str(work), capture_output=True, text=True
    )
    assert "notes: local" in log.stdout


def test_pull_on_empty_remote_and_non_repo(tmp_path: Path):
    remote, work, _ = _setup_remote(tmp_path)
    result = sync.pull(work)
    assert result.ok
    assert "empty" in result.message

    plain = tmp_path / "plain"
    plain.mkdir()
    assert not sync.pull(plain).ok
    assert not sync.commit_and_push(plain, "x").ok
