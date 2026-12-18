"""The units of a window: every text a player has on it, in the order the game draws, with what
the gui files say about it.
"""
from typing import NotRequired, TypedDict

from product.disk import guibuild, guimap
from product.engine import geometry, hotkeys, recorded
from product.reading import (
    buttons,
    conditions,
    controls,
    descent,
    filetips,
    icons,
    labels,
    pairing,
    rightclick,
    ticks,
    unbuilt,
    widgets,
)
from product.voice import wording


class Unit(TypedDict):
    """One text on screen, with what the gui files say about it and where it stands."""
    text: str                   # what it says, the markup taken off
    model: str | None           # the innermost list it belongs to, or None
    models: tuple[str, ...]     # every list around it, outermost first
    rows: tuple[str, ...]       # per list around it, the row it stands in, as a live address
    totals: NotRequired[dict[str, int | None]]      # row -> how many its list has, where not all are built (`totals`)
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
    act: NotRequired[controls.Act | None]        # the control this unit is the value of
    keys: NotRequired[str]              # the keys of the button it stands on, as they are said
    right: NotRequired[str]             # the widget a right click on it goes to (`right_targets`)
    marks: NotRequired[list[str]]       # what the game draws over the whole button, in words (`marks`)
    tip: NotRequired[bool]              # its widget shows no text, and the game's tooltip names it (`tip_words`)
    shown: NotRequired[str]             # for `tip`: the words that stand in its text until that tooltip is read
    hover: NotRequired[bool]            # its widget appears when the mouse enters it (`appears`)
    value: NotRequired[str]             # a bare number the game's tooltip on it names (`names_number`)
    concept: NotRequired[bool]          # for `value`: a concept names it already (`names_itself`)
    person: NotRequired[str]            # the item of the person in a family tree this unit belongs to
    named: NotRequired[bool]            # the name of that person, with the four below
    states: NotRequired[list[str]]      # what the pictures beside it say: dead, You, vacant
    portrait: NotRequired[str]          # the button that opens them
    child_of: NotRequired[str]          # the name of the parent they stand under
    paragraph: NotRequired[int]         # of a text of more lines: which of them, as memory counts them
    title: NotRequired[bool]            # the title of the window, where it does not come first by itself
    children: NotRequired[int]          # and how many children the tree shows under it


def units(window: str, tables: guimap.Tables, record: recorded.Record,
          area: tuple[int, int]) -> list[Unit]:
    """Every unit this window says, in reading order, on the drawing area the record was taken on, a
    button saying its key once, on its first text."""
    model_of, source_of = widgets.sources(window, tables, record)
    words = labels.words_table()
    by_address = {node['address']: node for node in record['tree']}
    by_parent, top = pairing.live_tree(record)
    out: list[Unit] = []
    keyed: set[str] = set()
    marked = buttons.marks(record, by_address, source_of, area)
    barred = ticks.crossed(record, by_address, source_of, area)
    required = ticks.requirements(record, by_address, source_of, area)
    texted = widgets.holding_text(record, by_address)
    witnessed = conditions.witnessed(record['tree'], source_of, by_address)
    tipped: set[str] = set()
    vacant: set[str] = set()
    totals = unbuilt.totals(record)
    for node in widgets.live_order(by_parent, top, source_of):
        (line, text), *paragraphs = _paragraphs(node['text'], words)
        if node['address'] in required:
            text = f"{required[node['address']]} {text}"
        checked = node.get('checked')
        if checked is not None:
            text = wording.say('line_checked' if checked else 'line_not_checked')
        state = node['state']
        source = source_of.get(id(node))
        hover = widgets.appears(source)
        if state is None or not widgets.on_screen(node, by_address, area, hover):
            continue
        tip: tuple[str, str | None] | None = None
        if not text:
            tip = filetips.tip_words(node, by_address, source_of, texted, tipped, words, witnessed)
            # A picture of a point high shows nothing: the court hangs a tooltip on such an anchor.
            if tip is None or min(geometry.visible_in_record(node, by_address, area)[2:]) <= 1:
                continue
            tipped.add(node['address'])
            text = tip[0]
        chain = model_of.get(id(source), ()) if source else ()
        act: controls.Act | None = {'press': node['address']} if checked is not None else controls.control(node, by_address, by_parent)
        if act and 'dropdown' in act:
            act['choice'] = text
        button = widgets.button_of(node, by_address)
        said = ''
        drawn_over: list[str] = []
        if button is not None and button['address'] not in keyed:
            keyed.add(button['address'])
            said = hotkeys.said(buttons.shortcuts(button, by_address, by_parent, source_of))
            drawn_over = marked.get(button['address'], [])
        unit: Unit = {'text': text, 'model': chain[-1] if chain else None, 'models': chain,
                      'rows': widgets.rows_of(node, by_address, source_of),
                      'fills': None if tip else widgets.fills(source, words),
                      'source': None if tip else guibuild.written(source) if source else None,
                      'name': node['name'],
                      'state': widgets.state_word(state, (button or node)['address'] in barred),
                      'explain': (tip[1] if tip else None) or filetips.explanation(node['address'], by_address, source_of, words),
                      'address': node['address'], 'parent': node['parent'],
                      'rect': node['screen_rect'],
                      'label_side': controls.EITHER if checked is not None else controls.LEFT if act and not tip else None,
                      'chosen': checked is None and buttons.is_down(node, by_address, by_parent, source_of),
                      'act': None if tip else act, 'keys': said, 'marks': drawn_over}
        of = {row: totals[by_address[row]['parent']] for row in unit['rows'] if by_address[row]['parent'] in totals}
        if of:
            unit['totals'] = of
        if tip and tip[1] is None:
            unit['tip'], unit['shown'] = True, text
            if filetips.stands_for_nobody(source):
                vacant.add(node['address'])
        elif (not tip and labels.NUMBER.match(text) and any(char.isdigit() for char in text)
              and filetips.names_number(node, by_address, source_of, witnessed)):
            unit['value'] = text
            if unit['fills'] and labels.names_itself(unit['fills']):
                unit['concept'] = True
        if hover:
            unit['hover'] = True
        if '\n' in (node['text'] or ''):
            unit['paragraph'] = line
        out.append(unit)
        out += [{**unit, 'text': one, 'keys': '', 'marks': [], 'paragraph': at} for at, one in paragraphs]
    out = _say_vacant(out, vacant)
    _name_kin(out, tipped, descent.kin(widgets.EXPANDED[window], record, by_address, source_of), record, by_address, source_of)
    # A window starts with its first text that is no bare number, which names it in the help and on
    # Ctrl+Tab: a picture before it, a coat of arms before the title of a vassal, or the opinion on a
    # portrait, comes right after it - unless it is
    # a row of the same list, which moving would cut in two.
    first = next((index for index, unit in enumerate(out)
                  if unit['address'] not in tipped and not labels.NUMBER.match(unit['text'])), 0)
    if not out[first:] or not any(unit['models'][:1] == out[first]['models'][:1] != () for unit in out[:first]):
        out = out[first:first + 1] + out[:first] + out[first + 1:]
    _mark_title(out, {unit['address']: _size(source_of.get(id(by_address[unit['address']]))) for unit in out
                      if unit['address'] not in tipped})
    targets = rightclick.right_targets(record, by_address, source_of, area, [unit['address'] for unit in out], words)
    for unit in out:
        if unit['address'] in targets:
            unit['right'] = targets[unit['address']]
    return out


def _say_vacant(found: list[Unit], vacant: set[str]) -> list[Unit]:
    """The units without the pictures that stand for nobody and have words on them, the first of those
    words saying it is vacant, "Guru, vacant": a click and the explain key on them reach the picture too.

    A post that is filled says who holds it by their portrait, her decision of 17 December 2026."""
    spots = [(geometry.middle((unit['rect'][0], unit['rect'][1], unit['rect'][2], unit['rect'][3])), unit)
             for unit in found if not unit.get('tip')]
    out: list[Unit] = []
    for unit in found:
        if unit['address'] in vacant:
            x, y, width, height = unit['rect']
            words = next((one for (across, down), one in spots if x <= across < x + width and y <= down < y + height), None)
            if words is not None:
                words['states'] = [wording.say('line_vacant')]
                continue
        out.append(unit)
    return out


def _paragraphs(text: str | None, words: dict[str, str]) -> list[tuple[int, str]]:
    """The lines of a text with their number as they are said, each with its own icons, empty ones left
    out: the effects and requirements of a decision one by one, "met: You are the Top Liege"; one
    empty line for no text."""
    return [(at, line) for at, one in enumerate((text or '').split('\n')) if (line := icons.spoken(one, words))] or [(0, '')]


TITLE = 18          # points, the smallest letter a title has; a plain text has 15


def _size(source: guibuild.Node | None) -> float:
    """The size of the letters the gui file gives a text, 0 where it writes none or works it out."""
    written = guibuild.attribute(source, 'fontsize') if source else None
    try:
        return float(written or 0)
    except ValueError:
        return 0


def _mark_title(found: list[Unit], sizes: dict[str, float]) -> None:
    """Marks the title of the window where the first text is smaller than a title: the largest text of
    at least that size that is no number and in no list, for `reading.titled`.

    Of 257 harvested windows 229 began with their largest text; the domicile began with "5 scene
    items:" and an activity with the description of its event (16 December 2026)."""
    if not found or sizes.get(found[0]['address'], 0) >= TITLE:
        return
    large = [(size, -at) for at, unit in enumerate(found) if (size := sizes.get(unit['address'], 0)) >= TITLE
             and not unit['models'] and any(char.isalpha() for char in unit['text'])
             and not labels.NUMBER.match(unit['text'].split()[-1])]
    if large:
        found[-max(large)[1]]['title'] = True


def _name_kin(found: list[Unit], tipped: set[str], kin: dict[str, descent.Kin], record: recorded.Record,
              by_address: dict[str, recorded.Harvested], source_of: dict[int, guibuild.Node | None]) -> None:
    """Gives every unit of a person in a family tree that person, and the name, the first text of their
    item that the gui file asks of it, what its line says besides: the states its pictures show, the
    parent they stand under, the number of children under them and the button of their portrait.

    The founder stands under a header with the name of the dynasty, and without the question his ten
    children were each "child of Godwin Dynasty" (16 December 2026, Harold)."""
    if not kin:
        return
    names: dict[str, Unit] = {}
    states: dict[str, list[str]] = {}
    for unit in found:
        person = descent.person_of(unit['address'], kin, by_address)
        if person is None:
            continue
        unit['person'] = person
        if unit['address'] not in tipped:
            if f'{kin[person].item}.' in (unit['fills'] or ''):
                names.setdefault(person, unit)
        elif state := descent.state_of(by_address[unit['address']], unit['text'], bool(unit.get('tip'))):
            states.setdefault(person, []).append(state)
    portraits = descent.portraits(record, kin, by_address, source_of)
    for person, unit in names.items():
        _, parent, children = kin[person]
        unit['named'] = True
        unit['states'] = states.get(person, [])
        if parent in names:
            unit['child_of'] = names[parent]['text']
        if children:
            unit['children'] = children
        if person in portraits:
            unit['portrait'] = portraits[person]
