"""The budget exists to keep the system prompt and earlier turns inside a small model's window."""

import pytest

from runbook.agent import MIN_ROOM, MORE, Agent
from runbook.docs import Section
from runbook.search import Index


def agent(sections, **kw):
    return Agent(Index(sections), llm=None, **kw)


@pytest.mark.parametrize("room", [MIN_ROOM, 210, 236, 250, 300, 1000])
def test_a_trimmed_section_fits_the_room_it_was_given(room):
    fitted = agent([Section("a#0", "A", "T", "x")])._fit("y" * 5000, rank=1, room=room)
    assert len(fitted) <= room, f"{len(fitted)} characters into {room} of room"


def test_the_top_hit_is_still_never_dropped_however_little_room_is_left():
    fitted = agent([Section("a#0", "A", "T", "x")])._fit("y" * 5000, rank=0, room=10)
    assert fitted is not None
    assert fitted.endswith(MORE)
    assert len(fitted) >= MIN_ROOM


def test_a_later_section_is_dropped_rather_than_squeezed():
    assert agent([Section("a#0", "A", "T", "x")])._fit("y" * 5000, rank=1, room=10) is None


def test_the_whole_search_stays_inside_its_budget():
    sections = [Section(f"s#{n}", "D", f"T{n}", "word " * 900) for n in range(6)]
    seen = {}
    text = agent(sections, results=6, budget=1000)._search("word", seen)
    bodies = sum(len(part.split("\n", 1)[1]) for part in text.split("\n\n") if "\n" in part)
    assert bodies <= 1000, bodies


def test_a_section_that_already_fits_is_untouched():
    assert agent([Section("a#0", "A", "T", "x")])._fit("short", rank=1, room=500) == "short"
