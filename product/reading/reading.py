"""The reading rule: the units of a window as the lines a player hears, a list said once with
its count, and where a jump lands.

A screen file only adds exceptions on top, so a window nobody tuned still speaks.
"""
import collections
from typing import NotRequired, TypedDict

from product.engine import recorded
from product.reading import controls, labels, screenrules, units
from product.voice import wording


class Line(TypedDict):
    """One line a player hears, the tooltip that explains it, and for a line of a unit the widget a
    click on it goes to and the control it carries."""
    say: str
    explain: str | None
    address: NotRequired[str]
    act: NotRequired[controls.Act | None]
    opens: NotRequired[bool]            # the line that counts a list, before its rows
    tip: NotRequired[bool]              # its widget shows no text: the title of its tooltip says it
    shown: NotRequired[str]             # for `tip`: the words of `say` that title takes the place of, else all of it
    hover: NotRequired[bool]            # its widget appears when the mouse enters it (`appears`)
    source: NotRequired[str | None]     # what the gui file writes into its text: where a place comes from
    right: NotRequired[str]             # the widget a right click on this line goes to (`right_targets`)
    inner: NotRequired[list['Line']]    # the items of the list folded into this row, one line each
    within: NotRequired[int]            # an item the reader opened: the line of its row
    # The pictures folded into this line whose tooltip names them: (address, stand-in, appears on hover).
    folded: NotRequired[list[tuple[str, str, bool]]]
    value: NotRequired[str]             # a bare number the game's tooltip names, said as `shown` until it is read
    concept: NotRequired[bool]          # for `value`: a concept names it already (`names_itself`)
    paragraph: NotRequired[int]         # of a text of more lines: which of them this is


def spoken(unit: units.Unit) -> str:
    """One unit as it is said: its state and marks first, a bare number with the label of its data
    function, then selected and its keys.

    Of 93 bare numbers in ten windows with data, 83 carry a data function (19 September 2026)."""
    said = ', '.join((named(unit), *unit.get('states', [])))
    if 'child_of' in unit:
        said = f"{said}, {wording.say('line_child_of', parent=unit['child_of'])}"
    if 'children' in unit:
        said = f"{said}, {wording.say('line_children', count=unit['children'])}"
    if unit.get('chosen'):
        said = f"{said}, {wording.say('line_selected')}"
    if unit.get('keys'):
        said = f"{said}, {unit['keys']}"
    return ', '.join(part for part in (unit['state'], *unit.get('marks', []), said) if part)


def named(unit: units.Unit) -> str:
    """The text of a unit, a bare number with the label of its data function in front."""
    if unit['fills'] and labels.NUMBER.match(unit['text']):
        label = labels.label_of(unit['fills'])
        if label:
            return f"{label} {unit['text']}"
    return unit['text']


def together(found: list[units.Unit], state: str | None = None) -> str:
    """Units said in one line, a state they share with the one before, `state` at first, said once:
    "unavailable, Grand Wedding, Average Cost: Gold 150"."""
    said: list[str] = []
    for unit in found:
        bare = unit.copy()
        if unit['state'] == state:
            bare['state'] = None
        said.append(spoken(bare))
        state = unit['state']
    return ', '.join(said)


def labelled(found: list[units.Unit]) -> list[units.Unit]:
    """The value of a control and the nearest text on its line, its label, as one unit, label
    first: "Show nudity, checked", "Pan Speed, 50%".

    Of the 93 check buttons in the harvest the label stands to the right for 46 and to the left
    for 37 (11 December 2026)."""
    out = list(found)
    for unit in found:
        side = unit.get('label_side')
        if not side:
            continue
        x, y, width, height = unit['rect']
        line = [index for index, other in enumerate(out)
                if not other.get('label_side') and 'rect' in other
                and other['rect'][1] < y + height and y < other['rect'][1] + other['rect'][3]
                and (side == controls.EITHER or other['rect'][0] < x)]
        if not line:
            continue
        nearest = min(line, key=lambda index: min(abs(out[index]['rect'][0] - (x + width)),
                                                  abs(x - (out[index]['rect'][0] + out[index]['rect'][2]))))
        merged = out[nearest].copy()
        # A label that ends in a colon already says a value follows: "Sort by: Rank".
        merged['text'] = '{}{} {}'.format(merged['text'], '' if merged['text'].endswith(':') else ',', unit['text'])
        merged['act'] = controls.both(merged.get('act'), unit.get('act'))
        merged['keys'] = merged.get('keys') or unit.get('keys', '')
        out[nearest] = merged
        del out[next(index for index, other in enumerate(out) if other is unit)]
    return out


def joined(found: list[units.Unit]) -> list[units.Unit]:
    """A bare number and the text beside it under the same parent as one unit, label first:
    "Family 3".

    Of 141 harvested bare numbers 13 have a label under the same parent and 78 under another,
    before the number in some and after it in others (20 September 2026)."""
    out: list[units.Unit] = []
    taken: set[int] = set()
    for index, unit in enumerate(found):
        if index in taken:
            continue
        if not labels.NUMBER.match(unit['text']):
            out.append(unit)
            continue
        partner: int | None = None
        for other in (index - 1, index + 1):
            if other < 0 or other >= len(found) or other in taken:
                continue
            beside = found[other]
            if not labels.NUMBER.match(beside['text']) and beside['parent'] == unit['parent']:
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


def titled(found: list[units.Unit]) -> list[units.Unit]:
    """The units with the title of the window in front (`units.TITLE`), moved only now, with the number
    that belongs to it: the name in the character window lost its age when it went first before."""
    return sorted(found, key=lambda unit: not unit.get('title'))


def _line(say: str, unit: units.Unit) -> Line:
    """A line that stands for one unit: what explains it, where a click and a right click on it
    go, what it carries, and what its gui file writes into it."""
    line: Line = {'say': say, 'explain': unit['explain'], 'address': unit['address'], 'act': unit.get('act'),
                  'source': unit.get('source')}
    if 'right' in unit:
        line['right'] = unit['right']
    if unit.get('tip'):
        line['tip'], line['shown'] = True, unit['shown']
    if 'value' in unit:
        line['value'], line['shown'] = unit['value'], named(unit)
    if unit.get('concept'):
        line['concept'] = True
    if unit.get('hover'):
        line['hover'] = True
    if 'paragraph' in unit:
        line['paragraph'] = unit['paragraph']
    return line


def _folded(line: Line, found: list[units.Unit]) -> Line:
    """The line with the pictures of other units folded into it that say their tooltip, for the reader
    to ask as it asks the line's own.

    Over the 271 harvested windows 89 such pictures said their stand-in, icon, in the line of another
    unit, 60 of them in the dynasty legacies, never more than one to a line (14 December 2026)."""
    tips = [(unit['address'], unit['shown'], bool(unit.get('hover'))) for unit in found if unit.get('tip')]
    if tips:
        line['folded'] = tips
    return line


def _person(whole: list[units.Unit]) -> list[Line]:
    """The units of one person in a family tree as one line, their name with what the tree says of them,
    the rest of them folded into it, and a click on it one on their portrait.

    The Carolingians, 106 people, were 495 lines (16 December 2026, Rimbert)."""
    name = next((unit for unit in whole if unit.get('named')), None)
    if name is None:
        return [_line(spoken(unit), unit) for unit in whole]
    line = _line(spoken(name), name)
    if 'portrait' in name:
        line['address'] = name['portrait']
    rest = [_line(spoken(unit), unit) for unit in whole if unit is not name]
    if rest:
        line['inner'] = rest
    return [line]


def sentences(found: list[units.Unit], window: str) -> list[Line]:
    """The units as the lines a player hears: a list said once with its count, a list inside a
    row folded into that row, and a list of one row said as that row.

    Unfolded, 56 of the 94 lines of the message settings counted a list of one, her decision
    of 21 September 2026."""
    found = screenrules.in_order(window, titled(joined(labelled(found))))

    def row_at(unit: units.Unit, depth: int) -> str:
        """The live widget the unit stands in at this depth of lists, or the unit itself."""
        rows_up = unit['rows']
        return rows_up[depth - 1] if len(rows_up) >= depth else unit['address']

    def counted(rows_of: dict[str, units.Unit]) -> int | None:
        """How many rows a list has, by these rows of it, each with a unit that stands in it: the ones
        there are, or the whole where the game built only a part, None where that cannot be known
        (`unbuilt.totals`)."""
        whole = [unit['totals'][row] for row, unit in rows_of.items() if row in unit.get('totals', {})]
        return whole[0] if whole else len(rows_of)

    out: list[Line] = []
    at = 0
    while at < len(found):
        chain = found[at]['models']
        person = found[at].get('person')
        if person:
            start = at
            while at < len(found) and found[at].get('person') == person:
                at += 1
            out += _person(found[start:at])
            continue
        if not chain:
            out.append(_line(spoken(found[at]), found[at]))
            at += 1
            continue
        outer = chain[0]
        group: list[units.Unit] = []
        while at < len(found) and found[at]['models'][:1] == (outer,):
            group.append(found[at])
            at += 1
        # The rows are counted at the shallowest depth of the group, which is not always the outer
        # list itself: in the message settings every text sits one list deeper. A row is the live
        # widget the unit stands in, so the name, value and icon text of one entry count once.
        base = min(len(unit['models']) for unit in group)

        rows: dict[str, tuple[list[units.Unit], list[units.Unit]]] = {}
        for unit in group:
            entry = rows.setdefault(row_at(unit, base), ([], []))
            entry[0 if len(unit['models']) == base else 1].append(unit)
        # The first unit of every row, taken before the loop below pops one off a row that has no
        # unit of its own: after that pop a row with one inner unit is empty.
        firsts = [own[0] if own else inner[0] for own, inner in rows.values()]
        place = {id(unit): index for index, unit in enumerate(group)}
        lines: list[Line] = []
        for own, inner in rows.values():
            said_here = [spoken(unit) for unit in own] or [spoken(inner[0])]
            # per line of the row, the units said in it that are not its own
            joined_in: dict[int, list[units.Unit]] = {} if own else {0: [inner.pop(0)]}
            # A row can carry more than one list - the skills of a marriage candidate and her
            # alliance - and each is folded by itself: counted together they went under the name
            # of the first, "6 skill items" for five skills and one ally (10 December 2026).
            lists: dict[str, list[units.Unit]] = {}
            for one in inner:
                lists.setdefault(one['models'][base], []).append(one)
            folded: dict[int, list[Line]] = {}
            for model_inner, members in lists.items():
                # A list goes with the line of the row just before it, where the screen shows it:
                # all of them went with the last line, and a trade route said its goods, markets
                # and the months of its income chart after Remove (13 December 2026).
                at_line = max((index for index, unit in enumerate(own) if place[id(unit)] < place[id(members[0])]),
                              default=0)
                inner_rows = {row_at(one, base + 1): one for one in members}
                held = counted(inner_rows)
                if held == 1:
                    # One visible entry is said in full: the chosen value of a dropdown - "New
                    # Heir, Toast" - or the one county of a duchy, and a count would hide exactly
                    # what the row is about.
                    said_here[at_line] += ', ' + together(members, own[at_line]['state'] if own else None)
                    joined_in.setdefault(at_line, []).extend(members)
                else:
                    said_here[at_line] += ', ' + ' '.join(str(one) for one in (held, labels.label_of(model_inner)) if one)
                    # The items go with the row, one line each, for the reader to open there.
                    items: dict[str, list[units.Unit]] = {}
                    for one in members:
                        items.setdefault(row_at(one, base + 1), []).append(one)
                    folded.setdefault(at_line, []).extend(
                        _folded(_line(together(item), item[0]), item[1:])
                        for item in items.values())
            first = own[0] if own else None
            for index, say in enumerate(said_here):
                owner = own[index] if index < len(own) else first
                lines.append(_folded(_line(say, owner) if owner else {'say': say, 'explain': None},
                                     joined_in.get(index, [])))
                if index in folded:
                    lines[-1]['inner'] = folded[index]
        model = firsts[0]['models'][-1]
        word = labels.label_of(model)
        count = counted(dict(zip(rows, firsts, strict=True)))
        if count == 1:
            out += lines
            continue
        out.append({'say': wording.say('list_count', count=count, items=word) if count else wording.say('list_head', items=word), 'explain': None, 'opens': True})
        out += lines
        if screenrules.closes(outer):
            out.append({'say': wording.say('list_end', items=word), 'explain': None})
    return out


def stops(lines: list[Line], record: recorded.Record) -> list[int]:
    """Where each group of lines starts, the lines a jump lands on: a group is the largest container
    holding at most one cluster, the smallest container with more than one line.

    The smallest container alone cut a councillor in three (11 December 2026)."""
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
