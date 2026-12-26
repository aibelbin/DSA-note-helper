"""Textual terminal app: chat on the left, note preview on the right."""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Input, Markdown, RichLog, Static

from . import notes, solutions, sync
from .catalogue import Problem, find_by_number, find_problem, load_catalogue
from .config import Config
from .leetcode import LeetCodeError, ProblemStatement, fetch_problem
from .llm import LLMClient
from .match import saved_match_for, suggest_match
from .state import load_state, save_match


@dataclass
class Draft:
    kind: str  # "problem" | "topic"
    text: str
    problem: Problem | None = None
    category: str | None = None
    regenerate: Callable[[], None] | None = None


class DsaNotesApp(App):
    TITLE = "DSA Notes"
    CSS = """
    #split { height: 1fr; }
    #left { width: 1fr; border: round $primary; }
    #right { width: 1fr; border: round $accent; padding: 0 1; }
    #chat { height: 1fr; padding: 0 1; }
    #preview-scroll { height: 1fr; }
    #preview { height: auto; }
    #preview-banner { height: auto; padding: 0 0 1 0; color: $warning; text-style: bold; }
    #input { dock: bottom; }
    Screen.preview-full #left { display: none; }
    Screen.preview-full #right { width: 100%; }
    """
    BINDINGS = [
        Binding("a", "approve", "Approve"),
        Binding("e", "edit", "Edit"),
        Binding("r", "retry", "Retry"),
        Binding("s", "skip", "Skip"),
        Binding("f", "toggle_preview", "Full preview"),
        Binding("up", "scroll_preview('up')", "Scroll up", show=False),
        Binding("down", "scroll_preview('down')", "Scroll down", show=False),
        Binding("pageup", "scroll_preview('page_up')", "Preview page up", show=False),
        Binding("pagedown", "scroll_preview('page_down')", "Preview page down", show=False),
        Binding("i", "focus_input", "Type"),
        Binding("escape", "leave_input", "Chat keys", show=False),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self, config: Config):
        super().__init__()
        self.cfg = config
        self.problems = load_catalogue()
        self.client = LLMClient(
            config.api_base_url,
            config.api_key,
            config.model,
            fallback_models=config.fallback_models,
            on_event=lambda message: self.call_from_thread(self._say, message),
        )
        self.draft: Draft | None = None
        self.pending: Callable[[str], None] | None = None
        self.busy = False
        self.history: list[dict] = []
        self.note_ctx: dict[str, Any] = {}
        self.preview_fullscreen = False
        self.last_sync = "not run yet"
        self.batch_queue: list[str] = []
        self.batch_active = False

    # ------------------------------------------------------------------ layout

    def compose(self) -> ComposeResult:
        with Horizontal(id="split"):
            with Vertical(id="left"):
                yield RichLog(id="chat", wrap=True, highlight=False, markup=False)
            with Vertical(id="right"):
                yield Static("Preview — nothing yet", id="preview-banner")
                with VerticalScroll(id="preview-scroll"):
                    yield Markdown("Nothing yet.", id="preview")
        yield Input(
            placeholder="/note <file>   /notes   /status   /help   —   Enter sends, Esc returns to chat keys",
            id="input",
        )
        yield Footer()

    def on_mount(self) -> None:
        self._say("DSA Notes. Approve every note before it is saved.")
        self._say(
            f"Model: {self.cfg.model} at {self.cfg.api_base_url}\n"
            f"Notes: {self.cfg.notes_dir}\nSolutions: {self.cfg.solutions_dir}"
        )
        if not self.cfg.api_key:
            self._say(
                f"API key is not set. Put your key on one line in {self.cfg.key_path} "
                "and run: chmod 600 " + str(self.cfg.key_path)
            )
        self._say("Type /help for commands. Press i to type, Esc to return to chat keys.")
        self.set_focus(None)
        self._bg("Syncing notes", lambda: sync.pull(self.cfg.notes_dir), self._after_startup_pull)

    def _after_startup_pull(self, result: sync.SyncResult) -> None:
        self.last_sync = result.message
        if not result.ok:
            self._say(f"Sync warning: {result.message}")

    # ------------------------------------------------------------------ helpers

    def _say(self, text: str) -> None:
        try:
            self.query_one("#chat", RichLog).write(text)
        except Exception:
            pass

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy

    def _set_preview(self, text: str, banner: str) -> None:
        try:
            self.query_one("#preview-banner", Static).update(banner)
            preview = self.query_one("#preview", Markdown)
            self.run_worker(preview.update(text or "Nothing yet."))
        except Exception:
            pass

    def _ask(self, prompt: str, handler: Callable[[str], None]) -> None:
        self.pending = handler
        self._say(prompt)
        try:
            self.query_one("#input", Input).focus()
        except Exception:
            pass

    def _bg(self, label: str, fn: Callable[[], Any], on_done: Callable[[Any], None]) -> None:
        self._set_busy(True)
        self._say(f"... {label}")

        def run() -> None:
            try:
                result = fn()
            except Exception as exc:  # noqa: BLE001
                self.call_from_thread(self._bg_failed, exc)
                return
            self.call_from_thread(self._bg_done, on_done, result)

        self.run_worker(run, thread=True, exclusive=False)

    def _bg_done(self, on_done: Callable[[Any], None], result: Any) -> None:
        self._set_busy(False)
        on_done(result)

    def _bg_failed(self, exc: Exception) -> None:
        self._set_busy(False)
        self._say(f"Error: {exc}")

    def _clear_draft(self) -> None:
        self.draft = None
        self._set_preview("Nothing yet.", "Preview — nothing yet")

    def _clear_note_ctx(self) -> None:
        self.note_ctx = {}

    # ------------------------------------------------------------------ input

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        event.input.value = ""
        self.set_focus(None)
        if not text:
            return
        if self.busy:
            self._say("Still working. Wait for the current step to finish.")
            return
        if self.pending is not None:
            handler = self.pending
            self.pending = None
            handler(text)
            return
        self._handle_input(text)

    def _handle_input(self, text: str) -> None:
        if text.startswith("/"):
            head, _, arg = text.partition(" ")
            cmd = head.lower()
            arg = arg.strip()
            if cmd == "/help":
                self._say(self._help_text())
            elif cmd == "/note":
                if not arg:
                    self._say("Usage: /note <file or problem>   e.g. /note two sum or /note 1")
                else:
                    self.start_note_flow(arg)
            elif cmd == "/topic":
                self._start_topic_command(arg)
            elif cmd == "/overall":
                self._add_overall_tip(arg)
            elif cmd == "/batch":
                self._start_batch(arg)
            elif cmd == "/notes":
                self._say(self._notes_text())
            elif cmd == "/status":
                self._say(self._status_text())
            elif cmd in ("/quit", "/exit"):
                self.exit()
            else:
                self._say(f"Unknown command: {cmd}. Type /help.")
            return

        match = re.search(
            r"(?i)\b(?:write|make|create|draft)?\s*notes?\s+(?:for|on)\s+([^\s,]+)", text
        )
        if match:
            self.start_note_flow(match.group(1).rstrip(".!?"))
            return
        self._chat_with_model(text)

    def _help_text(self) -> str:
        return (
            "Commands:\n"
            "  /note <file or problem>  start a note (e.g. /note 2sum, /note two sum, /note 1)\n"
            "  /topic <name>  draft the topic note for a category (e.g. /topic Arrays & Hashing)\n"
            "  /overall <tip> add a general tip to Overall.md\n"
            "  /batch [files] queue files and review their drafts one by one\n"
            "                 (no files: all files that have no note yet)\n"
            "  /notes         list saved notes\n"
            "  /status        show config, key, sync and draft state\n"
            "  /help          this help\n"
            "  /quit          quit\n"
            "You can also type: write notes for 2sum.py\n\n"
            "Keys (when the input is not focused):\n"
            "  a  approve and save the draft\n"
            "  e  edit the draft in $EDITOR\n"
            "  r  ask the model for a new draft\n"
            "  s  skip and discard the draft\n"
            "  f  toggle full-screen preview\n"
            "  Up/Down, PageUp/PageDown  scroll the preview\n"
            "  i  type a message or answer\n"
            "  Esc  leave the input box\n"
            "  Ctrl+Q  quit"
        )

    def _notes_text(self) -> str:
        lines: list[str] = []
        for problem in self.problems:
            if notes.note_exists(self.cfg.notes_dir, problem):
                lines.append(f"- {problem.title} ({problem.category}) -> {problem.note_relpath}")
        if not lines:
            return "No notes yet. Start one with /note <file>."
        return "Saved notes:\n" + "\n".join(lines)

    def _status_text(self) -> str:
        key_state = "set" if self.cfg.api_key else "MISSING"
        notes_state = "missing"
        if self.cfg.notes_dir.exists():
            notes_state = "git repo" if sync.is_repo(self.cfg.notes_dir) else "folder, not a git repo"
        files = solutions.list_solution_files(self.cfg.solutions_dir)
        fallback_state = ", ".join(self.cfg.fallback_models) or "none"
        draft_state = (
            f"{self.draft.kind} draft open (not saved)" if self.draft else "no draft"
        )
        pending_state = "yes" if self.pending else "no"
        return (
            f"Config: {self.cfg.config_path}\n"
            f"API key: {self.cfg.key_path} ({key_state})\n"
            f"Model: {self.cfg.model}\n"
            f"Fallback models: {fallback_state}\n"
            f"API base URL: {self.cfg.api_base_url}\n"
            f"Notes dir: {self.cfg.notes_dir} ({notes_state})\n"
            f"Solutions dir: {self.cfg.solutions_dir} ({len(files)} files)\n"
            f"Last sync: {self.last_sync}\n"
            f"Draft: {draft_state}\n"
            f"Waiting for an answer: {pending_state}"
        )

    # ------------------------------------------------------------------ chat

    def _chat_with_model(self, text: str) -> None:
        if not self.client.configured:
            self._say(
                f"API key is missing. Put your key on one line in {self.cfg.key_path} and restart."
            )
            return
        files = [p.name for p in solutions.list_solution_files(self.cfg.solutions_dir)]
        system = (
            "You are a study helper inside a terminal app for NeetCode 150 notes. "
            "Answer short and in plain English. "
            f"Solution files in the folder: {', '.join(files) or 'none'}."
        )
        if self.draft is not None:
            system += f"\n\nCurrent draft note (not saved):\n{self.draft.text[:4000]}"
        messages = (
            [{"role": "system", "content": system}]
            + self.history[-10:]
            + [{"role": "user", "content": text}]
        )
        self._say(f"You: {text}")
        self._bg("Thinking", lambda: self.client.chat(messages), lambda ans: self._after_chat(text, ans))

    def _after_chat(self, user_text: str, answer: str) -> None:
        self._say(f"Assistant:\n{answer}")
        self.history.append({"role": "user", "content": user_text})
        self.history.append({"role": "assistant", "content": answer})
        self.history = self.history[-20:]

    # ------------------------------------------------------------------ note flow

    def _start_batch(self, arg: str) -> None:
        if self.busy:
            self._say("Still working. Wait for the current step to finish.")
            return
        if arg.strip():
            try:
                names = shlex.split(arg)
            except ValueError:
                names = arg.split()
        else:
            names = []
            for path in solutions.list_solution_files(self.cfg.solutions_dir):
                saved = saved_match_for(self.cfg.state_path, path.name, self.problems)
                if saved is None or not notes.note_exists(self.cfg.notes_dir, saved):
                    names.append(path.name)
        if not names:
            self._say("Nothing to do. Every solution file already has a note.")
            return
        self.batch_queue = list(names)
        self.batch_active = True
        self._say(
            f"Batch: {len(names)} file(s) queued. "
            "Approve or skip each draft; the next file starts by itself.\n"
            "Type skip during a file to move on to the next one."
        )
        self._next_batch_item()

    def _next_batch_item(self) -> None:
        if not self.batch_queue:
            self.batch_active = False
            self._say("Batch finished.")
            return
        name = self.batch_queue.pop(0)
        left = len(self.batch_queue)
        self._say(f"Batch: next is {name} ({left} more after this).")
        self.start_note_flow(name)

    def _finish_item(self) -> None:
        if self.batch_active:
            self._next_batch_item()

    def _add_overall_tip(self, tip: str) -> None:
        if not tip:
            self._say("Usage: /overall <tip>   e.g. /overall use a hash map to cut O(n^2) to O(n)")
            return
        try:
            path = notes.append_overall_tip(self.cfg.notes_dir, tip)
        except (OSError, ValueError) as exc:
            self._say(f"Could not write Overall.md: {exc}")
            return
        self._say(f"Saved tip to {path.name}.")
        result = sync.commit_and_push(self.cfg.notes_dir, "notes: overall tip")
        self.last_sync = result.message
        self._say(result.message if result.ok else f"Sync: {result.message}")

    def _start_topic_command(self, arg: str) -> None:
        if not arg:
            self._say("Usage: /topic <category>   e.g. /topic Arrays & Hashing")
            return
        categories = {p.category for p in self.problems}
        match = next((c for c in categories if c.lower() == arg.lower()), None)
        if match is None:
            self._say(f"Unknown topic: {arg}. Type /notes to see categories.")
            return
        if not self.client.configured:
            self._say(
                f"API key is missing. Put your key on one line in {self.cfg.key_path} and restart."
            )
            return
        self._start_topic_flow(match)

    def start_note_flow(self, name: str) -> None:
        try:
            path = solutions.find_solution_file(self.cfg.solutions_dir, name)
        except ValueError as exc:
            self._say(str(exc))
            return
        except FileNotFoundError:
            self._smart_start_note_flow(name)
            return
        self._begin_note_flow(path)

    def _smart_start_note_flow(self, name: str) -> None:
        query = name.strip().strip("`'\"")
        problem = self._problem_for_query(query)
        if problem is not None:
            matches = load_state(self.cfg.state_path).get("matches", {})
            for filename, slug in matches.items():
                if slug == problem.slug:
                    saved = self.cfg.solutions_dir / filename
                    if saved.is_file():
                        self._say(f"Using saved match: {filename} -> {problem.display}.")
                        self._begin_note_flow(saved)
                        return
            query = problem.title
        candidates = solutions.suggest_solution_files(self.cfg.solutions_dir, query)
        if not candidates:
            files = [p.name for p in solutions.list_solution_files(self.cfg.solutions_dir)]
            self._say(
                f"No file matches '{name}'.\n"
                f"Files in the folder: {', '.join(files) or 'none'}"
            )
            self._finish_item()
            return
        if len(candidates) == 1:
            self._begin_note_flow(candidates[0])
            return
        options = "\n".join(f"  {i}. {p.name}" for i, p in enumerate(candidates, 1))
        self._ask(
            f"Which file did you mean for '{name}'?\n{options}\nType a number, or skip.",
            lambda text: self._answer_file_choice(text, candidates),
        )

    def _problem_for_query(self, query: str):
        raw = query.strip().strip("`'\" ")
        if not raw:
            return None
        number = raw.lstrip("#")
        if number.isdigit():
            return find_by_number(self.problems, int(number))
        found = find_problem(self.problems, raw.lower().replace(" ", "-"))
        if found:
            return found
        for problem in self.problems:
            if problem.title.lower() == raw.lower():
                return problem
        return None

    def _answer_file_choice(self, text: str, candidates: list[Path]) -> None:
        answer = text.strip().lower()
        if answer in ("skip", "s", "stop", "cancel"):
            self._say("Skipped. Nothing was saved.")
            self._finish_item()
            return
        if answer.isdigit() and 1 <= int(answer) <= len(candidates):
            self._begin_note_flow(candidates[int(answer) - 1])
            return
        try:
            path = solutions.find_solution_file(self.cfg.solutions_dir, text)
        except (ValueError, FileNotFoundError):
            self._ask(
                "Type a valid number from the list, a file name, or skip.",
                lambda next_text: self._answer_file_choice(next_text, candidates),
            )
            return
        self._begin_note_flow(path)

    def _begin_note_flow(self, path: Path) -> None:
        self._clear_note_ctx()
        self.note_ctx = {"path": path, "filename": path.name}
        self._say(f"Starting note flow for {path.name}.")
        self._bg(
            f"Running tests for {path.name}",
            lambda: solutions.run_tests(path, self.cfg.solutions_dir),
            self._after_tests,
        )

    def _after_tests(self, result: solutions.TestResult) -> None:
        self.note_ctx["test"] = result
        name = self.note_ctx["filename"]
        if result.status == "fail":
            self._say(f"Tests for {name} fail: {result.reason}.")
            self._ask(
                "Type 'skip' to stop, or 'draft' to write a note marked as not solved.",
                self._answer_tests_fail,
            )
        elif result.status == "unclear":
            self._say(f"I cannot tell if the tests for {name} pass: {result.reason}.")
            self._ask("Type 'solved' to continue, or 'skip' to stop.", self._answer_tests_unclear)
        else:
            self._say(f"Tests pass for {name}: {result.reason}.")
            self.note_ctx["solved"] = True
            self._continue_to_match()

    def _answer_tests_fail(self, text: str) -> None:
        answer = text.strip().lower()
        if answer in ("skip", "no", "stop", "s"):
            self._say(f"Skipped {self.note_ctx.get('filename', 'file')}.")
            self._clear_note_ctx()
            self._finish_item()
        elif answer in ("draft", "yes", "y", "anyway", "continue", "c"):
            self.note_ctx["solved"] = False
            self._continue_to_match()
        else:
            self._ask(
                "Type 'skip' to stop, or 'draft' to write a note marked as not solved.",
                self._answer_tests_fail,
            )

    def _answer_tests_unclear(self, text: str) -> None:
        answer = text.strip().lower()
        if answer in ("solved", "yes", "y", "continue", "c"):
            self.note_ctx["solved"] = True
            self._continue_to_match()
        elif answer in ("skip", "no", "stop", "s"):
            self._say(f"Skipped {self.note_ctx.get('filename', 'file')}.")
            self._clear_note_ctx()
            self._finish_item()
        else:
            self._ask("Type 'solved' to continue, or 'skip' to stop.", self._answer_tests_unclear)

    def _continue_to_match(self) -> None:
        filename = self.note_ctx["filename"]
        saved = saved_match_for(self.cfg.state_path, filename, self.problems)
        if saved is not None:
            self._say(f"Using saved match: {filename} -> {saved.display}.")
            self._match_confirmed(saved)
            return
        if not self.client.configured:
            self._say(
                f"API key is missing. Put your key on one line in {self.cfg.key_path} and restart."
            )
            return
        code = self.note_ctx["path"].read_text(encoding="utf-8", errors="replace")
        self._bg(
            f"Matching {filename} to NeetCode 150",
            lambda: suggest_match(filename, code, self.client, self.problems),
            self._after_match,
        )

    def _after_match(self, result: tuple[Problem, list[Problem]]) -> None:
        pick, others = result
        filename = self.note_ctx["filename"]
        self.note_ctx["pick"] = pick
        self.note_ctx["others"] = others
        self._say(f"Matched {filename} -> {pick.display}.")
        self._ask(
            "Confirm? Type y to confirm, n for other choices, or type a problem number. Type skip to stop.",
            self._answer_match,
        )

    def _resolve_choice(self, text: str) -> Problem | None:
        raw = text.strip().strip("`'\" ")
        if not raw:
            return None
        if raw.isdigit():
            return find_by_number(self.problems, int(raw))
        slug = raw.lower().replace(" ", "-")
        found = find_problem(self.problems, slug)
        if found:
            return found
        for problem in self.problems:
            if problem.title.lower() == raw.lower():
                return problem
        return None

    def _answer_match(self, text: str) -> None:
        answer = text.strip().lower()
        if answer in ("skip", "s", "stop", "cancel"):
            self._say("Skipped. Nothing was saved.")
            self._clear_note_ctx()
            self._finish_item()
            return
        if answer in ("y", "yes", "confirm", "ok"):
            self._match_confirmed(self.note_ctx["pick"])
            return
        if answer in ("n", "no", "other", "others"):
            others = self.note_ctx.get("others") or []
            if others:
                options = "\n".join(f"  {p.display}" for p in others)
                self._ask(
                    f"Other choices:\n{options}\nType a problem number or slug, or skip.",
                    self._answer_match_choice,
                )
            else:
                self._ask("No other choices. Type a problem number or slug, or skip.", self._answer_match_choice)
            return
        chosen = self._resolve_choice(text)
        if chosen is not None:
            self._match_confirmed(chosen)
        else:
            self._ask(
                "Type y to confirm, n for other choices, or a problem number. Type skip to stop.",
                self._answer_match,
            )

    def _answer_match_choice(self, text: str) -> None:
        if text.strip().lower() in ("skip", "s", "stop", "cancel"):
            self._say("Skipped. Nothing was saved.")
            self._clear_note_ctx()
            self._finish_item()
            return
        chosen = self._resolve_choice(text)
        if chosen is not None:
            self._match_confirmed(chosen)
        else:
            self._ask("Type a valid problem number or slug, or skip.", self._answer_match_choice)

    def _match_confirmed(self, problem: Problem) -> None:
        filename = self.note_ctx["filename"]
        self.note_ctx["problem"] = problem
        save_match(self.cfg.state_path, filename, problem.slug)
        self._fetch_statement(problem)

    def _fetch_statement(self, problem: Problem) -> None:
        def work() -> tuple[str, Any]:
            try:
                return ("ok", fetch_problem(problem.slug, self.cfg.cache_dir))
            except LeetCodeError as exc:
                return ("err", str(exc))

        self._bg(f"Fetching statement: {problem.display}", work, self._after_pull)

    def _after_pull(self, result: tuple[str, Any]) -> None:
        status, value = result
        if status == "ok":
            statement: ProblemStatement = value
            self.note_ctx["statement"] = statement.content_md
            self._start_problem_draft()
            return
        self.note_ctx["statement"] = ""
        self._say(f"LeetCode fetch failed: {value}")
        self._ask(
            "Type 'retry' to fetch again, 'draft' to write the note from your tests, or 'skip' to move on.",
            self._answer_pull,
        )

    def _answer_pull(self, text: str) -> None:
        answer = text.strip().lower()
        if answer in ("skip", "s", "stop", "cancel"):
            self._say("Skipped. Nothing was saved.")
            self._clear_note_ctx()
            self._finish_item()
        elif answer in ("retry", "r", "try again"):
            self._fetch_statement(self.note_ctx["problem"])
        elif answer in ("draft", "d", "continue", "c"):
            self.note_ctx["statement"] = ""
            self._start_problem_draft()
        else:
            self._ask(
                "Type 'retry' to fetch again, 'draft' to write the note from your tests, or 'skip' to move on.",
                self._answer_pull,
            )

    def _start_problem_draft(self) -> None:
        problem: Problem = self.note_ctx["problem"]
        path: Path = self.note_ctx["path"]
        code = path.read_text(encoding="utf-8", errors="replace")
        solved = bool(self.note_ctx.get("solved", True))
        statement = str(self.note_ctx.get("statement", ""))
        topic_path = self.cfg.notes_dir / problem.topic_relpath
        topic_text = ""
        if topic_path.is_file():
            try:
                topic_text = topic_path.read_text(encoding="utf-8")
            except OSError:
                topic_text = ""
        messages = notes.build_problem_draft_messages(
            problem, statement, code, topic_text, self.problems
        )
        self._bg(
            f"Drafting note for {problem.problem_name}",
            lambda: self.client.chat(messages),
            lambda body: self._show_problem_draft(body, problem, solved),
        )

    def _show_problem_draft(self, body: str, problem: Problem, solved: bool) -> None:
        try:
            content = notes.build_problem_note(problem, body, solved)
        except Exception as exc:  # noqa: BLE001
            self._say(f"Could not build note: {exc}")
            self._finish_item()
            return
        self.draft = Draft(
            kind="problem",
            text=content,
            problem=problem,
            regenerate=self._start_problem_draft,
        )
        self._set_preview(content, "DRAFT — not saved")
        self._say(
            f"Draft ready for {problem.problem_name}.\n"
            "Keys: a approve · e edit · r retry · s skip"
        )
        self.set_focus(None)

    # ------------------------------------------------------------------ topic flow

    def _start_topic_flow(self, category: str) -> None:
        category_problems = [p for p in self.problems if p.category == category]
        messages = notes.build_topic_draft_messages(category, category_problems, self.problems)
        self._bg(
            f"Drafting topic note: {category}",
            lambda: self.client.chat(messages),
            lambda body: self._show_topic_draft(body, category),
        )

    def _show_topic_draft(self, body: str, category: str) -> None:
        existing = notes.existing_problem_notes(self.cfg.notes_dir, category, self.problems)
        content = notes.build_topic_note(category, body, existing)
        self.draft = Draft(
            kind="topic",
            text=content,
            category=category,
            regenerate=lambda: self._start_topic_flow(category),
        )
        self._set_preview(content, "DRAFT — not saved")
        self._say(
            f"Topic note draft ready for {category}.\n"
            "Keys: a approve · e edit · r retry · s skip"
        )
        self.set_focus(None)

    # ------------------------------------------------------------------ actions

    def _require_draft(self) -> Draft | None:
        if self.busy:
            self._say("Still working. Wait for the current step to finish.")
            return None
        if self.draft is None:
            self._say("No draft open. Start one with /note <file>.")
            return None
        return self.draft

    def action_approve(self) -> None:
        draft = self._require_draft()
        if draft is None:
            return
        if draft.kind == "problem":
            assert draft.problem is not None
            existing_path = self.cfg.notes_dir / draft.problem.note_relpath
            if existing_path.is_file():
                try:
                    old = existing_path.read_text(encoding="utf-8")
                except OSError:
                    old = ""
                self._set_preview(old, "EXISTING NOTE — not changed (your draft is waiting)")
                self._say(f"Note already exists: {draft.problem.note_relpath}")
                self._ask(
                    "Type 'replace' to overwrite it, 'new' to keep the old note and start a new draft, or 'skip' to stop.",
                    self._answer_existing,
                )
                return
            self._save_problem(draft.problem, draft.text)
        else:
            assert draft.category is not None
            self._save_topic(draft.category, draft.text)

    def _answer_existing(self, text: str) -> None:
        answer = text.strip().lower()
        draft = self.draft
        if draft is None or draft.kind != "problem" or draft.problem is None:
            return
        if answer in ("replace", "r", "overwrite", "yes", "y"):
            self._save_problem(draft.problem, draft.text)
        elif answer in ("new", "n", "new draft"):
            self._clear_draft()
            self._start_problem_draft()
        elif answer in ("skip", "s", "stop", "cancel"):
            self._clear_draft()
            self._say("Kept the old note. Draft discarded; nothing was saved.")
            self._finish_item()
        else:
            self._ask(
                "Type 'replace' to overwrite it, 'new' to keep the old note and start a new draft, or 'skip' to stop.",
                self._answer_existing,
            )

    def _save_problem(self, problem: Problem, content: str) -> None:
        try:
            notes.save_problem_note(self.cfg.notes_dir, problem, content, self.problems)
        except OSError as exc:
            self._say(f"Could not write note: {exc}")
            return
        self._clear_draft()
        self._say(f"Saved {problem.note_relpath}.")
        result = sync.commit_and_push(self.cfg.notes_dir, f"notes: {problem.title}")
        self.last_sync = result.message
        self._say(result.message if result.ok else f"Sync: {result.message}")
        topic_path = self.cfg.notes_dir / problem.topic_relpath
        if not topic_path.exists():
            if self.client.configured:
                self._say(
                    f"Topic note {problem.topic_relpath} is missing. "
                    "Drafting it now. This can take a minute."
                )
                self._start_topic_flow(problem.category)
            else:
                self._say(
                    f"Topic note {problem.topic_relpath} does not exist yet. "
                    "Set the API key and run the flow again to draft it."
                )
                self._finish_item()
        else:
            self._finish_item()

    def _save_topic(self, category: str, content: str) -> None:
        try:
            notes.write_topic_note(self.cfg.notes_dir, category, content)
        except OSError as exc:
            self._say(f"Could not write topic note: {exc}")
            return
        self._clear_draft()
        self._say(f"Saved {category}.md.")
        result = sync.commit_and_push(self.cfg.notes_dir, f"notes: topic {category}")
        self.last_sync = result.message
        self._say(result.message if result.ok else f"Sync: {result.message}")
        self._finish_item()

    def action_edit(self) -> None:
        draft = self._require_draft()
        if draft is None:
            return
        drafts_dir = self.cfg.cache_dir / "drafts"
        drafts_dir.mkdir(parents=True, exist_ok=True)
        tmp = drafts_dir / "draft.md"
        tmp.write_text(draft.text, encoding="utf-8")
        editor = os.environ.get("EDITOR") or "nvim"
        try:
            with self.suspend():
                subprocess.run(shlex.split(editor) + [str(tmp)], check=False)
        except FileNotFoundError:
            self._say(f"Editor not found: {editor}. Set EDITOR and try again.")
            return
        try:
            draft.text = tmp.read_text(encoding="utf-8")
        except OSError as exc:
            self._say(f"Could not read the edited draft: {exc}")
            return
        self._set_preview(draft.text, "DRAFT — not saved (edited)")
        self._say("Draft edited. Press a to approve, r to retry, or s to skip.")
        self.set_focus(None)

    def action_retry(self) -> None:
        draft = self._require_draft()
        if draft is None:
            return
        if draft.regenerate is None:
            self._say("Cannot retry this draft.")
            return
        regenerate = draft.regenerate
        self._clear_draft()
        self._say("Asking the model for a new draft...")
        regenerate()

    def action_skip(self) -> None:
        draft = self._require_draft()
        if draft is None:
            return
        self._clear_draft()
        self._say("Draft discarded. Nothing was saved.")
        self._finish_item()

    def action_toggle_preview(self) -> None:
        self.preview_fullscreen = not self.preview_fullscreen
        try:
            self.screen.set_class(self.preview_fullscreen, "preview-full")
        except Exception:
            pass

    def action_scroll_preview(self, direction: str) -> None:
        try:
            view = self.query_one("#preview-scroll", VerticalScroll)
        except Exception:
            return
        if direction == "up":
            view.scroll_up(animate=False)
        elif direction == "down":
            view.scroll_down(animate=False)
        elif direction == "page_up":
            view.scroll_page_up(animate=False)
        elif direction == "page_down":
            view.scroll_page_down(animate=False)

    def action_focus_input(self) -> None:
        self.query_one("#input", Input).focus()

    def action_leave_input(self) -> None:
        self.set_focus(None)

    def action_quit(self) -> None:
        self.exit()
