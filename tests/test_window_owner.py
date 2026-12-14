"""A window without a name is read as part of the named window it hangs in, and out of a play,
with no window, the blocks under the root are read as the screen.

The building choice of the holding view is a window with a `widgetid` and no name, solid and
stacked on top of its parent. Taken for the window on top, it stopped the reading at a window
called '' (measured 10 December 2026 on Harold, 1.21.1.1).
"""
import types

import pytest

from product.engine import widgettree
from product.reader import hud, reader
from product.reading import topwindow

WINDOW, PANEL = 7, 8        # two classes: a window, and anything else
ROOT, HOLDING, BOX, CHOICE, QUEUE = 1, 2, 3, 4, 5

NODES: widgettree.Nodes = {HOLDING: (WINDOW, 0.0, 0.0, 10.0, 10.0, ROOT, 'holding_view', ''),
                           BOX: (PANEL, 0.0, 0.0, 10.0, 10.0, HOLDING, 'named_box', ''),
                           CHOICE: (WINDOW, 0.0, 0.0, 10.0, 10.0, BOX, '', ''),
                           QUEUE: (WINDOW, 0.0, 0.0, 10.0, 10.0, ROOT, 'build_queue_window', '')}


def test_a_named_window_is_read_as_itself() -> None:
    assert topwindow.owner(NODES, QUEUE, {WINDOW}) == QUEUE


def test_a_nameless_window_is_read_as_the_named_window_above_it() -> None:
    assert topwindow.owner(NODES, CHOICE, {WINDOW}) == HOLDING


def test_a_nameless_window_under_no_named_window_is_no_window_to_read() -> None:
    """The main menu draws one, and the reader stopped there after Exit to Main Menu
    (13 December 2026, Harold)."""
    loose: widgettree.Nodes = {CHOICE: (WINDOW, 0.0, 0.0, 10.0, 10.0, ROOT, '', '')}
    assert topwindow.owner(loose, CHOICE, {WINDOW}) is None


LAYER, MENU, INNER, SETTINGS, SETTING = 20, 21, 22, 23, 24
SCREEN: widgettree.Nodes = {LAYER: (PANEL, 0.0, 0.0, 10.0, 10.0, ROOT, '_layer_', ''),
                            MENU: (PANEL, 0.0, 0.0, 10.0, 10.0, LAYER, 'mainmenu_panel_bottom', ''),
                            INNER: (PANEL, 0.0, 0.0, 10.0, 10.0, MENU, 'setting_title', ''),
                            SETTINGS: (WINDOW, 0.0, 0.0, 10.0, 10.0, ROOT, 'jomini_settings_window', ''),
                            SETTING: (PANEL, 0.0, 0.0, 10.0, 10.0, SETTINGS, 'setting_title', '')}
BLOCKS = {'mainmenu_panel_bottom', 'setting_title'}


def test_a_block_is_the_highest_of_its_chain_in_no_named_window() -> None:
    """The main menu is the block `mainmenu_panel_bottom` under the layer `_layer_`, and the blocks
    of the settings hang in the settings window (14 December 2026, Harold)."""
    assert topwindow.blocks(SCREEN, BLOCKS, {WINDOW}) == [MENU]


def test_out_of_a_play_with_no_window_the_blocks_are_the_screen(monkeypatch: pytest.MonkeyPatch) -> None:
    """In a play the bare screen stays the top bar and the map, which the reader reads itself."""
    found = reader.Reader.__new__(reader.Reader)
    found.pid, found.parts = 0, BLOCKS
    found.game = types.SimpleNamespace(tree=lambda: SCREEN, window_classes={WINDOW})    # type: ignore[assignment]
    monkeypatch.setattr(topwindow, 'stack', lambda _pid, _game, _nodes: [])
    monkeypatch.setattr(topwindow, 'seen', lambda _pid, _nodes, candidates, _named_as: [
        (address, SCREEN[address][6]) for address in candidates])
    assert found.windows() == (SCREEN, [(MENU, 'mainmenu_panel_bottom')])
    monkeypatch.setattr(hud, 'clock', lambda _nodes: 1)
    assert found.windows() == (SCREEN, [])
