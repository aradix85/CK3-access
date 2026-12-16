"""What a screen file adds on top of the reading rule: the lines it puts first, and the lists
that say their end.
"""
import glob
import os
import re

from product.disk import guiparse
from product.reading import units

SCREENS: dict[str, list[str]] | None = None
HOLDING: dict[str, list[str]] = {}
CLOSED: set[str] = set()


def screen_rules() -> dict[str, list[str]]:
    """Per window, the lines a screen file puts first (`order`), collecting on the way the list by
    which it knows any other window of its kind (`holds`, `HOLDING`) and the lists it says the end of
    (`close = after`, `CLOSED`).

    The end of a list is silent but under the options of an event, her decision, which took
    the closing lines over the 271 harvested windows from 148 to 4 (13 December 2026)."""
    global SCREENS
    if SCREENS is None:
        from product.disk import screens
        SCREENS = {}
        for path in glob.glob(os.path.join(screens.SCREENS, '*.screen')):
            nodes = screens.read(path)
            order: list[str] = []
            for entry in guiparse.walk(nodes):
                if entry['key'] == 'order' and entry['body']:
                    order = [_function(line['value']) for line in entry['body']
                             if line['key'] == 'read' and line['value']]
                if entry['key'] == 'holds':
                    HOLDING[_function(entry['value'])] = order
                if entry['key'] == 'list' and entry['body']:
                    said = {line['key']: line['value'] for line in entry['body'] if line['value']}
                    if said.get('close') == 'after':
                        CLOSED.add(_function(said.get('of')))
            for window in screens.references(nodes)[0]:
                SCREENS[window] = order
    return SCREENS


def closes(model: str) -> bool:
    """Does a list filled from this data function say its end: one a screen file closes, or a
    data model built from it, as `DataModelSkipLast(EventWindowData.GetOptions, '(int32)1')` in
    the preparations of a scheme."""
    screen_rules()
    return any(_calls(model, function) for function in CLOSED)


def _calls(value: str | None, function: str) -> bool:
    """Does what the gui file writes call this data function, by itself or inside another?"""
    return value is not None and re.search(rf'\b{re.escape(function)}(?!\w)', value) is not None


def _function(value: str | None) -> str:
    """A data function as a key to compare on: brackets and the format tail taken off."""
    return (value or '').strip().lstrip('[').rstrip(']').split('|')[0].strip()


def in_order(window: str, found: list[units.Unit]) -> list[units.Unit]:
    """The units with what a screen file names first, first: a whole list by its data function, or the
    first text with this function or widget name, all its paragraphs, and the rest in their order.

    A window no file names is read as the kind it holds the list of, so an event in an activity as
    any event."""
    rules = screen_rules()
    wanted = rules.get(window) or next(
        (order for function, order in HOLDING.items() if any(_calls(unit['model'], function) for unit in found)), [])
    places = [len(wanted)] * len(found)
    for rank, name in enumerate(wanted):
        of_list = [at for at, unit in enumerate(found) if _calls(unit['model'], name)]
        first = next((unit['address'] for unit in found if unit['name'] == name or _calls(unit['fills'], name)), None)
        for at in of_list or [at for at, unit in enumerate(found) if unit['address'] == first]:
            places[at] = min(places[at], rank)
    return [unit for _, unit in sorted(zip(places, found, strict=True), key=lambda one: one[0])]
