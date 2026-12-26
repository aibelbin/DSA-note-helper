from pathlib import Path

from dsa_notes.catalogue import find_problem, load_catalogue
from dsa_notes.notes import (
    build_problem_note,
    build_topic_note,
    ensure_code_section,
    ensure_topic_link,
    existing_problem_notes,
    note_exists,
    problem_frontmatter,
    save_problem_note,
    strip_frontmatter,
    write_topic_note,
)


def test_problem_frontmatter_is_fixed_from_catalogue():
    problem = find_problem(load_catalogue(), "binary-search")
    fm = problem_frontmatter(problem, solved=True)
    assert fm.startswith("---\n")
    assert "type: problem" in fm
    assert "problem: 704" in fm
    assert 'title: "Binary Search"' in fm
    assert "difficulty: Easy" in fm
    assert 'category: "Binary Search"' in fm
    assert "link: https://leetcode.com/problems/binary-search/" in fm
    assert "solved: true" in fm
    assert "tags: [dsa/neetcode150, dsa/binary-search]" in fm
    assert "solved: false" in problem_frontmatter(problem, solved=False)


def test_strip_frontmatter():
    text = '---\ntype: problem\n---\n\n## Question\n\nHello\n'
    assert strip_frontmatter(text) == "## Question\n\nHello"


def test_ensure_code_section_replaces_or_adds_exact_code():
    code = "def f(x):\n    return x + 1\n"
    body = "## Question\n\nQ\n\n## Code\n\n```python\nold()\n```\n\n## Why it works\n\nY"
    out = ensure_code_section(body, code)
    assert "```python\ndef f(x):\n    return x + 1\n```" in out
    assert "old()" not in out
    assert out.index("## Code") < out.index("## Why it works")
    assert out.index("## Why it works") < len(out)

    body_no_code = "## Question\n\nQ\n"
    out2 = ensure_code_section(body_no_code, code)
    assert "## Code" in out2
    assert "def f(x):\n    return x + 1" in out2


def test_ensure_topic_link():
    body = "## Question\n\nQ\n\n## Links\n\n- [[Graphs]]"
    out = ensure_topic_link(body, "Arrays & Hashing")
    links_part = out[out.index("## Links") :]
    assert "- [[Arrays & Hashing]]" in links_part
    assert "- [[Graphs]]" in links_part
    assert out.count("## Links") == 1

    body2 = "## Question\n\nQ"
    out2 = ensure_topic_link(body2, "Arrays & Hashing")
    assert "## Links" in out2
    assert "- [[Arrays & Hashing]]" in out2

    already = "## Links\n\n- [[Arrays & Hashing]]"
    assert ensure_topic_link(already, "Arrays & Hashing") == already


def test_build_problem_note_uses_catalogue_frontmatter_and_user_code():
    problems = load_catalogue()
    problem = find_problem(problems, "two-sum")
    code = "def twoSum(nums, target):\n    pass\n"
    model_body = (
        "---\ntype: wrong\n---\n\n## Question\n\nFind two numbers.\n\n"
        "## My approach\n\nUse a hash map.\n\n## Links\n\n- [[Arrays & Hashing]]\n"
    )
    note = build_problem_note(problem, model_body, code, solved=True)
    assert note.startswith("---\ntype: problem\nproblem: 1\n")
    assert "type: wrong" not in note
    assert "title: \"Two Sum\"" in note
    assert "```python\ndef twoSum(nums, target):\n    pass\n```" in note
    assert "## Question" in note


def test_save_problem_note_updates_topic_list_and_index(tmp_path: Path):
    problems = load_catalogue()
    problem = find_problem(problems, "two-sum")
    note = build_problem_note(problem, "## Question\n\nQ", "print('hi')", True)

    # Building the draft writes nothing.
    assert not list(tmp_path.rglob("*.md"))

    topic_path = tmp_path / problem.topic_relpath
    topic_path.write_text(
        "---\ntype: topic\n---\n\nArrays are lists.\n\n## Problems here\n\n_No notes yet._\n",
        encoding="utf-8",
    )
    assert not note_exists(tmp_path, problem)
    touched = save_problem_note(tmp_path, problem, note, problems)

    saved = (tmp_path / problem.note_relpath).read_text(encoding="utf-8")
    assert "## Question" in saved
    assert note_exists(tmp_path, problem)

    topic = topic_path.read_text(encoding="utf-8")
    assert "Arrays are lists." in topic
    assert "- [x] [[Two Sum]] — Easy" in topic
    assert "_No notes yet._" not in topic

    index_path = tmp_path / "NeetCode 150.md"
    index = index_path.read_text(encoding="utf-8")
    assert "# NeetCode 150" in index
    assert "## [[Arrays & Hashing]]" in index
    assert "- [x] [[Two Sum]] — Easy" in index
    assert "- [ ] [[Valid Anagram]] — Easy" in index
    assert "## [[Binary Search]]" in index
    assert index_path in touched


def test_build_and_write_topic_note(tmp_path: Path):
    problems = load_catalogue()
    category = "Arrays & Hashing"
    existing = [find_problem(problems, "two-sum")]
    (tmp_path / existing[0].note_relpath).parent.mkdir(parents=True)
    (tmp_path / existing[0].note_relpath).write_text("note", encoding="utf-8")

    body = "## Old\n\n## Problems here\n\n- old line\n\n## Common patterns\n\nHash map."
    content = build_topic_note(category, body, existing)
    assert content.startswith("---\ntype: topic\n")
    assert "## Common patterns" in content
    assert "old line" not in content
    assert "- [x] [[Two Sum]] — Easy" in content
    assert content.index("## Common patterns") < content.index("## Problems here")

    path = write_topic_note(tmp_path, category, content)
    assert path == tmp_path / "Arrays & Hashing.md"
    assert existing_problem_notes(tmp_path, category, problems) == existing
