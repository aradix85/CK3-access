"""Waiting for a window to stand still, without the game: a layout that comes to rest, an animation
that never does, a window that keeps changing, and the walk of the window put back into the tree.

A window is drawn before its layout has run, so the harvest and the reader wait for it. On
12 November 2026 a chain round on Saru stopped at a nomad's domicile, where the icon of an empty
building slot bobs up and down for as long as the window stands: the same two widgets moved in
every read.
"""
import itertools
import time
from collections.abc import Iterable, Iterator

import pytest

from product.engine import widgettree
from tools.ck3 import windowrecord

SCREEN = 9
WINDOW = 1


def tree(first: float, second: float) -> widgettree.Nodes:
    """A window with two children, each at its own height."""
    return {WINDOW: (0, 0.0, 0.0, 100.0, 100.0, SCREEN, 'window', ''),
            2: (0, 0.0, first, 10.0, 10.0, WINDOW, '', ''),
            3: (0, 0.0, second, 10.0, 10.0, WINDOW, '', '')}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, 'sleep', lambda _: None)


def walks(monkeypatch: pytest.MonkeyPatch, trees: Iterable[widgettree.Nodes]) -> None:
    """The game hands out one tree per walk."""
    reads: Iterator[widgettree.Nodes] = iter(trees)
    monkeypatch.setattr(widgettree, 'widgets', lambda _root: next(reads))


def test_a_layout_that_comes_to_rest_is_returned_where_it_rests(monkeypatch: pytest.MonkeyPatch) -> None:
    walks(monkeypatch, [tree(389, 0), tree(911, 0), tree(911, 0)])
    below, moving = widgettree.settled(WINDOW, 0.5, 10)
    assert below[2][2] == 911 and not moving


def test_a_text_that_changes_is_not_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    late = tree(0, 0)
    late[2] = (*late[2][:7], 'Council')
    walks(monkeypatch, [tree(0, 0), late, late])
    below, moving = widgettree.settled(WINDOW, 0.5, 10)
    assert below[2][7] == 'Council' and not moving


def test_the_same_widgets_moving_in_every_walk_end_the_wait_as_an_animation(monkeypatch: pytest.MonkeyPatch) -> None:
    walks(monkeypatch, (tree(height, 0) for height in itertools.cycle([-0.2, -3.8, -1.3])))
    _, moving = widgettree.settled(WINDOW, 0.5, 10)
    assert moving == [{2}] * widgettree.ANIMATION and widgettree.animation(moving)


def test_other_widgets_moving_from_walk_to_walk_is_no_animation(monkeypatch: pytest.MonkeyPatch) -> None:
    walks(monkeypatch, (tree(read // 2, (read + 1) // 2) for read in itertools.count()))
    _, moving = widgettree.settled(WINDOW, 0.5, 10)
    assert len(moving) == 10 and not widgettree.animation(moving)


def test_the_harvest_records_an_animation_as_it_stands(monkeypatch: pytest.MonkeyPatch,
                                                       capsys: pytest.CaptureFixture[str]) -> None:
    walks(monkeypatch, (tree(height, 0) for height in itertools.cycle([-0.2, -3.8, -1.3])))
    assert windowrecord.settled(tree(5, 5), WINDOW)[3][2] == 0
    assert '1 widgets below 1 never stand still' in capsys.readouterr().out


def test_the_harvest_stops_at_a_window_that_keeps_changing(monkeypatch: pytest.MonkeyPatch) -> None:
    walks(monkeypatch, (tree(read // 2, (read + 1) // 2) for read in itertools.count()))
    with pytest.raises(SystemExit, match='still moving'):
        windowrecord.settled(tree(5, 5), WINDOW)


def test_the_walk_of_a_window_takes_its_place_in_the_tree() -> None:
    """The window keeps its place between its siblings, a widget that went is gone, one that came
    is there, and nothing outside the window is touched."""
    whole: widgettree.Nodes = {SCREEN: (0, 0.0, 0.0, 1920.0, 1200.0, 0, 'screen', ''),
                               7: (0, 0.0, 0.0, 1.0, 1.0, SCREEN, 'before', ''),
                               **tree(389, 0),
                               4: (0, 0.0, 0.0, 1.0, 1.0, 3, 'went', ''),
                               8: (0, 0.0, 0.0, 1.0, 1.0, SCREEN, 'after', '')}
    below = tree(911, 0)
    below[5] = (0, 0.0, 0.0, 1.0, 1.0, 2, 'came', '')
    out = widgettree.grafted(whole, WINDOW, below)
    assert list(out) == [SCREEN, 7, WINDOW, 2, 3, 5, 8]
    assert out[2][2] == 911 and out[7] == whole[7] and out[8] == whole[8]
