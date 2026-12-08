"""A section id is the file's stem and a number, and a stem is whatever the file is called."""

import pytest

from runbook.docs import Section, load
from runbook.guard import CITATION, check


def section(section_id):
    return Section(section_id, "Doc", "Title", "Roll back and wait.")


@pytest.mark.parametrize(
    "stem",
    ["Checkout-Latency", "DB_Failover", "db failover", "Runbook.v2", "CHECKOUT", "kafka-lag"],
)
def test_a_citation_is_recognised_whatever_the_file_is_called(stem):
    section_id = f"{stem}#0"
    answer = f"Roll back and wait [{section_id}]."
    assert CITATION.findall(answer) == [section_id]
    assert check(answer, {section_id: section(section_id)}).ok


def test_a_capital_letter_used_to_block_a_perfectly_cited_answer(tmp_path):
    (tmp_path / "Checkout-Latency.md").write_text(
        "# Checkout Latency\n\n## Rollback\n\nRoll back and wait.\n", encoding="utf-8"
    )
    found = load(tmp_path)
    assert found[0].id == "Checkout-Latency#0"
    verdict = check(f"Roll back and wait [{found[0].id}].", {found[0].id: found[0]})
    assert verdict.ok, verdict.problems
    assert verdict.cited == ["Checkout-Latency#0"]


def test_an_id_the_agent_never_retrieved_is_still_caught():
    verdict = check("Do the thing [Made-Up#9].", {"real#0": section("real#0")})
    assert not verdict.ok
    assert "never retrieved" in " ".join(verdict.problems)


def test_an_answer_with_no_citation_at_all_is_still_caught():
    verdict = check("Just do it.", {"real#0": section("real#0")})
    assert "cites no section" in " ".join(verdict.problems)


def test_the_number_inside_a_citation_is_not_read_as_a_claim():
    """Stripping citations before counting numbers has to keep working for every name."""
    s = section("Checkout-Latency#7")
    assert check("Roll back and wait [Checkout-Latency#7].", {"Checkout-Latency#7": s}).ok
