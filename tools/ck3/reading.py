r"""The generic reading rule: a window as the sentences that come out of it.

This is the floor under the whole presentation layer. Given a window, it says which units come out
and in which order, from the shape of the window plus the meaning the gui files carry - so a window
nobody ever tuned still speaks, and a screen file only ever adds exceptions on top.

The rules it applies, and every one of them is generic:
  - a widget without text says nothing, so empty containers disappear on their own, and neither
    does one the game hides or one that is not on screen (`on_screen`);
  - the order is the child order of the tree, which is the order the designer wrote and the order
    the game draws in;
  - a repeated container is a list: it says once how many rows it has, then the rows, then that it
    ended; a list inside a row is folded into that row, and a list of one row is just the row
    (`sentences`);
  - the game's markup codes come off, because they are bytes and not words;
  - a button says its own key after its text, the key the game itself holds for it (`shortcuts`).

It runs on a harvested window, so it needs no running game: that is the point of doing this half
first. `live` is the other half, on the tree of this moment, and `reader.py` is what turns either
into one line per keystroke.

Usage:  python -m tools.ck3.reading [<window> ...]
        python -m tools.ck3.reading <pid> [<window>] --live [--speak]

Without `--live` it reads harvested windows, `ingame_resign_confirmation` when none is named. With
`--live` it reads the tree of the running game, the window on top unless one is named, and
`--speak` also says the lines through NVDA.
"""
import collections
import glob
import json
import os
import re
import sys
import time
from typing import NotRequired, TypedDict

from tools import paths
from tools.ck3 import (
    concepts,
    datatypes,
    guimap,
    hotkeys,
    icons,
    livewindow,
    onscreen,
    pairing,
    widgettree,
    wording,
)
from tools.nvda import speech


class Act(TypedDict, total=False):
    """What the control on a line answers to, as addresses of the record: the widget Enter clicks,
    the two arrow buttons of a slider, and the dropdown whose entries left and right step through."""
    press: str
    lower: str
    higher: str
    dropdown: str
    choice: str         # what the dropdown shows now, to find among its entries


# The tree a live window was read from, with what a click asks of it (`click.press`).
Ground = tuple[widgettree.Nodes, onscreen.Scales, dict[int, str | None]]


class Unit(TypedDict):
    """One text on screen, with what the gui files say about it and where it stands."""
    text: str                   # what it says, the markup taken off
    model: str | None           # the innermost list it belongs to, or None
    models: tuple[str, ...]     # every list around it, outermost first
    rows: tuple[str, ...]       # per list around it, the row it stands in, as a live address
    fills: str | None           # the data function its gui file puts in it
    source: NotRequired[str | None]     # what its gui file writes into it: data functions or a key
    name: str
    state: str | None           # `unavailable`, or nothing
    explain: str | None         # the tooltip up the chain, when it is a whole sentence
    address: str
    parent: str
    rect: NotRequired[list[float]]      # where it stands on screen: x, y, width, height
    label_side: NotRequired[str | None]     # the value of a control: where its label may stand (`labelled`)
    chosen: NotRequired[bool]           # a text on a button that is down: the tab that is open
    act: NotRequired[Act | None]        # the control this unit is the value of
    keys: NotRequired[str]              # the keys of the button it stands on, as they are said
    right: NotRequired[str]             # the widget a right click on it goes to (`right_targets`)
    marks: NotRequired[list[str]]       # what the game draws over the whole button, in words (`marks`)
    tip: NotRequired[bool]              # its widget shows no text, and the game's tooltip names it (`tip_words`)
    shown: NotRequired[str]             # for `tip`: the words that stand in its text until that tooltip is read
    hover: NotRequired[bool]            # its widget appears when the mouse enters it (`appears`)


class Line(TypedDict):
    """One line a player hears, the tooltip that explains it, the widget a click on it goes to
    and the control it carries. The lines a list adds around its rows have neither of the last."""
    say: str
    explain: str | None
    address: NotRequired[str]
    act: NotRequired[Act | None]
    opens: NotRequired[bool]            # the line that counts a list, before its rows
    tip: NotRequired[bool]              # its widget shows no text: the title of its tooltip says it
    shown: NotRequired[str]             # for `tip`: the words of `say` that title takes the place of, else all of it
    hover: NotRequired[bool]            # its widget appears when the mouse enters it (`appears`)
    source: NotRequired[str | None]     # what the gui file writes into its text: where a place comes from
    right: NotRequired[str]             # the widget a right click on this line goes to (`right_targets`)
    inner: NotRequired[list['Line']]    # the items of the list folded into this row, one line each
    within: NotRequired[int]            # an item the reader opened: the line of its row


class Harvest(pairing.Record):
    """A harvested window as this module reads it: its widgets and the drawing area it was taken on."""
    size: list[int]


def models(node: guimap.Node, chain: tuple[str, ...] = (),
           out: dict[int, tuple[str, ...]] | None = None) -> dict[int, tuple[str, ...]]:
    """Per widget on disk, the data models of the repeated containers above it, outermost first.

    That is what makes a row of a list one unit instead of as many units as there are rows, and the
    whole chain rather than the nearest one is what shows that a list sits inside a row of another.

    Everything under a `tooltipwidget` is left out, exactly as the alignment leaves it out: the
    game builds a tooltip only when the pointer arrives, so on disk it is a subtree nobody is
    reading here. It is not a detail - with tooltips `council_window` expands to 120,109 nodes
    against 23,699 without.

    A `datamodel` is a value; one without is a file this reader cannot read, and it says so.
    """
    if node['type'] == 'tooltipwidget':
        return out if out is not None else {}
    if out is None:
        out = {}
    for key, value in node['attrs']:
        if key == 'datamodel':
            if value is None:
                raise guimap.GuiError(f"a datamodel without a value, in a {node['type']}")
            chain = chain + (value,)
    out[id(node)] = chain
    for child in node['children']:
        models(child, chain, out)
    return out


def live_order(by_parent: dict[str, list[pairing.Harvested]],
               top: pairing.Harvested) -> list[pairing.Harvested]:
    """The live widgets depth first in child order - the order the game draws them in."""
    out: list[pairing.Harvested] = []
    work = [top]
    while work:
        node = work.pop()
        out.append(node)
        work += reversed(by_parent.get(node['address'], []))
    return out


CHAIN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
# A quoted argument is the game's own key for something, unless it starts with a type in brackets:
# then it is a number written with its type, '(int32)0', and names nothing.
QUOTED = re.compile(r"'([^'(][^']*)'")
ANY_QUOTED = re.compile(r"'[^']*'")
# The words of a call that counts: `GetNumberOfValidInteractionsWithFilter`, `GetTabItemsCount`.
COUNTS = re.compile(r'^(number|num)\b|\bcount\b')
# A call on an object that hands something to another call rather than giving the value: the
# object itself, `Character.Self`, or a name that builds a key, `PdxGuiWidget.AccessParent.GetName`.
ARGUMENT = re.compile(r'^(Self|GetName\w*)$')
# Engine helpers that wrap a value without saying anything about it. Skipping them is what turns
# `GetDataModelSize(LedgerWindow.GetWars)` into wars instead of into data model size.
PLUMBING = ('GetDataModelSize', 'Add_int32', 'Subtract_int32', 'Multiply_int32', 'Divide_int32',
            'Select_int32', 'Select_CString', 'Select_float', 'Select_CFixedPoint',
            'FixedPointToInt', 'Concatenate', 'AddTextIf', 'Localize',
            'NotZero', 'IsZero', 'Not', 'And', 'Or')
# A condition says whether and not what: the first argument of a `Select_`, which picks a colour
# or one of two values. The war overview read its losses as "not zero 0" and the men-at-arms view
# a cost as "is valid" (10 December 2026). The capital after it keeps `Issue` and `Canal` out.
CONDITION = re.compile(r'(?:Is|Has|Can|Should|GreaterThan|LessThan|EqualTo|NotEqualTo|ObjectsEqual)(?![a-z])')
# Words in front of a name that say how the game got or shaped the value; the game's own
# spelling, `GetFormatedValue`, included.
VERBS = ('Get', 'Access', 'Calculate', 'Calc', 'Formated', 'Formatted')
GENERIC = ('value', 'text', 'name', 'size', 'count', 'string', 'int')


def words_of(word: str) -> str:
    """A name in the game's spelling as words: GetSoldierCount -> soldier count, MAACap -> MAA cap.

    A run of capitals stays a run: the military view says MAA, and m a a is not a word.
    """
    out: list[str] = []
    piece = ''
    for at, letter in enumerate(word):
        following = word[at + 1] if at + 1 < len(word) else ''
        starts = letter.isupper() and piece and (not piece[-1].isupper() or following.islower())
        if starts:
            out.append(piece)
            piece = ''
        piece += letter
    out.append(piece)
    return ' '.join(part if part.isupper() and len(part) > 1 else part.lower()
                    for part in out if part).strip()


def keys_taken(call: str, head: str) -> list[str]:
    """The keys a call takes itself: the quoted arguments right inside its own brackets, not those
    of a call nested in them, and not a number written with its type."""
    at = call.find(head + '(')
    if at < 0:
        return []
    inside = re.sub(r"'\([^']*'", '', call[at + len(head) + 1:])
    depth, kept = 0, []
    for letter in inside:
        if letter == '(':
            depth += 1
        elif letter == ')':
            if depth == 0:
                break
            depth -= 1
        elif depth == 0:
            kept.append(letter)
    found: list[str] = QUOTED.findall(''.join(kept))
    return found


def name_of(model: str) -> str:
    """A data function as a word for the player: GetOptions -> options, GetGold|0 -> gold.

    Three things have to come off, and each of them was a label that read as machinery. The tail
    after `|` is a formatting code. The arguments are not the subject - `GetOpinionOf( GetLiege )`
    is an opinion and not a liege - so the first call in the line wins over what sits inside it.
    And a wrapper that only counts or adds says nothing, so it is stepped over.

    Where the name that remains is generic, something else says it: a quoted argument is the
    game's own key for the thing - `GetTabItemsCount('family')` is the family - and failing that
    the type takes over, so `SkillItem.GetValue` reads as skill.

    **A call on an object goes before a bare call around it**: the value is what an object gives,
    and a call with no object in front of it that holds one in its arguments formats or counts
    it. `GetColoredValueString( Multiply_CFixedPoint( TradeMarketRealmNeed.GetTotalUnmet, ... ),
    'trade', '(int32)0' )` is the total unmet need; it said "(int32)0", its last quoted argument
    (measured 12 December 2026 on Harold, in the holding view). An object handed in, `Character.Self`,
    is no value, and neither is a name that builds a key (`ARGUMENT`). **And a key the call takes itself says which**: `Character.GetSkill( 'prowess' )`
    is the prowess, `MenAtArmsType.GetStat( ..., 'damage' )` the damage - but a count keeps the
    name of what it counts, and its key only filters it: the number of valid interactions with the
    filter 'accolade' is no accolade.
    """
    call = model.strip('[]').split('|')[0].strip()
    found: list[str] = CHAIN.findall(ANY_QUOTED.sub('', call))      # no groups, so whole matches
    chains = [one for one in found
              if one.split('.')[-1] not in PLUMBING and not CONDITION.match(one.split('.')[-1])]
    on_object = [one for one in chains if '.' in one and not ARGUMENT.match(one.split('.')[-1])]
    head = (on_object or chains or [call])[0]
    kind = head.split('.')[0]
    word = head.split('.')[-1]
    for prefix in VERBS:
        word = word.removeprefix(prefix)
    for suffix in ('String', 'Text'):
        if word.endswith(suffix) and len(word) > len(suffix):
            word = word[:-len(suffix)]

    spelled = words_of(word)
    taken = keys_taken(call, head)
    if taken and not COUNTS.search(spelled):
        return taken[0].replace('_', ' ').strip()
    parts = spelled.lower().split()
    if any(part in GENERIC for part in parts):
        quoted: list[str] = QUOTED.findall(call)    # one group, so its text per match
        if quoted:
            return quoted[-1].replace('_', ' ').strip()
    if spelled.lower() in GENERIC:
        word = kind
        for suffix in ('Item', 'Window', 'View', 'Data'):
            if word.endswith(suffix) and len(word) > len(suffix):
                word = word[:-len(suffix)]
        spelled = words_of(word)
    return spelled.strip()


def label_of(model: str) -> str:
    """What names a value or a list as the player hears it: the concept of the game that the words
    of its data function name, in the language of the game - `GetGold` is Gold, Oro in Spanish,
    `GetWarScore` War Score - and where the game has no such concept those words themselves
    (`name_of`). Counted 13 December 2026 over the 271 harvested windows: 25 of the 135 names of a
    number have a concept, said 59 of 936 times, and 20 of the 128 names of a list; the rest are
    the English words of the game's own data functions, in every language. A mark has none: 0 of
    the 5, and `core_tenet` is only an alias of the concept tenet, whose name would drop "core"."""
    said = name_of(model)
    found = concepts.explained(said.replace(' ', '_').lower(), words_table()) if said else None
    return found[0] if found else said


NUMBER = re.compile(r'^[\d+\-.,%/ ]+$')


def fills(source: guimap.Node | None) -> str | None:
    """The data function the gui file puts in this widget, if it puts one there."""
    if source is None:
        return None
    value = guimap.written(source)
    return value if value and '[' in value else None


def appears(source: guimap.Node | None) -> bool:
    """Does the gui file raise this widget's alpha when the mouse enters it? Then it is there for
    the mouse at an alpha of zero: the months of the income chart of a trade route, each a button
    with a tooltip of the month, and the speed buttons of the bottom bar.

    Counted 13 December 2026 over the gui files of 1.21.1.1: of 45 states `_mouse_enter`, 10 raise
    alpha, in the HUD, the outliner, the lifestyle window and the trade window; over the 271
    harvested windows six widgets at zero, unlabelled buttons of the lifestyle window, none with a
    tooltip or a text, since the harvest has no trade route with two months of history."""
    return source is not None and any(
        child['type'] == 'state' and ('name', '_mouse_enter') in child['attrs']
        and any(key == 'alpha' and float(value or 0) > 0 for key, value in child['attrs'])
        for child in source['children'])


def on_screen(node: pairing.Harvested, by_address: dict[str, pairing.Harvested],
              area: tuple[int, int], hover: bool = False) -> bool:
    """Is this widget there for a player, or only present in the tree? `hover`: its gui file
    shows it when the mouse enters (`appears`).

    **Everything a player would want to know is read** (her decision, 27 October 2026), so a widget
    inside a scroll area counts by that scroll area and not by where it lies in it: a row scrolled
    out of view, or a text taller than its box, is something a seeing player scrolls to. Until that
    day the reader skipped what was not wholly inside its box, and every long event description was
    silent: on Ghur played, `debug.1000` gave a text box of 2805 characters and 1153 points high in
    a box that shows a third of it, and the reader said the title and the options and nothing else.
    The record's `clipped` keeps the old meaning, for the recogniser, which needs the whole widget
    in view; a click asks about the point it lands on (`onscreen.middle_clipped`).

    What still hides a widget is measured, not guessed. Alpha belongs to the whole parent chain and
    not to the widget: one ancestor at zero and nothing below it is visible. A widget, or the scroll
    area it sits in, can be laid outside the drawing area entirely, which is where this game parks
    what it is not showing. And 0x08 in the state byte of the widget or an ancestor is the game
    hiding it with alpha left up, since 21 September 2026. In the ledger of 21 September 2026, 4087
    of the 4088 widgets below the drawing area carried that bit; 40 of 260 texts in seven windows sat
    under it, all in the character finder, such as "No matching Characters for current filter"
    while it listed characters. Alpha and the state byte along the chain are
    `onscreen.shown_in_record`.
    """
    width, height = area
    x, y, w, h = onscreen.scroll_box(node, by_address) or node['screen_rect']
    if x + w <= 0 or y + h <= 0 or x >= width or y >= height:
        return False
    return onscreen.shown_in_record(node, by_address, hover)


EXPANDED: dict[str, guimap.Node] = {}


def expansion(window: str, table: guimap.Table, local: guimap.LocalTable,
              known: guimap.Known) -> guimap.Node:
    """The window as the gui files describe it, expanded once and then kept.

    **What this holds does not change while the game runs**: it comes from the gui files on disk,
    and those are read at startup and never written by this project. What does change is the live
    tree beside it, and that is read again every time.

    Measured 20 September 2026 on the character window: expanding it costs 1,9 of the 2,8 seconds
    a read takes, so a reader that opens the same window twice paid it twice.
    """
    if window not in EXPANDED:
        EXPANDED[window] = guimap.window(window, table, local, known)
    return EXPANDED[window]


def words_table() -> dict[str, str]:
    """The localisation, which `guimap.localization` reads once a run."""
    return guimap.localization()


GAP = re.compile(r'\[[^\]]*\]|\$[^$]*\$')


def explanation(address: str, by_address: dict[str, pairing.Harvested],
                source_of: dict[int, guimap.Node | None], localization: dict[str, str]) -> str | None:
    """The tooltip the gui files predict here: the nearest one up the chain.

    The game's own tooltip can be read while the game is in front, where its hover point follows the
    pointer; until the reader does that, this prediction is what the explain key says.

    **A tooltip hangs on the button, not on the text inside it.** Counted over the harvest on
    20 September 2026: of 1581 units 49 carry a tooltip themselves and 301 more have one on an
    ancestor, two hundred of those one single level up. Asking only the unit's own widget reaches
    three per cent of the screen; walking up reaches twenty-two.

    Returns the sentence when it is whole, and None when it has gaps or no widget up the chain has
    a tooltip - because a tooltip with gaps in it is the game's own sum, and reading a skeleton
    full of holes is worse than saying that the build-up is missing. Of the 350 that have one, 190 resolve to a sentence and 32 of
    those have no gap at all; the rest is what taak 10 subtaak f has to rebuild.

    **These are harvest numbers and so a floor**: most of that round was opened through the
    console, and those windows carry captions without values. A round along the routes a player
    uses would raise them, tooltips least of all - they hang on buttons and icons, which are there
    either way.
    """
    while address in by_address:
        hangs, sentence = tooltip_of(by_address[address], source_of, localization)
        if hangs:
            return sentence
        address = by_address[address]['parent']
    return None


def tooltip_of(node: pairing.Harvested, source_of: dict[int, guimap.Node | None],
               localization: dict[str, str]) -> tuple[bool, str | None]:
    """(does the gui file hang a tooltip on this very widget, its sentence when that is whole)."""
    source = source_of.get(id(node))
    attrs: dict[str | None, str | None] = dict(source['attrs']) if source else {}
    key = attrs.get('tooltip') or attrs.get('tooltip_text')
    if not key:
        return False, None
    sentence = localization.get(key)
    return True, guimap.strip_style(sentence).strip() if sentence and not GAP.search(sentence) else None


def rows_of(node: pairing.Harvested, by_address: dict[str, pairing.Harvested],
            source_of: dict[int, guimap.Node | None]) -> tuple[str, ...]:
    """The row this unit stands in, per list around it, outermost first, as live addresses.

    A list is the live widget whose source on disk carries a `datamodel`; its row is the child of it
    on the way down to the unit. Counting these instead of units is what makes "7 counties" into the
    one county the realm window shows, whose name, development, control and holding are seven units.
    A list whose widget the alignment did not pair is missing here, so the tuple can be shorter than
    the chain of models; the caller then treats the unit as a row of its own, as before.
    """
    rows: list[str] = []
    below, walk = node, by_address.get(node['parent'])
    while walk is not None:
        source = source_of.get(id(walk))
        if source is not None and any(key == 'datamodel' for key, _ in source['attrs']):
            rows.append(below['address'])
        below, walk = walk, by_address.get(walk['parent'])
    return tuple(reversed(rows))


def units(window: str, tables: guimap.Tables, record: pairing.Record,
          area: tuple[int, int]) -> list[Unit]:
    """Every unit this window says, in order, each with the list it belongs to.

    `area` is the drawing area the record was taken on: stored with a harvested window, asked of
    Windows for a live one.

    **A button says its key once**, on the first text that stands on it: a row that is one button
    holds several texts, and the key is the button's.
    """
    model_of, source_of = sources(window, tables, record)
    words = words_table()
    by_address = {node['address']: node for node in record['tree']}
    by_parent, top = pairing.live_tree(record)
    out: list[Unit] = []
    keyed: set[str] = set()
    marked = marks(record, by_address, source_of, area)
    texted = holding_text(record, by_address)
    tipped: set[str] = set()
    for node in live_order(by_parent, top):
        text = icons.spoken(node['text'] or '', words)
        checked = node.get('checked')
        if checked is not None:
            text = wording.say('line_checked' if checked else 'line_not_checked')
        state = node['state']
        source = source_of.get(id(node))
        hover = appears(source)
        if state is None or not on_screen(node, by_address, area, hover):
            continue
        tip: tuple[str, str | None] | None = None
        if not text:
            tip = tip_words(node, by_address, source_of, texted, tipped, words)
            if tip is None:
                continue
            tipped.add(node['address'])
            text = tip[0]
        chain = model_of.get(id(source), ()) if source else ()
        act: Act | None = {'press': node['address']} if checked is not None else control(node, by_address, by_parent)
        if act and 'dropdown' in act:
            act['choice'] = text
        button = button_of(node, by_address)
        said = ''
        drawn_over: list[str] = []
        if button is not None and button['address'] not in keyed:
            keyed.add(button['address'])
            said = hotkeys.said(shortcuts(button, by_address, by_parent, source_of))
            drawn_over = marked.get(button['address'], [])
        unit: Unit = {'text': text, 'model': chain[-1] if chain else None, 'models': chain,
                      'rows': rows_of(node, by_address, source_of),
                      'fills': None if tip else fills(source),
                      'source': None if tip else guimap.written(source) if source else None,
                      'name': node['name'],
                      'state': state_word(state),
                      'explain': (tip[1] if tip else None) or explanation(node['address'], by_address, source_of, words),
                      'address': node['address'], 'parent': node['parent'],
                      'rect': node['screen_rect'],
                      'label_side': EITHER if checked is not None else LEFT if act and not tip else None,
                      'chosen': checked is None and is_down(node, by_address, by_parent, source_of),
                      'act': None if tip else act, 'keys': said, 'marks': drawn_over}
        if tip and tip[1] is None:
            unit['tip'], unit['shown'] = True, text
        if hover:
            unit['hover'] = True
        out.append(unit)
    # A window starts with its first text, which names it in the help and on Ctrl+Tab: a picture
    # before it, a coat of arms before the title of a vassal, comes right after it - unless it is
    # a row of the same list, which moving would cut in two.
    first = next((index for index, unit in enumerate(out) if unit['address'] not in tipped), 0)
    if not out[first:] or not any(unit['models'][:1] == out[first]['models'][:1] != () for unit in out[:first]):
        out = out[first:first + 1] + out[:first] + out[first + 1:]
    targets = right_targets(record, by_address, source_of, area, [unit['address'] for unit in out], words)
    for unit in out:
        if unit['address'] in targets:
            unit['right'] = targets[unit['address']]
    return out


def holding_text(record: pairing.Record, by_address: dict[str, pairing.Harvested]) -> set[str]:
    """Every widget that holds text, itself or below it."""
    out: set[str] = set()
    for node in record['tree']:
        if widgettree.strip_markup(node['text'] or '').strip():
            above = node['address']
            while above in by_address and above not in out:
                out.add(above)
                above = by_address[above]['parent']
    return out


TIP_KEYS = ('tooltip', 'tooltip_text')


def tip_words(node: pairing.Harvested, by_address: dict[str, pairing.Harvested],
              source_of: dict[int, guimap.Node | None], texted: set[str], tipped: set[str],
              words: dict[str, str]) -> tuple[str, str | None] | None:
    """(the words that stand for a drawn widget that shows no text but carries a tooltip of its
    own, the whole sentence of that tooltip where its gui file gives one), or None for any other.

    **A picture whose meaning is only in its tooltip is a unit**: a trait is an icon, and so are
    a relation, a hook and death on a portrait, a skill beside its number, and the button of the
    income chart of a trade route, whose months are invisible buttons with a tooltip each. Counted
    13 December 2026 over the 271 harvested windows: 4231 such widgets in 243 windows, 380 of them
    `normal_trait`, 452 portraits, 129 `relation_icon`, 22 `is_dead`, 15 `hook`; 261 have a
    whole sentence in their file, the rest a tooltip the game fills in, which the reader asks the
    game when it stands on the line (`tip`). Left out are a picture on a button with words, whose
    words say it (135), and one inside another such widget (55), whose tooltip is the outer one's.
    **And a button with a shortcut is said in the help and not as a line** (`keyed_buttons`): the
    close button of nearly every window stands before its title, and would have made "button
    close" the first line of 210 windows. The stand-in words are its name, `normal trait`, or for
    one without a name `tip_unnamed`."""
    source = source_of.get(id(node))
    if source is None or node['address'] in texted or node.get('shortcut'):
        return None
    if any(key == 'shortcut' and value for key, value in source['attrs']):
        return None
    if not (any(key in TIP_KEYS and value for key, value in source['attrs'])
            or any(child['type'] == 'tooltipwidget' for child in source['children'])):
        return None
    button = button_of(node, by_address)
    if button is not None and button['address'] in texted:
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


MARK_COVERS = 0.9       # a mark lies over at least this share of its button
# The last word of a mark's name when it only says how the mark is drawn.
DRAWN_AS = ('glow', 'highlight', 'icon')


def marks(record: pairing.Record, by_address: dict[str, pairing.Harvested],
          source_of: dict[int, guimap.Node | None], area: tuple[int, int]) -> dict[str, list[str]]:
    """Button -> what the game draws over the whole of it while a condition holds, in words.

    **A state only a glow says.** An event option the game flags dangerous is drawn with a red
    glow over the button and nothing else: `dangerous_option`, a widget without text whose
    `visible` is the flag, and `special_option` beside it (her list of what done means puts the
    event first, and Agami says the word before the option). The rule is the shape and not the
    name: a named widget without text, with a `visible` condition, drawn, hanging in a button and
    covering it, says its name. Counted over the harvest on 12 December 2026, over the buttons
    that carry text: 54 kinds of such widget are drawn 717 times, and covering the button are the
    two marks of an option, the glow of a core tenet and of a prohibited one, and the highlight
    of the tutorial; decoration and state icons cover a corner of it, half at most. A widget
    that holds text is no mark but a part of the button, and one whose condition is the button's
    own `down` is the open tab, which says selected already (`button_down`).
    """
    holds_text = holding_text(record, by_address)
    found: dict[str, list[str]] = {}
    for node in record['tree']:
        source = source_of.get(id(node))
        if (source is None or not node['name'] or node['class'] in hotkeys.BUTTONS
                or node['address'] in holds_text or node['state'] is None):
            continue
        shown_while = [' '.join(str(value).split()) for key, value in source['attrs'] if key == 'visible' and value]
        hangs_in = by_address.get(node['parent'])
        button = button_of(hangs_in, by_address) if hangs_in is not None else None
        if not shown_while or not shown_while[-1].startswith('[') or button is None:
            continue
        x, y, width, height = node['screen_rect']
        left, top, wide, high = button['screen_rect']
        shared = (max(0.0, min(left + wide, x + width) - max(left, x))
                  * max(0.0, min(top + high, y + height) - max(top, y)))
        behind = source_of.get(id(button))
        down = {' '.join(str(value).split()) for key, value in behind['attrs'] if key == 'down'} if behind else set()
        if (wide * high <= 0 or shared < MARK_COVERS * wide * high or shown_while[-1] in down
                or not on_screen(node, by_address, area)):
            continue
        said = node['name'].replace('_', ' ').split()
        if len(said) > 1 and said[-1] in DRAWN_AS:
            said = said[:-1]
        found.setdefault(button['address'], []).append(' '.join(said))
    return found


def sources(window: str, tables: guimap.Tables,
            record: pairing.Record) -> tuple[dict[int, tuple[str, ...]], dict[int, guimap.Node | None]]:
    """(per widget on disk the lists around it, per live widget of the record its source on disk):
    the window as the gui files describe it, laid beside the widgets the game built."""
    table, local, known, root = tables
    tree = expansion(window, table, local, known)
    return models(tree), {id(built): source
                          for source, built, _ in pairing.pairs(window, table, local, known, root, record, tree)}


def right_targets(record: pairing.Record, by_address: dict[str, pairing.Harvested],
                  source_of: dict[int, guimap.Node | None], area: tuple[int, int],
                  addresses: list[str], words: dict[str, str]) -> dict[str, str]:
    """Widget -> the widget a right click on it goes to: in the smallest holder around it that
    holds a drawn widget whose gui file gives it an `onrightclick`, that one, when it is the only
    one there. Measured 13 December 2026 on Harold in the council window: the portrait of each
    councillor, `councillor_realm`, meets its name three levels up and its opinion two, while the
    holder of the window's title "Council" holds all ten portraits, and so says none.

    **A right click that is handed the object the line shows goes first:** the chain of data
    functions to that object is the same in the text and in what the call is handed. Up from the
    line, the first holder with such a widget gives it, when it is the only one there. In the
    marriage window a candidate with claims has the coat of arms of the claimed title inside the
    button of her row, `DefaultOnCoatOfArmsRightClick(Title.GetID)`, and her portrait beside it,
    `DefaultOnCharacterRightClick(Character.GetID)`; her name, `Character.GetUINameNoTooltip`, met
    the coat of arms first (measured the same day, Cristina). **The chain and not the type:** in the
    ledger the name of an attacker, `War.GetActiveCasusBelli.GetAttacker.GetPrimaryTitle`, would by
    type have taken the coat of arms of the defender. **Only what the call is handed counts:** a
    call on the window itself, `EventWindowData.DebugOpen`, which acts only in debug mode, would
    else have taken the text of events. A line that shows no object, none that a right click near
    it is handed, or one that two right clicks are handed alike, keeps the smallest holder. Over
    the 271 harvested windows (13 December 2026): 75 lines in 6 windows changed, 63 from nothing or
    a coat of arms to the portrait of the character they name, 12 defenders to their coat of
    arms, and none lost its target."""
    under: dict[str, list[str]] = {}
    acts: dict[str, set[str]] = {}
    for node in record['tree']:
        source = source_of.get(id(node))
        calls = [str(value) for key, value in source['attrs'] if key == 'onrightclick' and value] if source else []
        if not calls or not on_screen(node, by_address, area):
            continue
        acts[node['address']] = {chain.rpartition('.')[0] for call in calls
                                 for chain in CHAIN.findall(call.partition('(')[2]) if '.' in chain}
        walk = node['address']
        while walk in by_address:
            under.setdefault(walk, []).append(node['address'])
            walk = by_address[walk]['parent']
    out: dict[str, str] = {}
    for address in addresses:
        source = source_of.get(id(by_address[address]))
        shown = {chain.rpartition('.')[0] for chain in datatypes.chains(guimap.written(source) if source else None, words)
                 if '.' in chain}
        nearest: str | None = None
        walk = address
        while walk in by_address:
            if walk in under:
                nearest = nearest or walk
                acting = [one for one in under[walk] if acts[one] & shown]
                if len(acting) == 1:
                    out[address] = acting[0]
                if acting:
                    break
            walk = by_address[walk]['parent']
        if address not in out and nearest is not None and len(under[nearest]) == 1:
            out[address] = under[nearest][0]
    return out


def button_of(node: pairing.Harvested, by_address: dict[str, pairing.Harvested]) -> pairing.Harvested | None:
    """The button a widget stands on: itself, or the nearest button at most `BUTTON_ABOVE` layouts
    above its parent."""
    walk: pairing.Harvested | None = node
    for _ in range(BUTTON_ABOVE + 2):
        if walk is None or walk['class'] in hotkeys.BUTTONS:
            return walk
        walk = by_address.get(walk['parent'])
    return None


def around(button: pairing.Harvested, by_address: dict[str, pairing.Harvested]) -> list[str]:
    """Where a widget that belongs to a button hangs: under the button itself, under its parent,
    or under the parent's parent."""
    above = by_address.get(button['parent'])
    return [button['address'], button['parent']] + ([above['parent']] if above is not None else [])


def onclicks(source: guimap.Node | None) -> set[str]:
    """What the gui file has a click on this widget call, each call with its spaces evened out."""
    return {' '.join(str(value).split()) for key, value in source['attrs'] if key == 'onclick' and value} if source else set()


SWITCHES = re.compile(r"\[\s*GetVariableSystem\.(?:Set|Toggle|SetOrToggle|Clear)\(\s*'([^']+)'")
INTERFACE = re.compile(r'\[\s*(?:GetVariableSystem\.|PdxGui)')


def switched(source: guimap.Node | None) -> str | None:
    """What a click on this widget switches, in the game's own name for it, when the interface is
    all it touches: every `onclick` sets, toggles or clears a variable of the interface or calls
    the interface itself (`PdxGui...`), and the first variable named is the word. The button
    that holds Alt+1 beside an event option is one: it sets `event_tooltip` and unfolds the
    panel that shows it, under the shortcut name of a sub tab, `sub_tab_1`, which says nothing
    true there."""
    clicks = [str(value) for key, value in source['attrs'] if key == 'onclick' and value] if source else []
    named = [found.group(1) for found in map(SWITCHES.match, clicks) if found]
    return named[0].replace('_', ' ') if named and all(INTERFACE.match(click) for click in clicks) else None


def lender(button: pairing.Harvested, by_address: dict[str, pairing.Harvested],
           by_parent: dict[str, list[pairing.Harvested]],
           source_of: dict[int, guimap.Node | None]) -> pairing.Harvested | None:
    """The button whose shortcut this one answers to while it holds none itself: a drawn button
    beside it that holds one, and that the gui file has call something this one calls too.

    **The option of an event is built so.** The button with the text selects the option on a
    click; beside it stands a button without a size that holds `event_option_1`, Shift+1, and
    selects it too (`button_event_shortcut` in event_windows.gui). The game hides that one on an
    option flagged dangerous, which so has no key and says none. The button beside it that holds
    Alt+1 calls something else, the preview of the tooltip, and lends nothing. Measured
    12 December 2026 on an event the clock brought in a feast, without debug mode: three options
    said with Shift+1 to Shift+3; and on one called up through the console: five options,
    Shift+1, 2, 3 and 5 drawn, and none on the fourth, the dangerous one.
    """
    clicks = onclicks(source_of.get(id(button)))
    if not clicks:
        return None
    for address in around(button, by_address):
        for other in by_parent.get(address, []):
            if (other is not button and other.get('shortcut') and onscreen.shown_in_record(other, by_address)
                    and clicks & onclicks(source_of.get(id(other)))):
                return other
    return None


def shortcuts(button: pairing.Harvested, by_address: dict[str, pairing.Harvested],
              by_parent: dict[str, list[pairing.Harvested]],
              source_of: dict[int, guimap.Node | None]) -> list[str]:
    """The shortcuts of a button by name: the one the game holds in the button itself, or in a
    button beside it that does the same (`lender`), then the others the gui file declares there.

    **The game is the source and the file adds to it.** A button holds the name of its shortcut,
    computed names included - `tab_2`, which the file writes as a sum - but only the first
    (`tools\\ck3\\hotkeys.py`); the template of the primary button declares `confirm` and
    `confirm_2`, Enter and Alt+C, and the second is the one that reaches the game, since Enter is
    the reader's. Where the game holds none, none is said, whatever the file declares: a record
    from before 12 December 2026 does not keep it, and the lines read from it are silent about keys.
    """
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


def own_keys(record: pairing.Record, area: tuple[int, int]) -> dict[str, str]:
    """Shortcut -> the button that holds it, for the buttons of this window that are drawn and
    that the game has not switched off: the keys that act in it now. Where a row repeats a
    shortcut, the first button that holds it."""
    by_address = {node['address']: node for node in record['tree']}
    found: dict[str, str] = {}
    for node in record['tree']:
        name, state = node.get('shortcut'), node['state']
        if name and state is not None and not state & onscreen.SWITCHED_OFF and on_screen(node, by_address, area):
            found.setdefault(name, node['address'])
    return found


class Keyed(TypedDict):
    """One shortcut of the game on a drawn button: its keys as they are said and how many they
    are, what the button is, the button, and whether the game itself named it - by its text or
    its tooltip - or only the words for its shortcut were left."""
    keys: str
    count: int
    what: str
    address: str
    named: bool


def keyed_buttons(window: str, tables: guimap.Tables, record: pairing.Record, area: tuple[int, int]) -> list[Keyed]:
    """Every shortcut of the game that a drawn button of this window answers to, with what it is,
    in the order of the window: Ctrl+2 is Succession, Escape closes the window.

    What it is, is the text on the button, unless that is a bare number, which names nothing;
    without text, the first line of the tooltip its gui file hangs on it, when that is a whole
    sentence; then what it switches, when that is all it does (`switched`); and last the words
    for the name of its shortcut (`hotkeys.words`), which the caller may better with the game's
    own tooltip. A key works only where its widget is drawn (`brief\\invoer.md`, de
    toetsenrondes), so this follows what is drawn now; a button the game switched off says so.
    **One line a shortcut:** where two buttons hold the same one, the one with the most keys
    stays, and of two alike the one the game named.
    """
    _, source_of = sources(window, tables, record)
    words = words_table()
    by_address = {node['address']: node for node in record['tree']}
    by_parent, top = pairing.live_tree(record)
    order = live_order(by_parent, top)
    text_on: dict[str, str] = {}
    for node in order:
        text = icons.spoken(node['text'] or '', words)
        if text and node['state'] is not None and on_screen(node, by_address, area):
            button = button_of(node, by_address)
            if button is not None and button['address'] not in text_on:
                text_on[button['address']] = text
                lends = None if button.get('shortcut') else lender(button, by_address, by_parent, source_of)
                if lends is not None:
                    text_on.setdefault(lends['address'], text)
    out: dict[str, Keyed] = {}
    for node in order:
        state, held = node['state'], node.get('shortcut')
        if not held or state is None or not on_screen(node, by_address, area):
            continue
        found = hotkeys.keys(shortcuts(node, by_address, by_parent, source_of))
        text = text_on.get(node['address'], '')
        tip = re.split(r'\\n|\n', tooltip_of(node, source_of, words)[1] or '')[0].strip()
        name = ('' if NUMBER.match(text) else text) or tip
        what = name or switched(source_of.get(id(node))) or hotkeys.words(held)
        entry: Keyed = {'keys': hotkeys.either(found), 'count': len(found),
                        'what': ', '.join(part for part in (state_word(state), what) if part),
                        'address': node['address'], 'named': bool(name)}
        before = out.get(held)
        if found and (before is None or (entry['count'], entry['named']) > (before['count'], before['named'])):
            out[held] = entry
    return list(out.values())


EITHER, LEFT = 'either', 'left'
DROPDOWN_ABOVE = 6      # the choice of a dropdown stands in its button, at most this many widgets below it


def control(node: pairing.Harvested, by_address: dict[str, pairing.Harvested],
            by_parent: dict[str, list[pairing.Harvested]]) -> Act | None:
    """The control a text is the value of - the choice a dropdown shows, the number beside a
    slider - or None for any other text.

    A slider is a `ScrollBar` that is not the bar of a scroll area, and its value the text beside
    it under the same parent; its buttons at either end step it, one per cent a click on Pan Speed
    (measured 11 December 2026). The choice of a dropdown is the text inside the `Dropdown` with
    no scroll area above it: the entries of an open one hang in a scroll area and are not its
    value. Its button opens it.
    Counted over the harvest on 11 December 2026: of 179 such choices 166 have their label as the
    text just before them on their line, as have all five slider values; the 12 that do not are
    "Select Saved Filter", which has no label and a button to its right.
    """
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
            return {'press': button, 'dropdown': above['address']} if button else None
        above = by_address.get(above['parent'])
    return None


def entries(record: pairing.Record, dropdown: str) -> list[tuple[str, str]]:
    """(text, the button to click) for every entry an open dropdown draws, top to bottom.

    An entry is a text below the dropdown with a scroll area in between; a shut dropdown builds
    none (measured 11 December 2026: Autosave Interval drew five once its button was clicked, and
    a click on one set it and shut the list).
    """
    by_address = {node['address']: node for node in record['tree']}
    found: list[tuple[float, str, str]] = []
    words = words_table()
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


# A check button says checked or not checked (`line_checked`, `line_not_checked`); a text on a
# button that is down says selected after itself (`line_selected`), and one on a button that is up
# says nothing.
DOWN_FRAMES = ('downframe', 'downhoverframe', 'downpressedframe')
BUTTON_ABOVE = 3        # a text sits in its button, or at most this many layouts below it


def is_down(node: pairing.Harvested, by_address: dict[str, pairing.Harvested],
            by_parent: dict[str, list[pairing.Harvested]],
            source_of: dict[int, guimap.Node | None]) -> bool:
    """Does this text stand on a button that is down: the tab that is open, a part that is unfolded?"""
    button = button_of(node, by_address)
    return (button is not None and button['class'] == 'PushButton'
            and button_down(button, by_address, by_parent, source_of))


def button_down(button: pairing.Harvested, by_address: dict[str, pairing.Harvested],
                by_parent: dict[str, list[pairing.Harvested]],
                source_of: dict[int, guimap.Node | None]) -> bool:
    """Is this button down, as its gui file means it with `down`? Two witnesses, either is enough.

    **Its frame.** A button draws the down frame its file names while the condition holds, and no
    byte of its own follows the choice (measured 11 December 2026 on Ghur played, 1.21.1.1, over
    the windows on F1 to F10: every drawn button with `down` drew a frame its file names, and in
    six windows the down frame moved with a click on another tab and back). So: the frame the
    record holds is one of the three down frames of the file, and not also the frame for up.
    Under the pointer a button whose down frame is also its hover frame reads as down.

    **A widget beside it whose `visible` is the very same condition.** The task button of a
    councillor names one frame for down and up, and beside it stands the glow, shown while the
    task is the active one: 15 task buttons, 5 glows, one per councillor, as on the screen. Beside
    it is under the same parent, under the button itself, or under the parent's parent. Over the
    harvest all 25 clickable buttons whose frames say nothing have one, and 35 of the 39 that name
    no frame have not: there this says no, which is silence (`brief\\zichtbaarheid.md`).
    """
    source = source_of.get(id(button))
    if source is None:
        return False
    attrs = {key: ' '.join(str(value).split()) for key, value in source['attrs']}
    if 'down' not in attrs:
        return False
    down = {attrs[key] for key in DOWN_FRAMES if key in attrs}
    if button.get('frame') is not None and str(button['frame']) in down and attrs.get('upframe') not in down:
        return True
    for address in around(button, by_address):
        for other in by_parent.get(address, []):
            beside = source_of.get(id(other))
            if (other is not button and beside is not None and onscreen.shown_in_record(other, by_address)
                    and any(key == 'visible' and ' '.join(str(value).split()) == attrs['down']
                            for key, value in beside['attrs'])):
                return True
    return False


SCREENS: dict[str, list[str]] | None = None
CLOSED: set[str] = set()


def screen_rules() -> dict[str, list[str]]:
    """Per window, what a screen file adds on top of the reading rule.

    **A screen file is an exception on top of the reading rule, and this is where it is applied.**
    The format and its check have existed since 19 September 2026; nothing read them, so a file
    could be written, pass the check and change nothing at all.

    Two things are read here. `order` says which lines come first in the windows the file names,
    and everything it does not name keeps following in the order the gui files give. And
    `close = after` in a `list` says the end of that list, in every window whose list is filled
    from that data function (`CLOSED`, `closes`): **the end of a list is silent, with a closing
    line under the options of an event alone** (her decision, `brief\\schermen.md`, vorm en
    bediening), and the options of an event stand in ten harvested windows besides the three the
    file names, `big_event_window` and `visit_settlement_window` among them. Until 13 December 2026
    the reader said the end of every list: 148 closing lines over the 271 harvested windows, where
    4 now stand. Until 12 December 2026 a `key` block hung
    a sentence about the key of a row on the line that counts the list; since that day a button
    says the key the game holds for it (`shortcuts`), in every window, and the block is gone.

    **The rest is deliberately not wired, and that is a finding rather than a gap.** The rest of
    `list` is what the generic rule already does for every repeated container - its count of rows
    once, a list inside a row folded into it, no announcement for one row - so a file saying it
    changes nothing. `state` was a word per screen and is
    a field since 20 September 2026 that holds for every button in the game. And `explain` names a
    data function - `[EventOption.GetTooltip]` - which nothing here can evaluate; wiring it would
    be machinery for a case that cannot occur, and the explain key already says when there is no
    sentence to give.

    A patch that takes a function away costs its line its place and nothing else - it falls back
    into file order, and `tools\\ck3\\screens.py` says which one is gone.
    """
    global SCREENS
    if SCREENS is None:
        from tools.ck3 import screens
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


def in_order(window: str, found: list[Unit]) -> list[Unit]:
    """The units with what a screen file names first, first. Stable, so the rest keeps its order.

    A unit that belongs to a list takes the rank of its list, so a group never gets torn apart by
    one of its rows matching.

    **A line may name a widget instead of a data function, and it has to.** Not every text box is
    filled by one: `character_name` carries the name of the character and no function at all, so a
    screen file that points at `GetNameNoTooltip` matches nothing - while `tools\\ck3\\screens.py`
    reports it as fine, because that function does exist elsewhere in the gui set. That check
    proves a name is not gone; it does not prove it points at the widget you meant.
    """
    wanted = screen_rules().get(window, [])
    if not wanted:
        return found
    rank = {name: place for place, name in enumerate(wanted)}

    def place_of(unit: Unit) -> int:
        for key in (_function(unit['model']) if unit['model'] else None,
                    _function(unit['fills']) if unit['fills'] else None,
                    unit['name']):
            if key and key in rank:
                return rank[key]
        return len(wanted)

    return sorted(found, key=place_of)


def state_word(state: int) -> str | None:
    """`unavailable` in front of a line whose button the game has switched off, or nothing.

    **A field rather than a rule per screen.** 0x02 in the state byte is `enabled` false on the
    widget or on any ancestor, and the game copies it down the whole subtree (`onscreen.flags_for`),
    so the text inside a switched-off button carries it itself. First seen 20 September 2026 on the
    save dialog: its save button went from 0x00 to 0x06 and back while the name field was emptied
    and typed into, and the cancel button beside it did not move.

    The word goes in front, because a state that arrives after the sentence arrives too late to
    act on.
    """
    return wording.say('line_unavailable') if state & onscreen.SWITCHED_OFF else None


def spoken(unit: Unit) -> str:
    """One unit as it is said.

    A number says nothing on its own: 89 is gold or prestige or a count of men, and a player who
    cannot see the icon beside it has no way to tell. The gui file does know - it says which data
    function fills that box - so the label comes from there. Measured 19 September 2026 over ten
    windows holding data: of 93 bare numbers, 83 carry such a function.

    Only a number gets one. A text that is already a word says what it is, and prefixing that
    would turn `Duke Marianos of Nobatia` into a form to be filled in.

    A state word goes in front of all of it, because it has to arrive before the words it changes
    the meaning of.
    """
    said = unit['text']
    if unit['fills'] and NUMBER.match(said):
        label = label_of(unit['fills'])
        if label:
            said = f'{label} {said}'
    if unit.get('chosen'):
        said = f"{said}, {wording.say('line_selected')}"
    if unit.get('keys'):
        said = f"{said}, {unit['keys']}"
    return ', '.join(part for part in (unit['state'], *unit.get('marks', []), said) if part)


def labelled(found: list[Unit]) -> list[Unit]:
    """The value of a control and its label on the same line of the screen are one unit, the label
    first: "Show nudity, checked", "Autosave Interval, Every year", "Pan Speed, 50%".

    A check button carries no text of its own: none of the 93 drawn in the harvest holds one.
    Its label is the text beside it, and on which side differs per window: of those 93 it is the
    unit just after it, to its right, for 46, the unit just before it, to its left, for 37, and 6
    have no text on their line at all (counted 11 December 2026). So the tree does not say which
    text it is and the screen does: of the texts whose height overlaps the box, the one nearest to
    it sideways. The label of a choice or a number stands to its left (`control`). A value
    without a label keeps its own line. The joined unit answers to the control of its value.
    """
    out = list(found)
    for unit in found:
        side = unit.get('label_side')
        if not side:
            continue
        x, y, width, height = unit['rect']
        line = [index for index, other in enumerate(out)
                if not other.get('label_side') and 'rect' in other
                and other['rect'][1] < y + height and y < other['rect'][1] + other['rect'][3]
                and (side == EITHER or other['rect'][0] < x)]
        if not line:
            continue
        nearest = min(line, key=lambda index: min(abs(out[index]['rect'][0] - (x + width)),
                                                  abs(x - (out[index]['rect'][0] + out[index]['rect'][2]))))
        merged = out[nearest].copy()
        # A label that ends in a colon already says a value follows: "Sort by: Rank".
        merged['text'] = '{}{} {}'.format(merged['text'], '' if merged['text'].endswith(':') else ',', unit['text'])
        merged['act'] = unit.get('act')
        merged['keys'] = merged.get('keys') or unit.get('keys', '')
        out[nearest] = merged
        del out[next(index for index, other in enumerate(out) if other is unit)]
    return out


def joined(found: list[Unit]) -> list[Unit]:
    """A bare number and the label beside it under the same parent are one unit, label first.

    **The file order puts the value before the thing it is about**, so a reader that speaks one
    unit per keystroke says `56` and only then `Duke Marianos of Nobatia,`. Whoever is listening
    has to hold the number until the next press to know what it was, and in a list of ten that
    happens ten times.

    **The same parent is the whole rule, and it is narrow on purpose.** Counted over the harvest on
    20 September 2026: of 141 bare numbers, 13 have a label under the same parent, 78 have one
    beside them under a different parent, and 50 have no text beside them at all. Joining across
    parents is what looks tempting and is not safe - in that group of 78 the label sits before the
    number in some and after it in others, so half of them would be glued to the wrong word. Those
    13 are clean: `Duke Marianos of Nobatia, 56`, `Family 3`, `Courtiers 9`, `Ongoing Wars 54`,
    `Monthly Maintenance: -0.4`.
    **That number is a floor**: the harvest is mostly the console route and those windows carry
    captions without values, so a window with data holds far more numbers than this counts. The
    rule is narrow enough that more of them can only help it.

    **What it deliberately does not solve** is the opinion beside a portrait, which is what raised
    the question. Measured the same day on the character window: `+83` sits three levels below the
    ancestor it shares with `Spouse` and the label sits two, and the three portraits are each built
    differently. That is not a shape to write a rule on; it belongs in a screen file.
    """
    out: list[Unit] = []
    taken: set[int] = set()
    for index, unit in enumerate(found):
        if index in taken:
            continue
        if not NUMBER.match(unit['text']):
            out.append(unit)
            continue
        partner: int | None = None
        for other in (index - 1, index + 1):
            if other < 0 or other >= len(found) or other in taken:
                continue
            beside = found[other]
            if not NUMBER.match(beside['text']) and beside['parent'] == unit['parent']:
                partner = other
                break
        if partner is None:
            out.append(unit)
            continue
        label = found[partner]
        taken.add(partner)
        if partner < index and out and out[-1] is label:
            out.pop()
        merged = label.copy()
        merged['text'] = '{} {}'.format(label['text'], unit['text'])
        merged['keys'] = label.get('keys') or unit.get('keys', '')
        out.append(merged)
    return out


def _line(say: str, unit: Unit) -> Line:
    """A line that stands for one unit: what explains it, where a click and a right click on it
    go, what it carries, and what its gui file writes into it."""
    line: Line = {'say': say, 'explain': unit['explain'], 'address': unit['address'], 'act': unit.get('act'),
                  'source': unit.get('source')}
    if 'right' in unit:
        line['right'] = unit['right']
    if unit.get('tip'):
        line['tip'], line['shown'] = True, unit['shown']
    if unit.get('hover'):
        line['hover'] = True
    return line


def sentences(found: list[Unit], window: str) -> list[Line]:
    """The units as the lines a player hears: each one what it says, and what explains it.

    **A line is a pair and not a string, since 20 September 2026.** The explain key needs the
    tooltip that belongs to the line the reader is standing on, and a list of strings has nowhere
    to keep it. The lines a list adds around its rows - its size, and its end where a screen file
    asks for it (`screen_rules`) - explain nothing.

    **A list inside a row of another list is folded into that row, and a list of one row is not
    announced.** Decided 21 September 2026 with the player, after the message settings read as
    fourteen lists of one: every category row carries a list of its own, and grouping on the nearest
    list cut the outer list at each inner one - 56 of that window's 94 lines were announcements, and
    over the 25 windows with a player route 124 of 723. Now the outer list is said once with its
    real count, and a row carries its inner list: the one item when there is one - the chosen entry
    of a dropdown, "New Heir, Toast" - and how many when there are more, with the items themselves
    as lines of their own under `inner`, which the reader opens beneath the row (`Reader.fold`).
    The rows are the units at the shallowest depth of the group. A unit of an inner list belongs to the row before it, which is how the
    tree orders them; one that comes before any row becomes a row itself. A list of one row is that
    row.
    """
    found = in_order(window, joined(labelled(found)))

    def row_at(unit: Unit, depth: int) -> str:
        """The live widget the unit stands in at this depth of lists, or the unit itself."""
        rows_up = unit['rows']
        return rows_up[depth - 1] if len(rows_up) >= depth else unit['address']

    out: list[Line] = []
    at = 0
    while at < len(found):
        chain = found[at]['models']
        if not chain:
            out.append(_line(spoken(found[at]), found[at]))
            at += 1
            continue
        outer = chain[0]
        group: list[Unit] = []
        while at < len(found) and found[at]['models'][:1] == (outer,):
            group.append(found[at])
            at += 1
        # The rows are counted at the shallowest depth of the group, which is not always the outer
        # list itself: in the message settings every text sits one list deeper. A row is the live
        # widget the unit stands in, so the name, value and icon text of one entry count once.
        base = min(len(unit['models']) for unit in group)

        rows: dict[str, tuple[list[Unit], list[Unit]]] = {}
        for unit in group:
            entry = rows.setdefault(row_at(unit, base), ([], []))
            entry[0 if len(unit['models']) == base else 1].append(unit)
        # The first unit of every row, taken before the loop below pops one off a row that has no
        # unit of its own: after that pop a row with one inner unit is empty.
        firsts = [own[0] if own else inner[0] for own, inner in rows.values()]
        place = {id(unit): index for index, unit in enumerate(group)}
        lines: list[Line] = []
        for own, inner in rows.values():
            said_here = [spoken(unit) for unit in own] or [spoken(inner.pop(0))]
            # A row can carry more than one list - the skills of a marriage candidate and her
            # alliance - and each is folded by itself: counted together they went under the name
            # of the first, "6 skill items" for five skills and one ally (10 December 2026).
            lists: dict[str, list[Unit]] = {}
            for one in inner:
                lists.setdefault(one['models'][base], []).append(one)
            folded: dict[int, list[Line]] = {}
            for model_inner, members in lists.items():
                # A list goes with the line of the row just before it, where the screen shows it:
                # all of them went with the last line, and a trade route said its goods, markets
                # and the months of its income chart after Remove (13 December 2026).
                at_line = max((index for index, unit in enumerate(own) if place[id(unit)] < place[id(members[0])]),
                              default=0)
                inner_rows = {row_at(one, base + 1) for one in members}
                if len(inner_rows) == 1:
                    # One visible entry is said in full: the chosen value of a dropdown - "New
                    # Heir, Toast" - or the one county of a duchy, and a count would hide exactly
                    # what the row is about.
                    said_here[at_line] += ', ' + ', '.join(spoken(one) for one in members)
                else:
                    said_here[at_line] += f', {len(inner_rows)} {label_of(model_inner)}'
                    # The items go with the row, one line each, for the reader to open there.
                    items: dict[str, list[Unit]] = {}
                    for one in members:
                        items.setdefault(row_at(one, base + 1), []).append(one)
                    folded.setdefault(at_line, []).extend(
                        _line(', '.join(spoken(one) for one in item), item[0]) for item in items.values())
            first = own[0] if own else None
            for index, say in enumerate(said_here):
                owner = own[index] if index < len(own) else first
                lines.append(_line(say, owner) if owner else {'say': say, 'explain': None})
                if index in folded:
                    lines[-1]['inner'] = folded[index]
        model = firsts[0]['models'][-1]
        word = label_of(model)
        if len(firsts) == 1:
            out += lines
            continue
        out.append({'say': wording.say('list_count', count=len(firsts), items=word), 'explain': None, 'opens': True})
        out += lines
        if closes(outer):
            out.append({'say': wording.say('list_end', items=word), 'explain': None})
    return out


def stops(lines: list[Line], record: pairing.Record) -> list[int]:
    """Where each group of lines starts: the lines a jump lands on, in order.

    **A group follows the containers the game built, and nothing is made up.** A cluster is the
    smallest container that holds more than one line; a group is the largest container that holds
    at most one cluster. So a councillor - title and name in one box, skill and opinion beside it -
    is one group, and so is a heading of the settings with the options under it. Taking the
    smallest container alone cut a councillor in three (measured 11 December 2026 on five windows,
    then over the harvest: `brief\\presentatie.md`).

    A run of lines that share such a container is one group, and its first line is a stop. The
    line that counts a list goes with the row after it.
    """
    by_address = {node['address']: node for node in record['tree']}
    inside: collections.defaultdict[str, list[str]] = collections.defaultdict(list)
    for node in record['tree']:
        inside[node['parent']].append(node['address'])
    count: collections.Counter[str] = collections.Counter()
    for line in lines:
        above = by_address[line['address']]['parent'] if 'address' in line else ''
        while above in by_address:
            count[above] += 1
            above = by_address[above]['parent']
    clusters: collections.Counter[str] = collections.Counter()
    for address, held in count.items():
        if held >= 2 and not any(count[child] >= 2 for child in inside[address]):
            above = address
            while above in by_address:
                clusters[above] += 1
                above = by_address[above]['parent']
    found: list[int] = []
    last: str | None = None
    for index, line in enumerate(lines):
        if 'address' not in line:
            continue
        group = by_address[line['address']]['parent']
        while group in by_address and clusters[by_address[group]['parent']] <= 1 \
                and by_address[group]['parent'] in by_address:
            group = by_address[group]['parent']
        if group != last:
            found.append(index - 1 if index and lines[index - 1].get('opens') else index)
            last = group
    return found


NO_STATE = ('This recording keeps no state of a switch: '
            'in the game checked, not checked and selected are said here as well.')
NO_KEYS = ('This recording keeps no shortcuts: '
           'in the game a button says its key here as well.')
# What a record made before a day does not carry, by the field it lacks: the state of a switch
# since 11 December 2026, the shortcut of a button since 12 December 2026.
NOT_KEPT = {'frame': NO_STATE, 'shortcut': NO_KEYS}


def not_kept(record: Harvest) -> list[str]:
    """What this record does not carry that the game says, as sentences. The lines read from an
    older record are silent where the game is not, and whoever listens to it is told so, since
    the lines are judged as what a player hears."""
    return [sentence for field, sentence in NOT_KEPT.items() if not any(field in node for node in record['tree'])]


def read(window: str, tables: guimap.Tables | None = None) -> tuple[list[Line], list[str]]:
    """One harvested window as the lines it says, and what its record does not keep
    (`not_kept`).

    A window the harvest could not open has a record without widgets, and that is said rather than
    read as an empty window.
    """
    with open(os.path.join(paths.HARVEST, window + '.json'), encoding='utf-8') as handle:
        loaded = json.load(handle)
    if not loaded['opened']:
        raise SystemExit(f'{window} was not opened in the harvest, so there is nothing to read')
    record: Harvest = loaded
    width, height = record['size']
    lines = sentences(units(window, tables or guimap.tables(), record, (width, height)), window)
    return lines, not_kept(record)


def owner(nodes: widgettree.Nodes, address: int, window_classes: set[int]) -> int | None:
    """The named window a drawn window is read as: itself, or the nearest named window above it;
    None under no named window, which has no gui file to read it by.

    A window without a name is no window on disk; it is a part of the window it hangs in. The
    building choice of the holding view is one (`widgetid = "district_view"`, no name), solid and
    stacked on top, so it was taken for the window on top and the reading stopped at a window
    called '' (measured 10 December 2026 on Harold, 1.21.1.1). The main menu draws one under no
    named window at all, and the reader stopped there after Exit to Main Menu (13 December 2026).
    """
    while address in nodes and not (nodes[address][0] in window_classes and nodes[address][6]):
        address = nodes[address][5]
    return address if address in nodes else None


def stack(pid: int, game: livewindow.Game, nodes: widgettree.Nodes) -> list[tuple[int, str]]:
    """Every window a player sees now, as (address, name), the one lying on top first: the stack
    the reader reads the top of and switches through (`Reader.switch`).

    **The draw order decides** (`brief\\zichtbaarheid.md`, welk venster bovenop ligt): siblings
    are drawn in list order and the tree keeps that order, so the highest path of sibling numbers
    lies over the rest. A window without a name counts as the named window above it (`owner`).
    **A window that lets the mouse through is drawn without being a panel:** `layer_window` and
    `achievement_popup_window` stand on every screen that way, and the activity planner is one too.
    So one of those counts only while it shows text, and then by the draw order like a panel: the
    menu of interactions a right click opens lets clicks through, in the layer `top` over the
    council window, and was passed over for it while panels went first (measured 13 December 2026
    on Harold)."""
    windows = [a for a, k in nodes.items() if k[0] in game.window_classes]
    drawn = onscreen.shown(nodes, windows)
    index: dict[int, int] = {}
    seen: collections.Counter[int] = collections.Counter()
    children: collections.defaultdict[int, list[int]] = collections.defaultdict(list)
    for address, node in nodes.items():
        index[address] = seen[node[5]]
        seen[node[5]] += 1
        children[node[5]].append(address)

    def path(address: int) -> tuple[int, ...]:
        out: list[int] = []
        while address in nodes:
            out.append(index[address])
            address = nodes[address][5]
        return tuple(reversed(out))

    def shows_text(top: int) -> bool:
        below: list[int] = []
        walk = [top]
        while walk:
            below.append(walk.pop())
            walk.extend(children[below[-1]])
        kinds = widgettree.class_map(pid, {a: nodes[a][0] for a in below})
        texts = [a for a in below
                 if kinds[a] in widgettree.TEXT_CLASSES and widgettree.strip_markup(nodes[a][7]).strip()]
        return bool(onscreen.shown(nodes, texts))

    solid = [a for a, flag in drawn.items() if not flag & onscreen.PASSES_CLICKS]
    clear = [a for a in drawn if a not in solid and shows_text(a)]
    out: dict[int, tuple[int, ...]] = {}
    for address in solid + clear:
        named = owner(nodes, address, game.window_classes)
        if named is not None:
            out[named] = max(out.get(named, ()), path(address))
    return [(address, nodes[address][6]) for address in sorted(out, key=out.__getitem__, reverse=True)]


def live(pid: int, window: str | None = None, game: livewindow.Game | None = None,
         tables: guimap.Tables | None = None, nodes: widgettree.Nodes | None = None, here: int | None = None
         ) -> tuple[str | None, list[Line], pairing.Record | None, Ground | None]:
    """The window that is on top in the running game, as the lines it says; and with them the
    record they were read from and the tree a click on one of them asks (`Ground`), both None when
    no window is drawn.

    This is the other half of the same rule: the units come from the tree of this moment instead
    of from a harvested record, and everything after that is shared. Which window is on top is
    the draw order (`stack`).

    `game` and `tables` are handed in by a caller that reads more than once. Building either costs
    seconds - a field check and a walk to the root, and the templates of some six hundred gui files - and
    neither changes while the game runs. `nodes` is a tree the caller walked just now, and `here`
    the window of that name to read, one of the `stack`.
    """
    if game is None:
        game = livewindow.Game(pid)
    if nodes is None:
        nodes = game.tree()
    if window is None:
        found = stack(pid, game, nodes)
        if not found:
            return None, [], None, None
        here, window = found[0]
    record, nodes, scales, classes = livewindow.record(game, window, here, nodes)
    lines = sentences(units(window, tables or guimap.tables(), record, onscreen.drawing_area()), window)
    return window, lines, record, (nodes, scales, classes)


def main() -> None:
    windows = [name for name in sys.argv[1:] if not name.startswith('--')]
    aloud = '--speak' in sys.argv
    if aloud:
        speech.aloud()

    if '--live' in sys.argv:
        pid = int(windows[0])
        name, lines, _, _ = live(pid, windows[1] if len(windows) > 1 else None)
        if name is None:
            print('no window is drawn')
            return
        print(f'{name}, {len(lines)} lines')
        for line in lines:
            print(f"    {line['say']!s:<60} {line['explain'] or ''}")
        if aloud:
            for line in lines:
                speech.output(line['say'], speech.QUEUE)
        return

    if not windows:
        windows = ['ingame_resign_confirmation']

    start = time.time()
    tables = guimap.tables()
    print(f'the templates of the gui files, once: {time.time() - start:.1f} s')

    for window in windows:
        start = time.time()
        lines, missing = read(window, tables)
        print(f'\n{window}, {len(lines)} lines, {time.time() - start:.2f} s')
        for sentence in missing:
            print(f'    {sentence}')
        for line in lines:
            print(f"    {line['say']!s:<60} {line['explain'] or ''}")
        if aloud:
            for say in missing + [line['say'] for line in lines]:
                speech.output(say, speech.QUEUE)


if __name__ == '__main__':
    main()
