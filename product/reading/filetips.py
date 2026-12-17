"""Tooltips as the gui files write them: the explanation of a line, and the words for a picture
only its tooltip names.
"""
import re

from product.disk import gamewords, guibuild
from product.engine import recorded, widgettree
from product.reading import conditions, icons, widgets
from product.voice import wording

GAP = re.compile(r'\[[^\]]*\]|\$[^$]*\$')


def explanation(address: str, by_address: dict[str, recorded.Harvested],
                source_of: dict[int, guibuild.Node | None], localization: dict[str, str]) -> str | None:
    """The tooltip the gui files predict for a line: the nearest one up the chain, when its
    sentence is whole.

    Of 1581 harvested units 49 carry a tooltip themselves and 301 more on an ancestor
    (20 September 2026)."""
    while address in by_address:
        hangs, sentence = tooltip_of(by_address[address], source_of, localization)
        if hangs:
            return sentence
        address = by_address[address]['parent']
    return None


def tooltip_of(node: recorded.Harvested, source_of: dict[int, guibuild.Node | None],
               localization: dict[str, str]) -> tuple[bool, str | None]:
    """(does the gui file hang a tooltip on this very widget, its sentence when that is whole)."""
    source = source_of.get(id(node))
    attrs: dict[str | None, str | None] = dict(source['attrs']) if source else {}
    key = attrs.get('tooltip') or attrs.get('tooltip_text')
    if not key:
        return False, None
    sentence = localization.get(key)
    return True, icons.written(gamewords.strip_style(sentence), localization).strip() if sentence and not GAP.search(sentence) else None


TIP_KEYS = ('tooltip', 'tooltip_text')
# A widget the game draws because what it would show is not there: the portrait of an empty post.
ABSENT = re.compile(r'\[\s*Not\(\s*[\w.]+\.IsValid\s*\)\s*\]')


def shows_tip(source: guibuild.Node, witnessed: dict[str, bool | None]) -> bool:
    """Does the gui file hang a tooltip on this widget that the window does not show to be off
    (`conditions.holds`, `witnessed`)?"""
    if not (any(key in TIP_KEYS and value for key, value in source['attrs'])
            or any(child['type'] == 'tooltipwidget' for child in source['children'])):
        return False
    # The last one counts, as with any attribute: a use writes over its type, `no` over a portrait's
    # own condition and a condition over `no` in the ledger.
    shows = dict(source['attrs']).get('tooltip_visible')
    return shows is None or conditions.holds(str(shows), witnessed) is not False


def names_number(node: recorded.Harvested, by_address: dict[str, recorded.Harvested],
                 source_of: dict[int, guibuild.Node | None], witnessed: dict[str, bool | None]) -> bool:
    """Is this bare number one the game's tooltip may name: does a tooltip hang on it or on a holder
    at most `widgets.BUTTON_ABOVE` layouts up?

    Of the 1866 bare numbers in the 271 harvested windows 1056 not named by a concept have such a
    tooltip, 976 of them on a line of their own, as a skill of the character window under "Diplomacy:
    9 (Average)" (14 December 2026)."""
    walk: recorded.Harvested | None = node
    for _ in range(widgets.BUTTON_ABOVE + 1):
        if walk is None:
            return False
        source = source_of.get(id(walk))
        if source is not None and shows_tip(source, witnessed):
            return True
        walk = by_address.get(walk['parent'])
    return False


def at_times(node: recorded.Harvested, button: recorded.Harvested, by_address: dict[str, recorded.Harvested],
             source_of: dict[int, guibuild.Node | None]) -> bool:
    """Does a `visible` condition hang on this widget or on one between it and its button: is it a
    state the game puts on the button only at times?"""
    walk: recorded.Harvested | None = node
    while walk is not None and walk is not button:
        source = source_of.get(id(walk))
        if source is not None and any(key == 'visible' for key, _ in source['attrs']):
            return True
        walk = by_address.get(walk['parent'])
    return False


def stands_for_nobody(source: guibuild.Node | None) -> bool:
    """Does the game draw this widget only where what it would show is not there?

    Of 170 pictures in eight windows 24 had an empty tooltip, the portrait and the plus on each of twelve
    vacant posts of the court, all with this condition and with the name of the post on them
    (17 December 2026, Ghur)."""
    return source is not None and any(key == 'visible' and value and ABSENT.fullmatch(value) for key, value in source['attrs'])


def _draws_nothing(node: recorded.Harvested) -> bool:
    """Is this a text box with no letter and no icon in it, be it a name in colour codes that is empty?"""
    text = node['text'] or ''
    return node['class'] == 'Textbox' and '\x16' not in text and not widgettree.strip_markup(text)


def tip_words(node: recorded.Harvested, by_address: dict[str, recorded.Harvested],
              source_of: dict[int, guibuild.Node | None], texted: set[str], tipped: set[str],
              words: dict[str, str], witnessed: dict[str, bool | None]) -> tuple[str, str | None] | None:
    """(the words for a drawn widget that shows no text but carries a tooltip of its own, the
    whole sentence of that tooltip where its gui file gives one), or None for any other, a text box
    that draws nothing, one with a shortcut, one inside another such, one the game puts
    on a button with words always and one whose tooltip the window shows to be off (`conditions.holds`,
    `witnessed`) among them.

    Of the 87 such pictures on a button with words in the 271 harvested windows, 61 stand there only
    at times, as the mark of a save of another version, and the 26 others say the button again, as
    the key of an event option (14 December 2026)."""
    source = source_of.get(id(node))
    if source is None or node['address'] in texted or node.get('shortcut') or _draws_nothing(node):
        return None
    if any(key == 'shortcut' and value for key, value in source['attrs']):
        return None
    if not shows_tip(source, witnessed):
        return None
    button = widgets.button_of(node, by_address)
    if button is not None and button['address'] in texted and not at_times(node, button, by_address, source_of):
        return None
    above = node['parent']
    while above in by_address:
        if above in tipped:
            return None
        above = by_address[above]['parent']
    _, sentence = tooltip_of(node, source_of, words)
    if sentence:
        return sentence.split('\n')[0].strip(), sentence
    return node['name'].replace('_', ' ') if node['name'] else wording.say('tip_unnamed'), None
