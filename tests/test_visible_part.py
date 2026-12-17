"""Which part of a widget is in view, which is where a click and a hover go, and what is cut off whole.

Measured 17 December 2026 on Ghur, 1.21.2: two court positions stood with 11 of their 220 points inside
the frame of their list. A click on those opened the position, two of two; on the part under the frame
one opened the encyclopedia and one set the clock running.
"""
import pytest

from product.engine import click, geometry, onscreen, recorded, widgettree
from product.reading import widgets

SCREEN, WINDOW, LIST, POSITION, CUT, ICON = range(1, 7)
CLASSES: dict[int, str | None] = {SCREEN: 'Widget', WINDOW: 'Window', LIST: 'ScrollArea', POSITION: 'PushButton',
                                  CUT: 'Widget', ICON: 'Icon'}


def _nodes(position: float, icon: float) -> widgettree.Nodes:
    """A window with a list 100 high that holds a position, and a widget 60 high that cuts off an icon."""
    return {SCREEN: (0, 0, 0, 1920, 1200, 0, '', ''), WINDOW: (9, 1300, 0, 620, 1200, SCREEN, 'court_window', ''),
            LIST: (0, 0, 1055, 620, 100, WINDOW, '', ''), POSITION: (0, 17, position, 168, 220, LIST, '', ''),
            CUT: (0, 0, 500, 16, 60, WINDOW, '', ''), ICON: (0, 0, icon, 14, 14, CUT, 'soulmate', '')}


@pytest.fixture(autouse=True)
def game(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(onscreen, 'DRAWING_AREA', (1920, 1200))
    monkeypatch.setattr(onscreen, 'flags_for', lambda asked: {a: onscreen.CLIPS if a in (LIST, CUT) else 0 for a in asked})
    monkeypatch.setattr(onscreen, 'is_visible', lambda *_: True)
    monkeypatch.setattr(click, 'window_above', lambda *_: None)
    monkeypatch.setattr(geometry, '_ANCHORS', {})


def _why(nodes: widgettree.Nodes, address: int, point: tuple[float, float] | None = None) -> str | None:
    return click.on_screen(address, nodes, dict.fromkeys(nodes, (1.0, 1.0)), CLASSES, point=point)


def test_a_click_goes_to_the_middle_of_the_part_in_view() -> None:
    scales = dict.fromkeys(_nodes(0, 0), (1.0, 1.0))
    whole, sliver = _nodes(-150, 0), _nodes(89, 0)
    assert geometry.visible(sliver, POSITION, scales) == (1317, 1144, 168, 11)
    assert click.aim(POSITION, sliver, scales) == (1401, 1149) and _why(sliver, POSITION) is None
    assert click.aim(POSITION, whole, scales) == (1401, 1090)           # cut off at both ends of the list
    assert click.aim(ICON, _nodes(0, 20), scales) == (1307, 527)        # in view whole: its own middle


def test_a_widget_cut_off_whole_takes_no_click_and_says_why() -> None:
    assert _why(_nodes(120, 0), POSITION) == 'scrolled out of view'
    assert _why(_nodes(0, -20), ICON) == _why(_nodes(0, 70), ICON) == 'off screen'
    assert _why(_nodes(89, 0), POSITION, (1401, 1149)) is None
    assert _why(_nodes(89, 0), POSITION, (1401, 1182)) == 'scrolled out of view'       # a word under the frame


def test_what_a_widget_that_does_not_scroll_cuts_off_is_not_said_and_a_list_is_said_whole() -> None:
    """Windows of the harvest said soulmate, best friend and nemesis of one person: the column that holds
    these icons is cut off at 60 points, also where it stands in a list itself."""
    def said(nodes: widgettree.Nodes, address: int) -> bool:
        tree: dict[str, recorded.Harvested] = {}
        for a, node in nodes.items():
            x, y = geometry.screen_pos(nodes, a, dict.fromkeys(nodes, (1.0, 1.0)))
            tree[str(a)] = {'address': str(a), 'parent': str(node[5]), 'depth': 0, 'index': 0, 'class': CLASSES[a], 'name': '',
                            'text': None, 'screen_rect': [x, y, node[3], node[4]], 'alpha': 1.0,
                            'state': onscreen.CLIPS if a in (LIST, CUT) else 0}
        return widgets.on_screen(tree[str(address)], tree, (1920, 1200))

    assert [said(_nodes(0, at), ICON) for at in (-14, -13, 20, 59, 60)] == [False, True, True, True, False]
    assert said(_nodes(400, 0), POSITION)
    in_list = {**_nodes(0, 70), CUT: (0, 0, 10, 16, 60, LIST, '', '')}
    assert not said(in_list, ICON) and said({**in_list, ICON: _nodes(0, 20)[ICON]}, ICON)
