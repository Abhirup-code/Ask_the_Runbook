"""Out of range, both of these turned the tool into one that answers nothing and says why badly."""

import pytest

from runbook.__main__ import main


@pytest.mark.parametrize("value", ["5", "50", "-0.1", "1.5", "percent"])
def test_min_coverage_outside_nought_to_one_is_refused(value, capsys):
    with pytest.raises(SystemExit) as exit_code:
        main(["ask", "how do I roll back?", "--min-coverage", value])
    assert exit_code.value.code == 2
    assert "--min-coverage" in capsys.readouterr().err


def test_the_message_says_what_the_number_should_look_like(capsys):
    with pytest.raises(SystemExit):
        main(["ask", "how do I roll back?", "--min-coverage", "50"])
    assert "50% is 0.5" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["85", "-1", "nonsense"])
def test_eval_min_outside_nought_to_one_is_refused(value, capsys):
    with pytest.raises(SystemExit) as exit_code:
        main(["eval", "--min", value])
    assert exit_code.value.code == 2
    assert "--min" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["0", "0.35", "0.9"])
def test_a_share_in_range_is_accepted(value):
    assert main(["eval", "--min", value]) == 0
