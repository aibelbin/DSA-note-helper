"""List solution files and decide if their tests pass."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

IGNORED_FILES = {"main.py", "__init__.py"}
FAIL_MARKERS = ("FAIL", "FAILED", "ERROR", "SOME TESTS FAILED", "Traceback (most recent call last)")
PASS_MARKERS = ("ALL TESTS PASSED", "PASS")


@dataclass
class TestResult:
    status: str  # "pass" | "fail" | "unclear"
    output: str
    reason: str

    @property
    def summary(self) -> str:
        return self.reason


def list_solution_files(solutions_dir: Path) -> list[Path]:
    if not solutions_dir.is_dir():
        return []
    files = [
        p
        for p in solutions_dir.glob("*.py")
        if p.is_file()
        and not p.name.startswith(".")
        and p.name not in IGNORED_FILES
    ]
    return sorted(files, key=lambda p: p.name.lower())


def find_solution_file(solutions_dir: Path, name: str) -> Path:
    """Resolve a file name given in chat, staying inside the solutions folder."""
    clean = name.strip().strip("`'\"")
    if not clean:
        raise ValueError("No file name given.")
    if "/" in clean or "\\" in clean or ".." in clean:
        raise ValueError(f"Use a file name only, not a path: {clean}")
    if not clean.endswith(".py"):
        clean += ".py"
    path = (solutions_dir / clean).resolve()
    root = solutions_dir.resolve()
    if path.parent != root:
        raise ValueError(f"File is not in the solutions folder: {clean}")
    if not path.is_file():
        raise FileNotFoundError(f"File not found in solutions folder: {clean}")
    return path


def _failure_count(output: str) -> int:
    total = 0
    for match in re.finditer(r"(?im)^\s*Failed\s*:\s*(\d+)", output):
        total += int(match.group(1))
    for match in re.finditer(r"(?i)(\d+)\s+TEST\(S\)\s+FAILED", output):
        total += int(match.group(1))
    return total


def parse_test_output(exit_code: int, output: str) -> TestResult:
    """Decide pass/fail/unclear from exit code and printed test output."""
    if exit_code != 0:
        return TestResult("fail", output, f"the file exited with code {exit_code}")

    text = (output or "").strip()
    if not text:
        return TestResult("unclear", output, "no test output was printed")

    failed = _failure_count(text)
    if failed > 0:
        return TestResult("fail", output, f"{failed} test(s) failed")

    for marker in FAIL_MARKERS:
        if marker in ("FAIL", "FAILED"):
            if re.search(rf"\b{marker}\b", text):
                return TestResult("fail", output, f"output contains {marker}")
        elif marker in text:
            return TestResult("fail", output, f"output contains {marker}")

    if any(marker in text for marker in PASS_MARKERS):
        return TestResult("pass", output, "tests passed")

    return TestResult("pass", output, "exited cleanly with no failure markers")


def run_tests(path: Path, solutions_dir: Path, timeout: int = 60) -> TestResult:
    """Run the solution file's inline tests with uv."""
    cmd = ["uv", "run", "--project", str(solutions_dir), "python", str(path)]
    try:
        completed = subprocess.run(
            cmd,
            cwd=str(solutions_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        out = ""
        if exc.stdout:
            out = exc.stdout if isinstance(exc.stdout, str) else exc.stdout.decode(errors="replace")
        return TestResult("unclear", out, f"tests timed out after {timeout} s")
    except FileNotFoundError as exc:
        return TestResult("unclear", "", f"could not run uv: {exc}")

    output = (completed.stdout or "") + (completed.stderr or "")
    return parse_test_output(completed.returncode, output)
