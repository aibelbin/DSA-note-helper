"""Bundled NeetCode 150 catalogue."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

_CACHE: list["Problem"] | None = None


@dataclass(frozen=True)
class Problem:
    number: int
    title: str
    slug: str
    difficulty: str
    category: str

    @property
    def link(self) -> str:
        return f"https://leetcode.com/problems/{self.slug}/"

    @property
    def display(self) -> str:
        return f"{self.number}. {self.title} ({self.difficulty})"

    @property
    def problem_name(self) -> str:
        return f"{self.number}. {self.title}"

    @property
    def note_relpath(self) -> str:
        return f"{self.category}/{self.title}.md"

    @property
    def topic_relpath(self) -> str:
        return f"{self.category}.md"


def _catalogue_path() -> Path:
    packaged = resources.files("dsa_notes").joinpath("data/neetcode150.json")
    if packaged.is_file():
        return Path(str(packaged))
    repo_path = Path(__file__).resolve().parents[2] / "data" / "neetcode150.json"
    if repo_path.is_file():
        return repo_path
    raise FileNotFoundError("Catalogue data/neetcode150.json not found.")


def load_catalogue(path: Path | None = None, *, fresh: bool = False) -> list[Problem]:
    global _CACHE
    if path is None and _CACHE is not None and not fresh:
        return list(_CACHE)
    raw = json.loads((path or _catalogue_path()).read_text(encoding="utf-8"))
    problems = [
        Problem(
            number=int(item["number"]),
            title=str(item["title"]),
            slug=str(item["slug"]),
            difficulty=str(item["difficulty"]),
            category=str(item["category"]),
        )
        for item in raw
    ]
    if path is None:
        _CACHE = problems
    return list(problems)


def categories(problems: list[Problem]) -> list[str]:
    seen: list[str] = []
    for problem in problems:
        if problem.category not in seen:
            seen.append(problem.category)
    return seen


def find_problem(problems: list[Problem], slug: str) -> Problem | None:
    for problem in problems:
        if problem.slug == slug:
            return problem
    return None


def find_by_number(problems: list[Problem], number: int) -> Problem | None:
    for problem in problems:
        if problem.number == number:
            return problem
    return None
