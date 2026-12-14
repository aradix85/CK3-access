"""The shape of a recorded window: its widgets as the harvest and the live reader write them."""
from typing import NotRequired, TypedDict

# One widget as the harvest writes it (`livewindow.widget_records`): addresses in hex, rectangles as
# x, y, width, height. `state` and `alpha` are None where they could not be read, which counts as
# not drawn (`onscreen.shown_in_record`); all 91457 widgets of the harvest of 21 October 2026 carry
# both. A harvest from before 20 September 2026 has no `state` and is not read. `checked` and
# `frame` are the state of a switch (`onscreen.switches_for`); a record from before 11 December
# 2026 has neither, and then nothing is said about it. `shortcut` is the name of the shortcut a
# button carries (`hotkeys.names_for`); a record from before 12 December 2026 has none.
Harvested = TypedDict('Harvested', {
    'address': str, 'parent': str, 'depth': int, 'index': int, 'class': str | None, 'name': str,
    'text': str | None, 'own_rect': list[float], 'screen_rect': list[float], 'scale': list[float],
    'alpha': float | None, 'state': int | None, 'clipped': bool,
    'checked': NotRequired[int | None], 'frame': NotRequired[int | None],
    'shortcut': NotRequired[str | None]})


class Record(TypedDict):
    """The widgets of a recorded window, which is what the readers take of it."""
    tree: list[Harvested]
