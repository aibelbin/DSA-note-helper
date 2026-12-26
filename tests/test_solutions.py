import subprocess
from pathlib import Path

import pytest

from dsa_notes import solutions
from dsa_notes.solutions import (
    find_solution_file,
    list_solution_files,
    parse_test_output,
    run_tests,
)


@pytest.mark.parametrize(
    "exit_code, output, expected",
    [
        (0, "ALL TESTS PASSED! 🎉", "pass"),
        (0, "Test 1: PASS | Expected: 1 | Got: 1", "pass"),
        (0, "Failed     : 0\nPassed : 20", "pass"),
        (0, "Failed      : 23\n\nRESULT: 23 TEST(S) FAILED!", "fail"),
        (1, "", "fail"),
        (1, "Test 1: FAIL | Expected: 1 | Got: 2", "fail"),
        (0, "Test 1: FAIL | Expected: 1 | Got: 2", "fail"),
        (0, "Traceback (most recent call last):\nValueError", "fail"),
        (0, "TEST 1: ERROR - boom", "fail"),
        (0, "FAILED test_x", "fail"),
        (0, "", "unclear"),
        (0, "   \n  ", "unclear"),
        (0, "Test Case 8:\nInput: [1, 10]\nOutput: 9", "pass"),
    ],
)
def test_parse_test_output(exit_code, output, expected):
    assert parse_test_output(exit_code, output).status == expected


def test_list_solution_files_skips_helpers(tmp_path: Path):
    (tmp_path / "2sum.py").write_text("print('hi')")
    (tmp_path / "a_solution.py").write_text("print('hi')")
    (tmp_path / "main.py").write_text("print('hi')")
    (tmp_path / "__init__.py").write_text("")
    (tmp_path / ".hidden.py").write_text("")
    (tmp_path / "notes.txt").write_text("")
    names = [p.name for p in list_solution_files(tmp_path)]
    assert names == ["2sum.py", "a_solution.py"]


def test_find_solution_file_is_safe(tmp_path: Path):
    (tmp_path / "2sum.py").write_text("print('hi')")
    assert find_solution_file(tmp_path, "2sum").name == "2sum.py"
    assert find_solution_file(tmp_path, "2sum.py").name == "2sum.py"
    with pytest.raises(ValueError):
        find_solution_file(tmp_path, "../2sum.py")
    with pytest.raises(ValueError):
        find_solution_file(tmp_path, "sub/2sum.py")
    with pytest.raises(FileNotFoundError):
        find_solution_file(tmp_path, "missing.py")


def _make_uv_project(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "tmp-sol"\nversion = "0.1.0"\nrequires-python = ">=3.12"\n'
    )
    return tmp_path


def test_run_tests_finds_pass_and_printed_fail(tmp_path: Path):
    proj = _make_uv_project(tmp_path)
    good = tmp_path / "good.py"
    good.write_text(
        "print('Test 1: PASS')\nprint('ALL TESTS PASSED')\n",
        encoding="utf-8",
    )
    bad = tmp_path / "bad.py"
    bad.write_text(
        "print('Failed      : 2')\nprint('RESULT: 2 TEST(S) FAILED!')\n",
        encoding="utf-8",
    )
    assert run_tests(good, proj, timeout=60).status == "pass"
    assert run_tests(bad, proj, timeout=60).status == "fail"
