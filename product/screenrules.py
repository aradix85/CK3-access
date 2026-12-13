"""What a screen file adds on top of the reading rule: the lines it puts first, and the lists
that say their end.
"""
import glob
import os
import re

from product import guimap, units

SCREENS: dict[str, list[str]] | None = None
CLOSED: set[str] = set()


def screen_rules() -> dict[str, list[str]]:
    """Per window, the lines a screen file puts first (`order`), collecting on the way the lists
    it says the end of (`close = after`, `CLOSED`).

    The end of a list is silent but under the options of an event, her decision, which took
    the closing lines over the 271 harvested windows from 148 to 4 (13 December 2026)."""
    global SCREENS
    if SCREENS is None:
        from product import screens
        SCREENS = {}
        for path in glob.glob(os.path.join(screens.SCREENS, '*.screen')):
            nodes = screens.read(path)
            order: list[str] = []
            for entry in guimap.walk(nodes):
                if entry['key'] == 'order' and entry['body']:
                    order = [_function(line['value']) for line in entry['body']
                             if line['key'] == 'read' and line['value']]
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
    return any(re.search(rf'\b{re.escape(function)}\b', _function(model)) for function in CLOSED)


def _function(value: str | None) -> str:
    """A data function as a key to compare on: brackets and the format tail taken off."""
    return (value or '').strip().lstrip('[').rstrip(']').split('|')[0].strip()


def in_order(window: str, found: list[units.Unit]) -> list[units.Unit]:
    """The units with what a screen file names first, first, by the data function of their list
    or text or by their widget name, and the rest in their order."""
    wanted = screen_rules().get(window, [])
    if not wanted:
        return found
    rank = {name: place for place, name in enumerate(wanted)}

    def place_of(unit: units.Unit) -> int:
        for key in (_function(unit['model']) if unit['model'] else None,
                    _function(unit['fills']) if unit['fills'] else None,
                    unit['name']):
            if key and key in rank:
                return rank[key]
        return len(wanted)

    return sorted(found, key=place_of)
