"""Between two tooltips the reader gives the one under the real pointer time to show itself.

Measured 16 December 2026 on Ghur, 1.21.2, the pointer on the map beside a feast: after the hover
point goes back, the tooltip of the county under the pointer stands up to 0.2 second later, and a
question asked at once took it for the tooltip of the next picture.
"""
import time

import pytest

from product.engine import channel, gamewindow, onscreen
from product.reading import tooltip

# Seconds until a tooltip stands: the county under the pointer at once, a widget's later.
LATE = {'county': 0.02, 'Awa, 22': 0.2, 'Location': 0.2}


class Game:
    pid = 1


class Clock:
    """The time, the hover point and the tooltip that stands, as the game shows them."""

    def __init__(self) -> None:
        self.now, self.asked = 100.0, [(0.0, 'county')]

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def ask(self, command: str, **_how: float) -> str:
        self.asked.append((self.now, {'hover 10 10': 'Awa, 22', 'hover 20 20': 'Location', 'hover 500 900': 'county'}[command]))
        return ''

    def shown(self) -> tooltip.Tip:
        """What lies under the hover point, once it has been there long enough."""
        stood = [said for at, said in self.asked if self.now - at >= LATE[said]]
        return tooltip.Tip([stood[-1]], [])


def test_the_tooltip_under_the_pointer_is_not_taken_for_the_next(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Clock()
    monkeypatch.setattr(time, 'sleep', clock.sleep)
    monkeypatch.setattr(time, 'time', lambda: clock.now)
    monkeypatch.setattr(tooltip, '_back', 0.0)
    monkeypatch.setattr(channel, 'ask', clock.ask)
    monkeypatch.setattr(gamewindow, 'in_front', lambda _pid: True)
    monkeypatch.setattr(gamewindow, 'pointer', lambda _pid: (500, 900))
    monkeypatch.setattr(onscreen, 'drawing_area', lambda: (1920, 1200))
    monkeypatch.setattr(tooltip, 'root', lambda _game: 1)
    monkeypatch.setattr(tooltip, 'cleared', lambda *_at: True)
    monkeypatch.setattr(tooltip, 'texts', lambda _game, _top: clock.shown())
    said = [tooltip.at(Game(), x, x).lines for x in (10, 20, 10)]      # type: ignore[arg-type]
    assert said == [['Awa, 22'], ['Location'], ['Awa, 22']]
