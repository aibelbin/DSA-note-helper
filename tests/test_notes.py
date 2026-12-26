from pathlib import Path

from dsa_notes.catalogue import find_problem, load_catalogue
from dsa_notes.notes import (
    build_problem_note,
    build_topic_note,
    ensure_topic_section,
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


def test_ensure_topic_section_adds_category_link_at_top():
    body = "## Question\n\nQ"
    out = ensure_topic_section(body, "Arrays & Hashing")
    assert out.startswith("## Topic\n\n[[Arrays & Hashing]]")
    assert out.index("## Topic") < out.index("## Question")

    already = "## Topic\n\n[[Arrays & Hashing]] — Lists and maps.\n\n## Question\n\nQ"
    assert ensure_topic_section(already, "Arrays & Hashing") == already

    missing_link = "## Topic\n\nLists and maps.\n\n## Question\n\nQ"
    fixed = ensure_topic_section(missing_link, "Arrays & Hashing")
    topic_part = fixed[: fixed.index("## Question")]
    assert "[[Arrays & Hashing]]" in topic_part
    assert fixed.count("## Topic") == 1


def test_build_problem_note_uses_catalogue_frontmatter_and_model_body():
    problems = load_catalogue()
    problem = find_problem(problems, "two-sum")
    model_body = (
        "---\ntype: wrong\n---\n\n## Topic\n\n[[Arrays & Hashing]] — Lists and maps.\n\n"
        "## Question\n\nFind two numbers.\n\n"
        "## Code\n\n```python\nfor i in range(n):\n    # check complement\n    pass\n```\n"
    )
    note = build_problem_note(problem, model_body, solved=True)
    assert note.startswith("---\ntype: problem\nproblem: 1\n")
    assert "type: wrong" not in note
    assert "title: \"Two Sum\"" in note
    assert "## Question" in note
    assert "# check complement" in note
    assert note.index("## Topic") < note.index("## Question")


def test_save_problem_note_updates_topic_list_and_index(tmp_path: Path):
    problems = load_catalogue()
    problem = find_problem(problems, "two-sum")
    note = build_problem_note(problem, "## Question\n\nQ", True)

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
