"""A window without a name is read as part of the named window it hangs in.

The building choice of the holding view is a window with a `widgetid` and no name, solid and
stacked on top of its parent. Taken for the window on top, it stopped the reading at a window
called '' (measured 10 December 2026 on Harold, 1.21.1.1).
"""
from product.engine import widgettree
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
