"""The reader and the harvest take a window through one function, so they say the same lines of it.

Until 17 December 2026 the harvest built its own tree, without line ends: on Ghur, 1.21.2, two of ten
windows read differently, the encyclopedia as 2523 lines for the 4869 of the reader.
"""
from typing import cast

import pytest

from product.engine import onscreen, recorded, widgettree
from product.reading import livewindow
from tools.ck3 import gamecontrol, harvestrecord, windowrecord

WINDOW = 0x10
NODES: widgettree.Nodes = {WINDOW: (7, 0.0, 0.0, 100.0, 50.0, 0, 'council_window', '')}


class Game:
    """What both routes ask of the game: its window classes and whether the console stands open."""
    pid = 1

    def __init__(self) -> None:
        self.window_classes = {7}

    def console_open(self, _nodes: widgettree.Nodes) -> bool:
        return False


def test_both_routes_take_the_tree_of_the_same_function(monkeypatch: pytest.MonkeyPatch) -> None:
    tree = cast(list[recorded.Harvested], [{'address': f'{WINDOW:x}', 'class': 'Window', 'text': None}])
    monkeypatch.setattr(livewindow, 'window_tree', lambda *_: (tree, {WINDOW: (1.0, 1.0)}, {WINDOW: 'Window'}))
    monkeypatch.setattr(widgettree, 'settled', lambda *_: (NODES, []))
    monkeypatch.setattr(onscreen, 'drawn_one', lambda *_: WINDOW)
    monkeypatch.setattr(windowrecord, 'capture', lambda *_: {'capture': '', 'size': [100, 50], 'recognised': []})
    game = cast(gamecontrol.Game, Game())
    kept = windowrecord.record_window(game, 'council_window', NODES, cast(harvestrecord.Header, {}), '', 1, None, 0.0, [])
    assert kept['tree'] is livewindow.record(game, 'council_window', WINDOW, NODES)[0]['tree'] is tree
    assert kept['beside'] == {'10': {'own_rect': [0.0, 0.0, 100.0, 50.0], 'scale': [1.0, 1.0], 'clipped': False}}
