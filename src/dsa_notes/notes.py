"""Note templates, Markdown builders, and saving notes into the vault."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .catalogue import Problem, categories

INDEX_NAME = "NeetCode 150.md"


def _quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _tagify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def problem_frontmatter(problem: Problem, solved: bool) -> str:
    tags = ["dsa/neetcode150", f"dsa/{_tagify(problem.category)}"]
    lines = [
        "---",
        "type: problem",
        f"problem: {problem.number}",
        f"title: {_quote(problem.title)}",
        f"difficulty: {problem.difficulty}",
        f"category: {_quote(problem.category)}",
        f"link: {problem.link}",
        f"solved: {'true' if solved else 'false'}",
        f"tags: [{', '.join(tags)}]",
        "---",
    ]
    return "\n".join(lines) + "\n"


def topic_frontmatter(category: str) -> str:
    return "\n".join(
        [
            "---",
            "type: topic",
            f"category: {_quote(category)}",
            "tags: [dsa/neetcode150]",
            "---",
        ]
    ) + "\n"


def strip_frontmatter(text: str) -> str:
    body = (text or "").lstrip("\ufeff").strip()
    if body.startswith("---"):
        match = re.match(r"^---\s*\n.*?\n---\s*\n?", body, flags=re.S)
        if match:
            body = body[match.end() :]
    return body.strip()


def ensure_code_section(body: str, code: str) -> str:
    """Put the user's code into ## Code exactly as written."""
    fence = f"```python\n{code.rstrip()}\n```"
    match = re.search(r"(?m)^## Code[ \t]*$", body)
    if match:
        rest = body[match.end() :]
        nxt = re.search(r"(?m)^## ", rest)
        end = match.end() + (nxt.start() if nxt else len(rest))
        tail = body[end:].lstrip("\n")
        return body[: match.end()] + "\n\n" + fence + "\n\n" + tail
    return body.rstrip() + "\n\n## Code\n\n" + fence + "\n"


def ensure_topic_link(body: str, category: str) -> str:
    link = f"[[{category}]]"
    if link in body:
        return body
    match = re.search(r"(?m)^## Links[ \t]*$", body)
    line = f"- {link}"
    if match:
        rest = body[match.end() :]
        nxt = re.search(r"(?m)^## ", rest)
        end = match.end() + (nxt.start() if nxt else len(rest))
        tail = body[end:].lstrip("\n")
        return body[:end].rstrip() + "\n" + line + "\n\n" + tail
    return body.rstrip() + f"\n\n## Links\n\n{line}\n"


def build_problem_note(problem: Problem, body_md: str, code: str, solved: bool) -> str:
    body = strip_frontmatter(body_md)
    body = ensure_code_section(body, code)
    body = ensure_topic_link(body, problem.category)
    return problem_frontmatter(problem, solved) + "\n" + body.strip() + "\n"


def _problem_lines(problems: list[Problem], tick: bool = True) -> str:
    if not problems:
        return "_No notes yet._\n"
    box = "x" if tick else " "
    return "\n".join(f"- [{box}] [[{p.title}]] — {p.difficulty}" for p in problems) + "\n"


def _replace_problems_section(text: str, problems: list[Problem]) -> str:
    lines = _problem_lines(problems, tick=True)
    match = re.search(r"(?m)^## Problems here[ \t]*\n", text)
    if match:
        rest = text[match.end() :]
        nxt = re.search(r"(?m)^## ", rest)
        end = match.end() + (nxt.start() if nxt else len(rest))
        tail = text[end:]
        before = text[: match.end()].rstrip()
        return before + "\n\n" + lines + ("\n" + tail if tail else "")
    return text.rstrip() + "\n\n## Problems here\n\n" + lines


def build_topic_note(category: str, body_md: str, existing: list[Problem]) -> str:
    body = strip_frontmatter(body_md)
    body = re.sub(r"(?ms)^## Problems here[ \t]*\n.*?(?=^## |\Z)", "", body).strip()
    content = topic_frontmatter(category) + "\n"
    if body:
        content += body + "\n\n"
    content += "## Problems here\n\n" + _problem_lines(existing, tick=True)
    return content


def existing_problem_notes(
    notes_dir: Path, category: str, problems: list[Problem]
) -> list[Problem]:
    return [
        p
        for p in problems
        if p.category == category and (notes_dir / p.note_relpath).is_file()
    ]


def note_exists(notes_dir: Path, problem: Problem) -> bool:
    return (notes_dir / problem.note_relpath).is_file()


def index_text(problems: list[Problem], notes_dir: Path) -> str:
    lines = ["# NeetCode 150", ""]
    for category in categories(problems):
        lines.append(f"## [[{category}]]")
        lines.append("")
        for problem in problems:
            if problem.category != category:
                continue
            box = "x" if note_exists(notes_dir, problem) else " "
            lines.append(f"- [{box}] [[{problem.title}]] — {problem.difficulty}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_index(notes_dir: Path, problems: list[Problem]) -> Path:
    path = notes_dir / INDEX_NAME
    notes_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(index_text(problems, notes_dir), encoding="utf-8")
    return path


def save_problem_note(
    notes_dir: Path, problem: Problem, content: str, problems: list[Problem]
) -> list[Path]:
    """Write an approved problem note, update its topic list and the index."""
    path = notes_dir / problem.note_relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if content.endswith("\n") else content + "\n", encoding="utf-8")
    touched = [path]

    topic_path = notes_dir / problem.topic_relpath
    if topic_path.is_file():
        existing = existing_problem_notes(notes_dir, problem.category, problems)
        old = topic_path.read_text(encoding="utf-8")
        topic_path.write_text(_replace_problems_section(old, existing), encoding="utf-8")
        touched.append(topic_path)

    touched.append(write_index(notes_dir, problems))
    return touched


def write_topic_note(notes_dir: Path, category: str, content: str) -> Path:
    path = notes_dir / f"{category}.md"
    notes_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(content if content.endswith("\n") else content + "\n", encoding="utf-8")
    return path


PROBLEM_SYSTEM_PROMPT = """You write short study notes in Markdown for the user's Obsidian vault.
Output only the note body. Do not write YAML frontmatter or a title heading.
Use these exact second-level headings in this order:
## Question
## My approach
## Why it works
## Complexity
## What to remember
## Tests
## Links

Rules:
- Use plain, simple English. Short sentences.
- ## Question: a short version of the problem statement. Do not paste long examples.
- ## My approach: explain the user's own code step by step. Do not swap in a different solution.
- ## Why it works: the key idea and why the code is correct.
- ## Complexity: time and space, with one short reason each.
- ## What to remember: 2 to 4 bullets for review.
- ## Tests: one short line about the test run result.
- ## Links: include the topic wikilink [[<Category>]] and up to 3 related topic wikilinks from the category list. Use only exact category names from the list. Do not invent problem note names.
- The app adds the ## Code section with the user's code. Do not add a ## Code section yourself.
- If the match or the statement is unclear, say so in one line under ## Question instead of inventing details.
"""


def build_problem_draft_messages(
    problem: Problem,
    statement_md: str,
    code: str,
    test_summary: str,
    topic_note_text: str,
    problems: list[Problem],
) -> list[dict]:
    category_list = ", ".join(categories(problems))
    statement = statement_md.strip() or "(No LeetCode statement was fetched. Use the user's tests as the problem description.)"
    topic = topic_note_text.strip()[:4000] if topic_note_text.strip() else "(No topic note yet.)"
    user = (
        f"Problem: {problem.problem_name} ({problem.difficulty})\n"
        f"Category: {problem.category}\n"
        f"LeetCode: {problem.link}\n\n"
        f"All topic categories: {category_list}\n\n"
        f"LeetCode statement:\n{statement[:8000]}\n\n"
        f"User's code:\n```python\n{code[:8000]}\n```\n\n"
        f"Test run result: {test_summary}\n\n"
        f"Current topic note ({problem.category}):\n{topic}\n\n"
        "Write the note body now."
    )
    return [
        {"role": "system", "content": PROBLEM_SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


TOPIC_SYSTEM_PROMPT = """You write a short topic note in Markdown for the user's Obsidian vault.
Output only the note body. Do not write YAML frontmatter or a title heading.
Start with a short plain-English explanation of the topic, then use these exact second-level headings:
## Common patterns
## Pitfalls

Rules:
- Plain, simple English. Short sentences.
- Keep it useful for quick review: what the topic is about, the usual patterns, and common mistakes.
- Do not write a ## Problems here section. The app adds it.
- Only use Obsidian wikilinks for other topic notes when you name exact category names from the list.
"""


def build_topic_draft_messages(
    category: str, category_problems: list[Problem], problems: list[Problem]
) -> list[dict]:
    names = ", ".join(p.title for p in category_problems)
    category_list = ", ".join(categories(problems))
    user = (
        f"Category: {category}\n"
        f"Problems in this category: {names}\n"
        f"All topic categories: {category_list}\n\n"
        "Write the topic note body now."
    )
    return [
        {"role": "system", "content": TOPIC_SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
