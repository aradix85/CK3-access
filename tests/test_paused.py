"""`roundguard.unpaused` without the game: a date that stands is not a clock that stands.

On 3 December 2026 five hand routes on Vitale Faliero each began on a date that a message held:
the message pauses with the icon of a stop by hand, the Escape that brings a round to its bare
screen shuts it, and the clock ran through two and a half game years between the routes.
"""
import collections
import time
from typing import cast

import pytest

from product.engine import widgettree
from product.reader import hud
from tools.ck3 import gamecontrol, roundguard

DATE = '12th of May, 1067 AD'


class Standing:
    """A game whose date is `dates` read by read, with these windows drawn."""

    def __init__(self, dates: list[str], drawn: set[str]) -> None:
        self.dates = iter(dates)
        self.drawn = drawn

    def tree(self) -> widgettree.Nodes:
        return {1: (0, 0.0, 0.0, 10.0, 10.0, 0, 'date_text_sp', next(self.dates))}

    def state(self) -> tuple[widgettree.Nodes, collections.Counter[str], set[str]]:
        return self.tree(), collections.Counter(), self.drawn


def unpaused(dates: list[str], drawn: set[str], by_hand: bool, monkeypatch: pytest.MonkeyPatch) -> str | None:
    monkeypatch.setattr(time, 'sleep', lambda _: None)
    monkeypatch.setattr(hud, 'stopped_by_hand', lambda _: by_hand)
    return roundguard.unpaused(cast(gamecontrol.Game, Standing(dates, drawn)))


def test_a_clock_stopped_by_hand_with_a_date_that_stands_is_paused(monkeypatch: pytest.MonkeyPatch) -> None:
    assert unpaused([DATE, DATE], set(), True, monkeypatch) is None


def test_a_message_that_holds_the_date_is_no_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    why = unpaused([DATE, DATE], {roundguard.MESSAGE}, True, monkeypatch)
    assert why is not None and 'a message stands' in why


def test_a_date_an_event_holds_is_no_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    why = unpaused([DATE, DATE], {'character_event'}, False, monkeypatch)
    assert why is not None and 'not stopped by hand' in why


def test_a_date_that_moves_is_no_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    why = unpaused([DATE, '13th of May, 1067 AD'], set(), True, monkeypatch)
    assert why is not None and 'the date moves' in why


def test_a_round_stops_with_the_reason_and_where(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, 'sleep', lambda _: None)
    monkeypatch.setattr(hud, 'stopped_by_hand', lambda _: False)
    with pytest.raises(SystemExit, match='after trade_window: the clock is not stopped by hand'):
        roundguard.require_pause(cast(gamecontrol.Game, Standing([DATE], set())), 'after trade_window')
