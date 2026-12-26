"""List solution files and decide if their tests pass."""

from __future__ import annotations

import difflib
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


STOP_WORDS = {
    "a", "an", "and", "by", "for", "from", "given", "in", "is", "of", "on",
    "or", "the", "to", "with", "return", "find", "number", "numbers",
}


def _words(text: str) -> list[str]:
    """Split camelCase, snake_case, kebab-case and digits into lowercase words."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return re.findall(r"[a-z]+|\d+", spaced.lower())


def _query_words(query: str) -> list[str]:
    words = _words(query)
    kept = [w for w in words if w not in STOP_WORDS]
    return kept or words


def _file_words(path: Path) -> tuple[set[str], set[str]]:
    stem_words = set(_words(path.stem))
    ident_words: set[str] = set()
    try:
        code = path.read_text(encoding="utf-8", errors="replace")[:20000]
    except OSError:
        code = ""
    for match in re.finditer(r"(?m)^\s*(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)", code):
        ident_words.update(_words(match.group(1)))
    return stem_words, ident_words


def _score_file(path: Path, query: str, query_words: set[str]) -> int:
    stem_words, ident_words = _file_words(path)
    all_words = stem_words | ident_words
    score = 0
    squashed_query = re.sub(r"[^a-z0-9]", "", query.lower())
    if squashed_query and squashed_query == path.stem.lower():
        score += 200
    matched = 0
    for word in query_words:
        if word in ident_words:
            score += 25
            matched += 1
        elif word in stem_words:
            score += 20
            matched += 1
        elif len(word) >= 3 and any(word in w for w in all_words):
            score += 10
            matched += 1
        elif len(word) >= 4 and any(w in word for w in all_words if len(w) >= 4):
            score += 8
            matched += 1
    if query_words and matched == len(query_words):
        score += 50
    ratio = difflib.SequenceMatcher(None, squashed_query, path.stem.lower()).ratio()
    score += int(ratio * 50)
    return score


def suggest_solution_files(solutions_dir: Path, query: str, limit: int = 5) -> list[Path]:
    """Rank solution files that look like a fuzzy match for the query."""
    clean = query.strip().strip("`'\"")
    if clean.lower().endswith(".py"):
        clean = clean[:-3]
    query_words = set(_query_words(clean))
    if not clean or not query_words:
        return []
    scored: list[tuple[int, str, Path]] = []
    for path in list_solution_files(solutions_dir):
        score = _score_file(path, clean, query_words)
        if score >= 25:
            scored.append((score, path.name.lower(), path))
    if not scored:
        return []
    scored.sort(key=lambda item: (-item[0], item[1]))
    cutoff = max(25, int(scored[0][0] * 0.75))
    return [path for score, _, path in scored[:limit] if score >= cutoff]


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
