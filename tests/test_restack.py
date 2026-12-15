"""`alignment` without the game: the children of a widget in the order the game builds them, and a
widget that restacks itself found behind its siblings, and no other widget.

The holding view of 1.21 declares its building window before its content, and the window calls
`PdxGuiWidget.StackTop` once it is shown: from then on the tree has the content first (measured
2 December 2026 on Harold)."""
from typing import cast

from product.disk import guibuild
from product.engine import recorded
from product.reading import alignment


def on_disk(kind: str, *states: str) -> guibuild.Node:
    return {'type': kind, 'attrs': [], 'children': [
        {'type': 'state', 'attrs': [('name', '_show'), ('on_finish', call)], 'children': []} for call in states]}


def live(*classes: str) -> list[recorded.Harvested]:
    return [cast(recorded.Harvested, {'class': name, 'address': str(number)}) for number, name in enumerate(classes)]


def sources(disk: list[guibuild.Node], row: list[recorded.Harvested]) -> list[str | None]:
    return [source['type'] if source else None for source, _ in alignment.align_children(disk, row, lambda kind: kind)]


def test_a_window_that_restacked_itself_is_found_behind_its_siblings() -> None:
    disk = [on_disk('window', alignment.RESTACK), on_disk('vbox')]
    assert sources(disk, live('VBoxLayout', 'Window')) == ['vbox', 'window']


def test_file_order_holds_until_the_window_was_shown() -> None:
    disk = [on_disk('window', alignment.RESTACK), on_disk('vbox')]
    assert sources(disk, live('Window', 'VBoxLayout')) == ['window', 'vbox']


def test_a_widget_that_does_not_restack_is_not_looked_for_elsewhere() -> None:
    """Order is what the alignment runs on; only a call that changes it loosens it."""
    disk = [on_disk('window', '[GetVariableSystem.Clear( x )]'), on_disk('vbox')]
    assert None in sources(disk, live('VBoxLayout', 'Window'))


def test_the_row_written_in_an_item_repeats_and_the_header_beside_it_does_not() -> None:
    """In the treasury budget window the row per law group written in `item` repeats, not the header
    row beside it, both an hbox.

    On class and order alone the header repeated and six numbers landed on its keys (11 December
    2026)."""
    header, row = on_disk('hbox'), on_disk('hbox')
    box: guibuild.Node = {'type': 'vbox', 'attrs': [], 'children': [header, {'type': 'item', 'attrs': [], 'children': [row]}]}
    items = frozenset(alignment.item_templates(box, lambda kind: kind))
    assert items == {id(row)}
    built = live('HBoxLayout', 'HBoxLayout', 'HBoxLayout', 'HBoxLayout')
    paired = alignment.align_children(alignment.widget_children(box, lambda kind: kind), built, lambda kind: kind, items)
    assert [source is row for source, _ in paired] == [False, True, True, True]


def test_the_text_a_button_carries_in_button_text_stands_last() -> None:
    """The encyclopedia writes two texts in a vertical tab whose type writes its own text first, and
    the game built the type's text after them: the 0x20 bit of the texts under 153 harvested buttons
    fitted that order on 147 and file order on none (15 December 2026)."""
    caption, low, high = on_disk('textbox'), on_disk('textbox'), on_disk('textbox')
    tab: guibuild.Node = {'type': 'button', 'attrs': [], 'children': [
        {'type': guibuild.BUTTON_TEXT, 'attrs': [], 'children': [caption]}, low, high]}
    assert [child is caption for child in alignment.widget_children(tab, lambda kind: kind)] == [False, False, True]


def test_two_windows_that_were_shown_both_stand_behind() -> None:
    disk = [on_disk('window', alignment.RESTACK), on_disk('window', alignment.RESTACK), on_disk('vbox'), on_disk('hbox')]
    assert sources(disk, live('VBoxLayout', 'HBoxLayout', 'Window', 'Window')) == ['vbox', 'hbox', 'window', 'window']
