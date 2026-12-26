"""Note templates, Markdown builders, and saving notes into the vault."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .catalogue import Problem, categories

INDEX_NAME = "NeetCode 150.md"
OVERALL_NAME = "Overall.md"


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


def overall_frontmatter() -> str:
    return "\n".join(
        [
            "---",
            "type: overall",
            "tags: [dsa/neetcode150]",
            "---",
        ]
    ) + "\n"


def overall_initial_text() -> str:
    return (
        overall_frontmatter()
        + "\n# Overall tips and tricks\n\n"
        + "General notes that are not tied to one problem.\n\n"
        + "## Tips and tricks\n"
    )


def ensure_overall_note(notes_dir: Path) -> Path:
    path = notes_dir / OVERALL_NAME
    if not path.is_file():
        notes_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(overall_initial_text(), encoding="utf-8")
    return path


def append_overall_tip(notes_dir: Path, tip: str) -> Path:
    """Add one bullet to the Tips and tricks section of Overall.md."""
    clean = " ".join(tip.split())
    if not clean:
        raise ValueError("No tip text given.")
    path = ensure_overall_note(notes_dir)
    text = path.read_text(encoding="utf-8")
    bullet = f"- {clean}\n"
    heading = "## Tips and tricks"
    if heading not in text:
        text = text.rstrip() + f"\n\n{heading}\n\n" + bullet
        path.write_text(text, encoding="utf-8")
        return path
    start = text.index(heading) + len(heading)
    nxt = re.search(r"(?m)^## ", text[start:])
    end = start + (nxt.start() if nxt else len(text))
    section = text[start:end].rstrip()
    new_section = (section + "\n" if section else "\n\n") + bullet
    tail = text[end:]
    updated = text[:start] + new_section + (("\n" + tail) if tail else "")
    path.write_text(updated, encoding="utf-8")
    return path


def strip_frontmatter(text: str) -> str:
    body = (text or "").lstrip("\ufeff").strip()
    if body.startswith("---"):
        match = re.match(r"^---\s*\n.*?\n---\s*\n?", body, flags=re.S)
        if match:
            body = body[match.end() :]
    return body.strip()


def ensure_topic_section(body: str, category: str) -> str:
    """Make sure the top ## Topic section contains the category wikilink."""
    link = f"[[{category}]]"
    body = body.strip()
    match = re.search(r"(?m)^## Topic[ \t]*$", body)
    if match is None:
        return f"## Topic\n\n{link}\n\n{body}" if body else f"## Topic\n\n{link}"
    rest = body[match.end() :]
    nxt = re.search(r"(?m)^## ", rest)
    end = match.end() + (nxt.start() if nxt else len(rest))
    if link in body[match.end() : end]:
        return body
    return body[: match.end()] + f"\n\n{link}" + body[match.end() :]


def build_problem_note(problem: Problem, body_md: str, solved: bool) -> str:
    body = strip_frontmatter(body_md)
    body = ensure_topic_section(body, problem.category)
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
    lines = ["# NeetCode 150", "", f"General tips: [[Overall]]", ""]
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

    touched.append(ensure_overall_note(notes_dir))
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
## Topic
## Question
## Example
## My approach
## Why it works
## Complexity
## Code
## What to remember

Rules:
- Use plain, simple English. Short sentences.
- ## Topic: start with the exact topic wikilink [[<Category>]] for this problem, then one short sentence that says what this topic is about. Use the exact category name from the list.
- ## Question: a short version of the problem statement. Keep it short.
- ## Example: one test case with its answer, so the reader can see how the problem works. Show it like:
  ```
  Input: nums = [2,7,11,15], target = 9
  Output: [0,1]
  ```
  Add one short line that explains why the output is correct. Take the example from the LeetCode statement or from the user's tests. Do not invent one. If you have no real example, write one short line that says so.
- ## My approach: explain the user's own code step by step. Do not swap in a different solution.
- ## Why it works: the key idea and why the code is correct.
- ## Complexity: time and space, with one short reason each.
- ## Code: a short snippet of the core solving part of the user's code. Keep the user's variable names. Add 1 to 4 short comments inside the code to explain the key steps. Do not include test code or the whole file.
- ## What to remember: 2 to 4 bullets for review.
- Do not add a ## Tests section or a ## Links section.
- Do not invent problem note names. The only wikilink allowed is the topic wikilink in ## Topic.
- If a topic note is given, use its description for the one-line topic sentence.
- If the match or the statement is unclear, say so in one line under ## Question instead of inventing details.
"""


def build_problem_draft_messages(
    problem: Problem,
    statement_md: str,
    code: str,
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
