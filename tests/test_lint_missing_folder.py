"""The one answer a linter must never give is a clean bill for something it never read."""

import pytest

from runbook import lint
from runbook.__main__ import main


def test_a_folder_that_is_not_there_is_an_error(tmp_path):
    with pytest.raises(lint.NoRunbooks, match="not a folder"):
        lint.check(tmp_path / "tpyo")


def test_a_file_given_where_a_folder_was_meant_is_an_error(tmp_path):
    page = tmp_path / "runbook.md"
    page.write_text("# Title\n\nSome text that is long enough to be worth indexing here.\n", encoding="utf-8")
    with pytest.raises(lint.NoRunbooks, match="not a folder"):
        lint.check(page)


def test_a_folder_with_no_markdown_in_it_says_so(tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    assert [p.message for p in lint.check(tmp_path)] == [
        "no .md files here, so there is nothing to search or cite"
    ]


def test_it_used_to_report_a_clean_folder_that_did_not_exist(tmp_path, capsys):
    assert main(["--docs", str(tmp_path / "tpyo"), "lint"]) == 2
    out = capsys.readouterr()
    assert "No problems found" not in out.out
    assert "no runbooks to check" in out.err


def test_a_real_folder_still_lints(tmp_path, capsys):
    (tmp_path / "ok.md").write_text(
        "# Checkout\n\n## Rollback\n\n" + "Roll back the last deploy and watch the error rate settle. " * 3,
        encoding="utf-8",
    )
    assert main(["--docs", str(tmp_path), "lint"]) == 0
    assert "No problems found" in capsys.readouterr().out
