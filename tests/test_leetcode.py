import json
import urllib.error
from pathlib import Path

import pytest

from dsa_notes import leetcode
from dsa_notes.leetcode import LeetCodeError, fetch_problem, html_to_markdown


def test_html_to_markdown_keeps_text_code_and_lists():
    html = (
        "<p>Given an array <code>nums</code> and <strong>target</strong>.</p>"
        "<ul><li>One</li><li>Two</li></ul>"
        "<pre><strong>Input:</strong> nums = [2,7,11,15], target = 9</pre>"
    )
    text = html_to_markdown(html)
    assert "Given an array `nums` and **target**." in text
    assert "- One" in text
    assert "- Two" in text
    assert "Input:" in text


def test_fetch_problem_uses_cache_without_network(tmp_path: Path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    cached = {
        "title": "Two Sum",
        "titleSlug": "two-sum",
        "content": "<p>Find two numbers.</p>",
    }
    (cache / "two-sum.json").write_text(json.dumps(cached), encoding="utf-8")

    def boom(*args, **kwargs):
        raise AssertionError("network must not be called on a cache hit")

    monkeypatch.setattr(leetcode, "_request_question", boom)
    stmt = fetch_problem("two-sum", cache)
    assert stmt.title == "Two Sum"
    assert "Find two numbers." in stmt.content_md


def test_fetch_problem_writes_cache(tmp_path: Path, monkeypatch):
    cache = tmp_path / "cache"
    question = {
        "title": "Binary Search",
        "titleSlug": "binary-search",
        "content": "<p>Search a sorted array.</p>",
    }
    monkeypatch.setattr(leetcode, "_request_question", lambda slug, timeout=20: question)
    stmt = fetch_problem("binary-search", cache)
    assert "Search a sorted array." in stmt.content_md
    saved = json.loads((cache / "binary-search.json").read_text(encoding="utf-8"))
    assert saved["titleSlug"] == "binary-search"


def test_fetch_problem_network_error_raises(tmp_path: Path, monkeypatch):
    def fail(req, timeout=20):
        raise urllib.error.URLError("no network")

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    with pytest.raises(LeetCodeError):
        fetch_problem("two-sum", tmp_path / "cache")
