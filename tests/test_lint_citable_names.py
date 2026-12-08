"""A file the guard will not accept a citation for is one whose every answer is rejected."""

import pytest

from runbook import lint
from runbook.docs import load
from runbook.guard import CITATION, check

BODY = "# Checkout\n\n## Rollback\n\n" + "Roll back the last deploy and watch the error rate settle. " * 3


def problems(tmp_path, filename):
    (tmp_path / filename).write_text(BODY, encoding="utf-8")
    return [p.message for p in lint.check(tmp_path)]


@pytest.mark.parametrize("filename", ["checkout[1].md", "checkout(old).md", "checkout?.md"])
def test_a_name_that_cannot_be_cited_is_reported(tmp_path, filename):
    assert "the name cannot appear in a citation, so answers from it are rejected" in problems(
        tmp_path, filename
    )


@pytest.mark.parametrize(
    "filename", ["checkout-latency.md", "Checkout-Latency.md", "db failover.md", "DB_Failover.md"]
)
def test_an_ordinary_name_is_not_reported(tmp_path, filename):
    assert not any("citation" in m for m in problems(tmp_path, filename))


def test_the_warning_matches_what_the_guard_actually_does(tmp_path):
    """The linter asks the guard's own pattern, so the two cannot drift apart."""
    (tmp_path / "checkout[1].md").write_text(BODY, encoding="utf-8")
    section = load(tmp_path)[0]
    assert not CITATION.fullmatch(f"[{section.id}]")
    verdict = check(f"Roll back the last deploy [{section.id}].", {section.id: section})
    assert not verdict.ok
    assert "cites no section" in " ".join(verdict.problems)
