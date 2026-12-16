"""Buttons: their shortcuts, whether one is down, and what the game draws over one."""
import re
from typing import TypedDict

from product.disk import guibuild, guimap
from product.engine import hotkeys, onscreen, recorded
from product.reading import filetips, icons, labels, pairing, widgets

MARK_COVERS = 0.9       # a mark lies over at least this share of its button
# The last word of a mark's name when it only says how the mark is drawn.
DRAWN_AS = ('glow', 'highlight', 'icon')


def marks(record: recorded.Record, by_address: dict[str, recorded.Harvested],
          source_of: dict[int, guibuild.Node | None], area: tuple[int, int]) -> dict[str, list[str]]:
    """Button -> what the game draws over the whole of it while a condition holds, in words: a
    named widget without text, with a `visible` condition, covering its button, such as the
    glow of a dangerous option.

    Over the harvest 54 kinds of such widget are drawn 717 times, and only the marks of an
    option, a tenet and the tutorial cover their button (12 December 2026)."""
    holds_text = widgets.holding_text(record, by_address)
    found: dict[str, list[str]] = {}
    for node in record['tree']:
        source = source_of.get(id(node))
        if (source is None or not node['name'] or node['class'] in hotkeys.BUTTONS
                or node['address'] in holds_text or node['state'] is None):
            continue
        shown_while = [' '.join(str(value).split()) for key, value in source['attrs'] if key == 'visible' and value]
        hangs_in = by_address.get(node['parent'])
        button = widgets.button_of(hangs_in, by_address) if hangs_in is not None else None
        if not shown_while or not shown_while[-1].startswith('[') or button is None:
            continue
        x, y, width, height = node['screen_rect']
        left, top, wide, high = button['screen_rect']
        shared = (max(0.0, min(left + wide, x + width) - max(left, x))
                  * max(0.0, min(top + high, y + height) - max(top, y)))
        behind = source_of.get(id(button))
        down = {' '.join(str(value).split()) for key, value in behind['attrs'] if key == 'down'} if behind else set()
        if (wide * high <= 0 or shared < MARK_COVERS * wide * high or shown_while[-1] in down
                or not widgets.on_screen(node, by_address, area)):
            continue
        said = node['name'].replace('_', ' ').split()
        if len(said) > 1 and said[-1] in DRAWN_AS:
            said = said[:-1]
        found.setdefault(button['address'], []).append(' '.join(said))
    return found


CROSS = 'icon_cross.dds'        # the red cross of the game, on a choice that cannot be made


def crossed(record: recorded.Record, by_address: dict[str, recorded.Harvested],
            source_of: dict[int, guibuild.Node | None], area: tuple[int, int]) -> set[str]:
    """The buttons the game draws its red cross on while a condition holds, though they still take a
    click, such as a decision that is not possible, leaving out a cross with a tooltip, a line itself.

    Without the condition every save said unavailable, for the cross in the picture that says its
    achievements are off (16 December 2026)."""
    found: set[str] = set()
    for node in record['tree']:
        source = source_of.get(id(node))
        if (source is None or not (guibuild.attribute(source, 'texture') or '').endswith(CROSS)
                or not (guibuild.attribute(source, 'visible') or '').startswith('[')
                or any(guibuild.attribute(source, key) for key in ('tooltip', 'raw_tooltip'))
                or not widgets.on_screen(node, by_address, area)):
            continue
        hangs_in = by_address.get(node['parent'])
        button = widgets.button_of(hangs_in, by_address) if hangs_in is not None else None
        if button is not None:
            found.add(button['address'])
    return found


def onclicks(source: guibuild.Node | None) -> set[str]:
    """What the gui file has a click on this widget call, each call with its spaces evened out."""
    return {' '.join(str(value).split()) for key, value in source['attrs'] if key == 'onclick' and value} if source else set()


SWITCHES = re.compile(r"\[\s*GetVariableSystem\.(?:Set|Toggle|SetOrToggle|Clear)\(\s*'([^']+)'")
INTERFACE = re.compile(r'\[\s*(?:GetVariableSystem\.|PdxGui)')


def switched(source: guibuild.Node | None) -> str | None:
    """What a click on this widget switches, in the game's own name for it, when every `onclick`
    only sets, toggles or clears a variable of the interface or calls the interface itself."""
    clicks = [str(value) for key, value in source['attrs'] if key == 'onclick' and value] if source else []
    named = [found.group(1) for found in map(SWITCHES.match, clicks) if found]
    return named[0].replace('_', ' ') if named and all(INTERFACE.match(click) for click in clicks) else None


def lender(button: recorded.Harvested, by_address: dict[str, recorded.Harvested],
           by_parent: dict[str, list[recorded.Harvested]],
           source_of: dict[int, guibuild.Node | None]) -> recorded.Harvested | None:
    """The button whose shortcut this one answers to while it holds none itself: a drawn button
    beside it that holds one and that its gui file has call something this one calls too.

    On a feast event three options said Shift+1 to Shift+3, and of five called up through the
    console the dangerous fourth said none (12 December 2026)."""
    clicks = onclicks(source_of.get(id(button)))
    if not clicks:
        return None
    for address in widgets.around(button, by_address):
        for other in by_parent.get(address, []):
            if (other is not button and other.get('shortcut') and onscreen.shown_in_record(other, by_address)
                    and clicks & onclicks(source_of.get(id(other)))):
                return other
    return None


def shortcuts(button: recorded.Harvested, by_address: dict[str, recorded.Harvested],
              by_parent: dict[str, list[recorded.Harvested]],
              source_of: dict[int, guibuild.Node | None]) -> list[str]:
    """The shortcuts of a button by name: the one the game holds in it or in a button beside it
    that does the same (`lender`), then those its gui file declares there, which count only
    where the file names what the game holds."""
    holder = button if button.get('shortcut') else lender(button, by_address, by_parent, source_of)
    if holder is None:
        return []
    held = holder['shortcut'] or ''
    source = source_of.get(id(holder))
    declared = [value for key, value in source['attrs'] if key == 'shortcut' and value] if source else []
    # The file counts only where it names what the game holds, or computes a name: laid beside
    # the wrong widget it would lend this button another's keys.
    if held not in declared and not any(name.startswith('[') for name in declared):
        declared = []
    return list(dict.fromkeys([held, *declared]))


def own_keys(record: recorded.Record, area: tuple[int, int]) -> dict[str, str]:
    """Shortcut -> the first button that holds it, for the drawn buttons of this window that the
    game has not switched off."""
    by_address = {node['address']: node for node in record['tree']}
    found: dict[str, str] = {}
    for node in record['tree']:
        name, state = node.get('shortcut'), node['state']
        if name and state is not None and not state & onscreen.SWITCHED_OFF and widgets.on_screen(node, by_address, area):
            found.setdefault(name, node['address'])
    return found


class Keyed(TypedDict):
    """One shortcut of the game on a drawn button: its keys as they are said and their count, what
    the button is, the button, and whether the game named it by its text or tooltip."""
    keys: str
    count: int
    what: str
    address: str
    named: bool


def keyed_buttons(window: str, tables: guimap.Tables, record: recorded.Record, area: tuple[int, int]) -> list[Keyed]:
    """Every shortcut a drawn button of this window answers to, in the order of the window,
    with what it is, its text, tooltip, what it switches or the words for its shortcut, and
    of two buttons with the same one the one with the most keys."""
    _, source_of = widgets.sources(window, tables, record)
    words = labels.words_table()
    by_address = {node['address']: node for node in record['tree']}
    by_parent, top = pairing.live_tree(record)
    order = widgets.live_order(by_parent, top, source_of)
    barred = crossed(record, by_address, source_of, area)
    text_on: dict[str, str] = {}
    for node in order:
        text = icons.spoken(node['text'] or '', words)
        if text and node['state'] is not None and widgets.on_screen(node, by_address, area):
            button = widgets.button_of(node, by_address)
            if button is not None and button['address'] not in text_on:
                text_on[button['address']] = text
                lends = None if button.get('shortcut') else lender(button, by_address, by_parent, source_of)
                if lends is not None:
                    text_on.setdefault(lends['address'], text)
    out: dict[str, Keyed] = {}
    for node in order:
        state, held = node['state'], node.get('shortcut')
        if not held or state is None or not widgets.on_screen(node, by_address, area):
            continue
        found = hotkeys.keys(shortcuts(node, by_address, by_parent, source_of))
        text = text_on.get(node['address'], '')
        tip = re.split(r'\\n|\n', filetips.tooltip_of(node, source_of, words)[1] or '')[0].strip()
        name = ('' if labels.NUMBER.match(text) else text) or tip
        what = name or switched(source_of.get(id(node))) or hotkeys.words(held)
        entry: Keyed = {'keys': hotkeys.either(found), 'count': len(found),
                        'what': ', '.join(part for part in (widgets.state_word(state, node['address'] in barred), what) if part),
                        'address': node['address'], 'named': bool(name)}
        before = out.get(held)
        if found and (before is None or (entry['count'], entry['named']) > (before['count'], before['named'])):
            out[held] = entry
    return list(out.values())


# A check button says checked or not checked (`line_checked`, `line_not_checked`); a text on a
# button that is down says selected after itself (`line_selected`), and one on a button that is up
# says nothing.
DOWN_FRAMES = ('downframe', 'downhoverframe', 'downpressedframe')


def is_down(node: recorded.Harvested, by_address: dict[str, recorded.Harvested],
            by_parent: dict[str, list[recorded.Harvested]],
            source_of: dict[int, guibuild.Node | None]) -> bool:
    """Does this text stand on a button that is down: the tab that is open, a part that is unfolded?"""
    button = widgets.button_of(node, by_address)
    return (button is not None and button['class'] == 'PushButton'
            and button_down(button, by_address, by_parent, source_of))


def button_down(button: recorded.Harvested, by_address: dict[str, recorded.Harvested],
                by_parent: dict[str, list[recorded.Harvested]],
                source_of: dict[int, guibuild.Node | None]) -> bool:
    """Is this button down as its gui file means it with `down`: where the file names a down frame
    apart from its up frame, the frame it draws says so, and else a widget beside it that shows
    under the same condition.

    A neighbour heard over such a frame made 28 drawn buttons in 6 harvested windows selected,
    every page of the encyclopedia among them (15 December 2026)."""
    source = source_of.get(id(button))
    if source is None:
        return False
    attrs = {key: ' '.join(str(value).split()) for key, value in source['attrs']}
    if 'down' not in attrs:
        return False
    down = {attrs[key] for key in DOWN_FRAMES if key in attrs}
    if button.get('frame') is not None and down and attrs.get('upframe') not in down:
        return str(button['frame']) in down
    for address in widgets.around(button, by_address):
        for other in by_parent.get(address, []):
            beside = source_of.get(id(other))
            if (other is not button and beside is not None and onscreen.shown_in_record(other, by_address)
                    and any(key == 'visible' and ' '.join(str(value).split()) == attrs['down']
                            for key, value in beside['attrs'])):
                return True
    return False
