"""numbers() has always stripped digit grouping; durations() did not, and the two are compared."""

import pytest

from runbook.docs import Section
from runbook.guard import check, durations, numbers

SOURCE = Section("a#0", "A", "T", "Page if the backlog is older than 1.2s. Scale to 2000 pods.")
SEEN = {"a#0": SOURCE}


@pytest.mark.parametrize("written", ["1200 ms", "1,200 ms", "1200ms"])
def test_a_span_reads_the_same_with_or_without_grouping(written):
    assert durations(written) == {"1200": {1.2}}


def test_a_grouped_span_is_no_longer_called_invented():
    """1.2s in the runbook, 1,200 ms in the answer: the same span, written two ways."""
    verdict = check("Page after 1,200 ms [a#0].", SEEN)
    assert verdict.ok, verdict.problems


def test_the_comma_free_form_behaves_identically():
    assert check("Page after 1200 ms [a#0].", SEEN).ok


def test_a_grouped_number_that_is_wrong_is_still_caught():
    verdict = check("Scale to 9,000 pods [a#0].", SEEN)
    assert not verdict.ok
    assert "9000" in " ".join(verdict.problems)


def test_a_grouped_number_that_is_right_still_passes():
    assert check("Scale to 2,000 pods [a#0].", SEEN).ok


def test_the_key_matches_how_numbers_writes_it():
    """They are compared through this key, so the two have to agree on the spelling."""
    assert set(durations("after 1,200 ms")) <= numbers("after 1,200 ms")


def test_grouping_is_only_accepted_in_threes():
    assert durations("45,5 m") == {"5": {300.0}}
