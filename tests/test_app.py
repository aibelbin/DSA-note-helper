import asyncio
from pathlib import Path

from dsa_notes.app import Draft, DsaNotesApp
from dsa_notes.catalogue import find_problem, load_catalogue
from dsa_notes.config import Config


def _cfg(tmp_path: Path) -> Config:
    return Config(
        notes_dir=tmp_path / "notes",
        solutions_dir=tmp_path / "sols",
        api_base_url="http://127.0.0.1:9/v1",
        model="test-model",
        api_key="",
        config_dir=tmp_path / "cfg",
    )


def _two_sum():
    return find_problem(load_catalogue(), "two-sum")


def test_app_starts_and_does_not_write_before_approval(tmp_path: Path):
    cfg = _cfg(tmp_path)
    cfg.notes_dir.mkdir()
    app = DsaNotesApp(cfg)

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            app._handle_input("/help")
            app._handle_input("/status")
            app.action_approve()
            await pilot.pause()
            assert list(cfg.notes_dir.rglob("*.md")) == []

            problem = _two_sum()
            app.draft = Draft(
                kind="problem",
                text="---\ntype: problem\n---\n\n## Question\n\nFind two numbers.\n",
                problem=problem,
            )
            await pilot.pause()
            assert list(cfg.notes_dir.rglob("*.md")) == []

            app.action_approve()
            await pilot.pause()
            assert app.draft is None
            assert (cfg.notes_dir / problem.note_relpath).is_file()
            index = (cfg.notes_dir / "NeetCode 150.md").read_text(encoding="utf-8")
            assert "- [x] [[Two Sum]] — Easy" in index
            assert "- [ ] [[Valid Anagram]] — Easy" in index

    asyncio.run(go())


def test_app_existing_note_is_not_overwritten_without_answer(tmp_path: Path):
    cfg = _cfg(tmp_path)
    problem = _two_sum()
    note_path = cfg.notes_dir / problem.note_relpath
    note_path.parent.mkdir(parents=True)
    note_path.write_text("OLD NOTE\n", encoding="utf-8")
    app = DsaNotesApp(cfg)

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            app.draft = Draft(
                kind="problem",
                text="NEW DRAFT\n",
                problem=problem,
            )
            app.action_approve()
            assert app.pending is not None
            assert note_path.read_text(encoding="utf-8") == "OLD NOTE\n"
            handler = app.pending
            app.pending = None
            handler("skip")
            assert app.draft is None
            assert note_path.read_text(encoding="utf-8") == "OLD NOTE\n"

    asyncio.run(go())
