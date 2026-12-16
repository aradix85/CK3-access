"""A tooltip that lies over a widget is taken away before the reader hovers or clicks there.

Measured 16 December 2026 on Harold, 1.21.2: with the real pointer resting on the head of the title
window the tooltip "Kingdom" stood fast at (13, 0), 438 by 309, over the row "Kingdom of England".
A hover on the row left it, so the coat of arms there said "Kingdom", and Enter did nothing.
"""
import pytest

from product.engine import channel, geometry, onscreen, widgettree
from product.reading import tooltip

AREA = (1920, 1200)
KINGDOM: tooltip.Box = (13, 0, 438, 309)
ROW = (415, 296)


class Game:
    pid = 1


def _game(monkeypatch: pytest.MonkeyPatch, *standing: list[tooltip.Box]) -> list[str]:
    """A game whose tooltips stand as listed, one look after another and then as the last; gives the
    commands it is asked."""
    looks, asked = list(standing), []

    def ask(command: str, **_how: float) -> str:
        asked.append(command)
        return ''

    monkeypatch.setattr(channel, 'ask', ask)
    monkeypatch.setattr(onscreen, 'drawing_area', lambda: AREA)
    monkeypatch.setattr(tooltip, 'drawn_boxes', lambda _game: looks.pop(0) if len(looks) > 1 else looks[0])
    monkeypatch.setattr(tooltip, 'WAIT', 0.2)
    monkeypatch.setattr(tooltip, 'STEP', 0.01)
    return asked


def test_a_point_no_tooltip_lies_over_is_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _game(monkeypatch, [KINGDOM])
    assert tooltip.cleared(Game(), 415, 700)       # type: ignore[arg-type]
    assert asked == []


def test_the_hover_point_goes_away_until_the_tooltip_is_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _game(monkeypatch, [KINGDOM], [KINGDOM], [])
    assert tooltip.cleared(Game(), *ROW)           # type: ignore[arg-type]
    assert asked == ['hover 1440 900']


def test_a_tooltip_that_stays_is_told(monkeypatch: pytest.MonkeyPatch) -> None:
    _game(monkeypatch, [KINGDOM])
    assert not tooltip.cleared(Game(), *ROW)       # type: ignore[arg-type]


def test_the_place_of_a_tooltip_is_asked_with_the_scale_of_its_root(monkeypatch: pytest.MonkeyPatch) -> None:
    top, shown, text = 1, 2, 3
    below = {2: (0, 0, 0, 0, 0, top), 3: (0, 0, 0, 0, 0, shown)}
    monkeypatch.setattr(tooltip, 'root', lambda _game: top)
    monkeypatch.setattr(widgettree, 'widgets', lambda _top: below)
    monkeypatch.setattr(onscreen, 'shown', lambda _nodes, asked: dict.fromkeys(asked, 0))
    monkeypatch.setattr(geometry, 'scales_for', lambda asked: set(asked))
    monkeypatch.setattr(geometry, 'screen_pos', lambda _nodes, address, scales: (13, 0) if {top, address} <= scales else None)
    monkeypatch.setattr(geometry, 'screen_size', lambda _nodes, _address, _scales: (438, 309))
    assert text in below
    assert tooltip.drawn_boxes(Game()) == [KINGDOM]         # type: ignore[arg-type]


def test_the_spot_is_outside_every_tooltip_before_it_is_far() -> None:
    assert tooltip.spot_away([KINGDOM], *ROW, AREA) == (1440, 900)
    assert tooltip.spot_away([KINGDOM, (1200, 800, 500, 300)], *ROW, AREA) == (1440, 300)
