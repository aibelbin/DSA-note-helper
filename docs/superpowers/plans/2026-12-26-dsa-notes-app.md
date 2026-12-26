# DSA Notes App Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the terminal chat app that turns solved NeetCode 150 files into approved Markdown notes in an Obsidian vault, synced through fox.

**Architecture:** Python 3.12 / `uv` / Textual TUI. Small focused modules under `src/dsa_notes/`: config, catalogue, solutions, leetcode, llm, match, state, notes, sync, app. Model and LeetCode calls go through thin clients so tests can fake them.

**Tech Stack:** Python 3.12, uv, Textual, markdownify (HTML to Markdown), pytest.

**Spec:** `docs/superpowers/specs/2026-12-26-dsa-notes-app-design.md`

## Global Constraints

- Never touch `~/vault`. Notes vault is `~/dsa-notes`.
- Never write, update, commit or push a note before the user approves it.
- Never overwrite an existing note without asking: replace / new draft / skip.
- Never put an API key in git. Key lives in `~/.config/dsa-notes/api_key` (mode 600).
- Never modify files in the solutions folder.
- Model provider is OpenAI-compatible and configurable. Default now: OpenCode Zen, `api_base_url = "https://opencode.ai/inference/openai/v1"`, `model = "deepseek-v4.1-flash-free"`. Key comes later from the user.
- Solved check runs `uv run --project <solutions_dir> python <file>`, 60 s timeout. Tests may print failures with exit 0, so parse output markers, not exit code alone.
- Do not invent problem details; if the match is unclear, ask.

## Review Focus

- Solution tests print `Failed : 23` but exit 0 (largest_substring.py) -> must be marked fail.
- Empty output or timeout -> ask the user, do not guess.
- Draft note preview -> keys `a/e/r/s` must not write before `a`.
- Existing note path -> must ask before replacing.
- Push failure after approve -> commit stays locally and the error is shown.
- Filename with spaces or path in `/note` -> reject or resolve safely inside solutions folder.

## File Structure

- `src/dsa_notes/config.py` — load/create config, key, paths.
- `src/dsa_notes/catalogue.py` — load bundled `data/neetcode150.json`.
- `src/dsa_notes/solutions.py` — list solution files, run tests, parse result.
- `src/dsa_notes/leetcode.py` — GraphQL fetch, cache, HTML to Markdown.
- `src/dsa_notes/llm.py` — OpenAI-compatible chat completion.
- `src/dsa_notes/state.py` — confirmed file to problem matches.
- `src/dsa_notes/match.py` — model match prompt and response parsing.
- `src/dsa_notes/notes.py` — templates, frontmatter, code section, topic list, index, save.
- `src/dsa_notes/sync.py` — git pull, commit, push.
- `src/dsa_notes/app.py` — Textual app: chat, preview, key bindings, note flow.
- `src/dsa_notes/__main__.py` — entry point.
- `data/neetcode150.json` — 150 catalogue entries (done).
- `setup.sh` — second-laptop setup.
- `tests/` — pytest for all core modules.

## Tasks

### Task 1: Scaffold and config + catalogue

**Files:** Create `pyproject.toml`, `src/dsa_notes/__init__.py`, `config.py`, `catalogue.py`, `tests/test_config.py`, `tests/test_catalogue.py`.

- [ ] Test: catalogue has 150 unique slugs, expected categories, Two Sum = #1 Easy.
- [ ] Test: missing config raises helpful `ConfigError`; `ensure_config` writes defaults; key file read stripped.
- [ ] Implement and run `uv run pytest tests/test_catalogue.py tests/test_config.py -q`.

### Task 2: Solutions listing and solved check

**Files:** Create `solutions.py`, `tests/test_solutions.py`.

- [ ] Test `parse_test_output`: pass markers, `FAIL`, `Failed : 23`, `Failed : 0`, traceback, nonzero exit, empty output -> unclear, timeout -> unclear.
- [ ] Test `list_solution_files` returns `.py` files only, no venv/hidden.
- [ ] Test `run_tests` on a real temp file with passing and failing tests.
- [ ] Implement `run_tests(path, solutions_dir, timeout=60)` via `uv run --project ... python ...`.

### Task 3: LeetCode fetch + cache

**Files:** Create `leetcode.py`, `tests/test_leetcode.py`.

- [ ] Test HTML to Markdown keeps text, code, lists, examples.
- [ ] Test cache hit avoids network; cache write on success; network failure raises `LeetCodeError`.
- [ ] Implement `fetch_problem(slug, cache_dir)` and `html_to_markdown(html)`.

### Task 4: LLM client, state, match

**Files:** Create `llm.py`, `state.py`, `match.py`, `tests/test_llm_match.py`.

- [ ] Test `LLMClient.chat` sends auth header, model, messages; HTTP error raises `LLMError`.
- [ ] Test `parse_match_response` picks the slug with best score and others; ignores unknown slugs.
- [ ] Test `get_match` / `save_match` round trip in `state.json`.
- [ ] Implement.

### Task 5: Notes templates, save, index

**Files:** Create `notes.py`, `tests/test_notes.py`.

- [ ] Test problem frontmatter fixed from catalogue (`type`, `problem`, `title`, `difficulty`, `category`, `link`, `solved`, `tags`).
- [ ] Test `ensure_code_section` replaces/adds exact code block.
- [ ] Test `save_problem_note` only writes when called (approval gate), creates category folder, updates topic `## Problems here` and `NeetCode 150.md` checkbox.
- [ ] Test existing note detection helper.
- [ ] Implement topic frontmatter, body builders, index builder.

### Task 6: Sync

**Files:** Create `sync.py`, `tests/test_sync.py`.

- [ ] Test commit + push against a local bare remote; push failure reported, commit kept.
- [ ] Implement `pull`, `commit_and_push`.

### Task 7: Textual app and entry point

**Files:** Create `app.py`, `__main__.py`, `tests/test_app.py`.

- [ ] Chat pane + preview pane + input; keys `a/e/r/s`, full-screen preview, input focus toggle.
- [ ] Note flow with questions for failed tests, match confirm, LeetCode errors, existing note.
- [ ] Topic draft after saving a problem note when the topic note is missing.
- [ ] Smoke test app starts with `run_test()`.
- [ ] Run full `uv run pytest -q`.

### Task 8: Fox setup and local config

- [ ] Create bare repos on fox: `~/dsa-notes.git`, `~/dsa-notes-app.git`; clone notes to `~/dsa-notes`; set app remote and push.
- [ ] Write `~/.config/dsa-notes/config.toml`; leave key file for user.
- [ ] Write `setup.sh` and update design doc default provider to OpenCode Zen.
