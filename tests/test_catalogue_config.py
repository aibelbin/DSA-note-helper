from pathlib import Path

import pytest

from dsa_notes.catalogue import (
    categories,
    find_by_number,
    find_problem,
    load_catalogue,
)
from dsa_notes.config import ConfigError, ensure_config, load_config


def test_catalogue_has_150_unique_problems():
    problems = load_catalogue()
    assert len(problems) == 150
    assert len({p.slug for p in problems}) == 150
    assert len({p.number for p in problems}) == 150
    assert categories(problems)[0] == "Arrays & Hashing"
    assert "Binary Search" in categories(problems)


def test_catalogue_lookup():
    problems = load_catalogue()
    two_sum = find_problem(problems, "two-sum")
    assert two_sum is not None
    assert two_sum.number == 1
    assert two_sum.title == "Two Sum"
    assert two_sum.difficulty == "Easy"
    assert two_sum.category == "Arrays & Hashing"
    assert two_sum.note_relpath == "Arrays & Hashing/Two Sum.md"
    assert find_by_number(problems, 704).slug == "binary-search"
    assert find_problem(problems, "nope") is None


def test_missing_config_raises(tmp_path: Path):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_path)
    assert "config.toml" in str(exc.value)


def test_ensure_config_writes_defaults_and_reads_key(tmp_path: Path):
    cfg = ensure_config(
        config_dir=tmp_path,
        notes_dir=tmp_path / "notes",
        solutions_dir=tmp_path / "sols",
    )
    assert cfg.config_path.is_file()
    assert cfg.notes_dir == tmp_path / "notes"
    assert cfg.solutions_dir == tmp_path / "sols"
    assert cfg.api_key == ""
    assert cfg.model == "deepseek-v4.1-flash-free"
    assert "opencode.ai" in cfg.api_base_url

    cfg.key_path.write_text("  secret-key\n", encoding="utf-8")
    loaded = load_config(tmp_path)
    assert loaded.api_key == "secret-key"


def test_config_missing_required_field(tmp_path: Path):
    (tmp_path / "config.toml").write_text('notes_dir = "/tmp/x"\n', encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_path)
    assert "solutions_dir" in str(exc.value)
