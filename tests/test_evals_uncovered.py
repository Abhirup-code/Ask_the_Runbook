"""An empty expect list means the runbooks do not cover the question, which this module
supports everywhere: load_questions accepts one and unanswerable() selects them."""

from runbook.docs import Section
from runbook.evals import UNCOVERED, load_questions, run, unanswerable
from runbook.search import Index

SECTIONS = [Section("a#0", "A", "Rollback", "Roll back the deploy and watch the error rate.")]
INDEX = Index(SECTIONS)


def test_a_question_with_nothing_to_find_does_not_raise():
    result = run(INDEX, [{"question": "what is the dns record", "expect": []}])
    assert result.total == 1
    assert result.docs == (UNCOVERED,)


def test_it_is_not_counted_as_a_retrieval_miss():
    """Otherwise the score falls as a team writes down more of what it has not documented."""
    result = run(INDEX, [{"question": "what is the dns record", "expect": []}])
    assert result.misses == []
    assert result.hits == 0


def test_a_real_miss_is_still_reported():
    result = run(INDEX, [{"question": "unrelated words entirely", "expect": ["a#9"]}])
    assert len(result.misses) == 1


def test_the_whole_file_can_be_passed_straight_in(tmp_path):
    path = tmp_path / "q.jsonl"
    path.write_text(
        '{"question": "how do I roll back", "expect": ["a#0"]}\n{"question": "dns record", "expect": []}\n',
        encoding="utf-8",
    )
    questions = load_questions(path)
    assert len(unanswerable(questions)) == 1
    result = run(INDEX, questions)  # used to raise IndexError
    assert result.total == 2
    assert result.hits == 1
