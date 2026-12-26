"""Match a solution file to a NeetCode 150 catalogue entry."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .catalogue import Problem, find_by_number, find_problem
from .llm import LLMClient, LLMError
from .state import get_match


class MatchError(Exception):
    """Raised when the model answer cannot be read as a catalogue match."""


def saved_match_for(state_path: Path, filename: str, problems: list[Problem]) -> Problem | None:
    slug = get_match(state_path, filename)
    if not slug:
        return None
    return find_problem(problems, slug)


def build_match_messages(
    filename: str, code: str, problems: list[Problem]
) -> list[dict]:
    catalogue_lines = "\n".join(
        f"{p.slug} | {p.number} | {p.title} | {p.difficulty} | {p.category}"
        for p in problems
    )
    system = (
        "You match a coding solution file to its NeetCode 150 problem. "
        "Pick exactly one problem from the catalogue. Reply with JSON only, no prose, "
        'in this shape: {"pick": "<slug>", "others": ["<slug>", "<slug>", "<slug>"], '
        '"reason": "one short sentence"}. '
        "If unsure, still give your best pick. Never invent a slug."
    )
    user = (
        f"Catalogue (slug | number | title | difficulty | category):\n{catalogue_lines}\n\n"
        f"Solution file: {filename}\n\nCode:\n```python\n{code[:8000]}\n```\n\n"
        "Which catalogue entry is this file? Reply with JSON only."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _json_objects(text: str):
    decoder = json.JSONDecoder()
    idx = 0
    while True:
        pos = text.find("{", idx)
        if pos == -1:
            return
        try:
            obj, end = decoder.raw_decode(text[pos:])
        except json.JSONDecodeError:
            idx = pos + 1
            continue
        if isinstance(obj, dict):
            yield obj
        idx = pos + end


def parse_match_response(text: str, problems: list[Problem]) -> list[Problem]:
    """Read pick + alternatives from the model answer, in order, no duplicates."""
    result: list[Problem] = []

    def add(value) -> None:
        problem: Problem | None = None
        if isinstance(value, bool):
            return
        if isinstance(value, (int, float)):
            problem = find_by_number(problems, int(value))
        elif isinstance(value, str):
            raw = value.strip().strip("`'\" ").lower()
            if not raw:
                return
            for candidate in problems:
                if candidate.slug == raw:
                    problem = candidate
                    break
            if problem is None and raw.isdigit():
                problem = find_by_number(problems, int(raw))
            if problem is None:
                num_match = re.match(r"^(\d+)\.\s*", raw)
                if num_match:
                    problem = find_by_number(problems, int(num_match.group(1)))
        if problem is not None and problem not in result:
            result.append(problem)

    for obj in _json_objects(text):
        if "pick" in obj or "others" in obj:
            add(obj.get("pick"))
            others = obj.get("others")
            if isinstance(others, list):
                for item in others:
                    add(item)
            elif isinstance(others, str):
                add(others)

    if not result:
        lowered = text.lower()
        mentions: list[tuple[int, Problem]] = []
        for problem in problems:
            pos = lowered.find(problem.slug)
            if pos != -1:
                mentions.append((pos, problem))
        mentions.sort(key=lambda item: item[0])
        for _, problem in mentions:
            add(problem.slug)

    if not result:
        raise MatchError("The model did not name a valid NeetCode 150 problem.")
    return result


def suggest_match(
    filename: str, code: str, client: LLMClient, problems: list[Problem]
) -> tuple[Problem, list[Problem]]:
    answer = client.chat(build_match_messages(filename, code, problems), temperature=0.0)
    candidates = parse_match_response(answer, problems)
    return candidates[0], candidates[1:4]
