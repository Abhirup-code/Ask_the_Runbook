"""-k 0 blamed the runbooks for a result the flag itself asked for."""

import re

import pytest

from runbook.__main__ import main


@pytest.mark.parametrize("value", ["0", "-1", "2.5", "lots"])
def test_a_result_count_below_one_is_refused(value, capsys):
    with pytest.raises(SystemExit) as exit_code:
        main(["search", "rollback", "-k", value])
    assert exit_code.value.code == 2
    assert "-k" in capsys.readouterr().err


def test_it_used_to_say_the_runbooks_shared_no_words(capsys):
    with pytest.raises(SystemExit):
        main(["search", "rollback", "-k", "0"])
    assert "share no words" not in capsys.readouterr().out


def test_one_result_still_works(capsys):
    assert main(["search", "checkout latency", "-k", "1"]) == 0
    out = capsys.readouterr().out
    assert len(re.findall(r"^\s*\d+\.\d+\s+\[", out, re.MULTILINE)) == 1


def test_a_query_that_really_matches_nothing_still_says_so(capsys):
    assert main(["search", "zzzzqqqq", "-k", "5"]) == 1
    assert "share no words" in capsys.readouterr().out
