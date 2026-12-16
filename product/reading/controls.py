"""Controls: the slider or dropdown a text is the value of, and the entries of an open dropdown."""
from typing import TypedDict

from product.engine import onscreen, recorded
from product.reading import icons, labels


class Act(TypedDict, total=False):
    """What the controls on a line answer to, as addresses of the record: the widget Enter clicks,
    the two arrow buttons of a slider, and the dropdown whose entries left and right step through with
    the button that opens it."""
    press: str
    lower: str
    higher: str
    dropdown: str
    opens: str
    choice: str         # what the dropdown shows now, to find among its entries


EITHER, LEFT = 'either', 'left'
DROPDOWN_ABOVE = 6      # the choice of a dropdown stands in its button, at most this many widgets below it


def control(node: recorded.Harvested, by_address: dict[str, recorded.Harvested],
            by_parent: dict[str, list[recorded.Harvested]]) -> Act | None:
    """The control a text is the value of: the slider beside it under the same parent, or the
    dropdown it stands in with no scroll area between.

    Of 179 harvested dropdown choices 166 have their label just before them on their line, as
    have all five slider values (11 December 2026)."""
    above = by_address.get(node['parent'])
    if above is not None and above['class'] != 'ScrollArea':
        for bar in by_parent.get(above['address'], []):
            buttons = [one for one in by_parent.get(bar['address'], []) if one['class'] == 'PushButton']
            if bar['class'] == 'ScrollBar' and buttons:
                return {'lower': min(buttons, key=lambda one: one['screen_rect'][0])['address'],
                        'higher': max(buttons, key=lambda one: one['screen_rect'][0] + one['screen_rect'][2])['address']}
    button: str | None = None
    for _ in range(DROPDOWN_ABOVE):
        if above is None or above['class'] == 'ScrollArea':
            return None
        if above['class'] == 'PushButton' and button is None:
            button = above['address']
        if above['class'] == 'Dropdown':
            return {'press': button, 'opens': button, 'dropdown': above['address']} if button else None
        above = by_address.get(above['parent'])
    return None


def both(first: Act | None, second: Act | None) -> Act | None:
    """The controls of two values on one line as one: left and right step the dropdown or slider, and
    Enter clicks the check button where one of them is.

    In the message settings each line has a dropdown and a check button, and only the check button
    could be set (16 December 2026)."""
    if first is None or second is None:
        return first or second
    out: Act = {**first, **second}
    for one in (first, second):
        if 'press' in one and 'dropdown' not in one:
            out['press'] = one['press']
    return out


def entries(record: recorded.Record, dropdown: str) -> list[tuple[str, str]]:
    """(text, the button to click) for every entry an open dropdown draws, top to bottom; a shut
    dropdown builds none."""
    by_address = {node['address']: node for node in record['tree']}
    found: list[tuple[float, str, str]] = []
    words = labels.words_table()
    for node in record['tree']:
        text = icons.spoken(node['text'] or '', words)
        if not text or not onscreen.shown_in_record(node, by_address):
            continue
        button: str | None = None
        scrolls = False
        above = by_address.get(node['parent'])
        while above is not None and above['address'] != dropdown:
            if above['class'] == 'PushButton' and button is None:
                button = above['address']
            scrolls = scrolls or above['class'] == 'ScrollArea'
            above = by_address.get(above['parent'])
        if above is not None and scrolls and button:
            found.append((node['screen_rect'][1], text, button))
    return [(text, button) for _, text, button in sorted(found)]
