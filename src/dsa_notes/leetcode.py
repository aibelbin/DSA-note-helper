"""Fetch LeetCode problem statements and cache them."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from markdownify import markdownify as md

GRAPHQL_URL = "https://leetcode.com/graphql"
QUERY = """
query questionData($titleSlug: String!) {
  question(titleSlug: $titleSlug) {
    title
    titleSlug
    difficulty
    content
    exampleTestcases
    hints
  }
}
"""


class LeetCodeError(Exception):
    """Raised when the LeetCode statement cannot be fetched."""


@dataclass
class ProblemStatement:
    title: str
    slug: str
    content_md: str


def html_to_markdown(html: str) -> str:
    """Convert LeetCode HTML statement to readable Markdown."""
    if not html:
        return ""
    text = md(html, heading_style="ATX", bullets="-")
    lines = [line.rstrip() for line in text.splitlines()]
    out: list[str] = []
    blank = False
    for line in lines:
        if line.strip() == "":
            if not blank and out:
                out.append("")
            blank = True
        else:
            out.append(line)
            blank = False
    return "\n".join(out).strip()


def _cache_file(cache_dir: Path, slug: str) -> Path:
    return cache_dir / f"{slug}.json"


def _load_cache(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _request_question(slug: str, timeout: int = 20) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"titleSlug": slug}}).encode()
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (dsa-notes)",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise LeetCodeError(f"LeetCode returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise LeetCodeError(f"Network error talking to LeetCode: {exc.reason}") from exc
    except TimeoutError as exc:
        raise LeetCodeError("LeetCode request timed out") from exc

    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise LeetCodeError("LeetCode returned a non-JSON response") from exc

    question = (data.get("data") or {}).get("question")
    if not question:
        raise LeetCodeError(f"LeetCode has no problem for slug '{slug}'")
    return question


def fetch_problem(slug: str, cache_dir: Path, timeout: int = 20) -> ProblemStatement:
    """Return the statement for slug, using the local cache when possible."""
    cache_path = _cache_file(cache_dir, slug)
    question = _load_cache(cache_path)
    if not question or not question.get("content"):
        question = _request_question(slug, timeout=timeout)
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(question), encoding="utf-8")
        except OSError:
            pass
    return ProblemStatement(
        title=str(question.get("title") or ""),
        slug=str(question.get("titleSlug") or slug),
        content_md=html_to_markdown(str(question.get("content") or "")),
    )
