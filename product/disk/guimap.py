"""Reads the meaning out of the gui files: which widget shows what.

The tree in memory says *that* a widget exists and what it currently says. These files say
*why*: which data function fills it, which localization key it carries, which tooltip hangs on
it. That is the half of the sweep that needs no running game.

Nothing here talks to the game. It reads the three gui layers the engine merges - `game\\gui`,
`clausewitz\\gui` and `jomini` - plus the gui files of the active mods, and answers questions
about them.

**Read every file as `utf-8-sig`.** Forty-one of them start with a byte order mark right before
the first line, and a plain `utf-8` read swallows that line without a word.
"""
import functools
import json
import os
import pathlib
import re
from collections.abc import Callable, Iterable, Iterator
from typing import NotRequired, TypedDict

from product import paths

# One token: its kind, its text, and the line it starts on.
Token = tuple[str, str, int]
# One gui file: its layer, its virtual path, and where it sits on disk.
Row = tuple[str, str, str]


class Entry(TypedDict):
    """One entry of a parsed file, in one of the four shapes `parse` describes."""
    key: str | None
    arg: str | None
    value: str | None
    body: 'list[Entry] | None'


class Definition(TypedDict):
    """A template: what it inherits from, its own body, and where it is written."""
    parent: str | None
    body: list[Entry]
    file: str
    layer: str


class Node(TypedDict):
    """A widget expanded: its attributes as (key, value), and its children built the same way.
    `repeats` stands on the empty node of a widget met again inside itself (`build`)."""
    type: str | None
    attrs: list[tuple[str | None, str | None]]
    children: 'list[Node]'
    repeats: 'NotRequired[Node]'


# Template name -> definition, global; (file, name) -> definition for `local_type` and
# `local_template`.
Table = dict[str | None, Definition]
LocalTable = dict[tuple[str, str | None], Definition]
# An entry with the file it is written in, which is where a local name in it is looked up.
Scoped = tuple[Entry, str]
# Slot -> the `blockoverride` that fills it.
Overrides = dict[str | None, Scoped]
# An entry with its file and the slots in force for it and for what is built under it.
Filled = tuple[Entry, str, Overrides]
# Window name -> the file it is written in, and its entry.
Known = dict[str, tuple[str, Entry]]
# Type name -> the end of its inheritance chain, as `root_finder` builds it.
Root = Callable[[str | None], str | None]
# Everything a window is expanded with, as `tables` builds it once.
Tables = tuple[Table, LocalTable, Known, Root]


class GuiError(Exception):
    """Raised where a file does not fit the grammar. Swallowed nowhere but in
    `pairing`, where a decision without a gui file of its own is counted as a live widget the files
    do not describe: a file this reader cannot read is a hole in the meaning of some window, and a
    hole that reports itself is worth more than a tree that quietly misses a branch."""


TOKEN = re.compile(r'''
      (?P<space>\s+)
    | (?P<comment>\#[^\n]*)
    | (?P<string>"(?:[^"\\]|\\.)*")
    | (?P<punct>[{}=])
    | (?P<word>[^\s{}="\#]+)
''', re.VERBOSE)


def tokens(text: str) -> list[Token]:
    """The file as a flat list of (kind, text, line). Comments and whitespace are dropped here so
    the parser never has to think about them, and a `#` inside a quoted string stays inside it -
    `default_format = "#medium"` is a value, not a comment, and reading it as one silently eats
    the rest of the line.

    The line number rides along because a parser that only says *what* it choked on leaves you
    grepping through a hundred thousand lines for the one that did it."""
    out: list[Token] = []
    at, line = 0, 1
    while at < len(text):
        found = TOKEN.match(text, at)
        # Every alternative of TOKEN is a named group, so a match always names its kind.
        if not found or found.lastgroup is None:
            raise GuiError(f'line {int(line)}: cannot read character {text[at]!r}')
        body = found.group()
        at = found.end()
        kind = found.lastgroup
        if kind not in ('space', 'comment'):
            out.append((kind, body[1:-1] if kind == 'string' else body, line))
        line += body.count('\n')
    return out


def _entry(key: str | None, arg: str | None = None, value: str | None = None,
           body: list[Entry] | None = None) -> Entry:
    return {'key': key, 'arg': arg, 'value': value, 'body': body}


def parse(text: str) -> list[Entry]:
    """A gui file as a list of entries. An entry is a key with at most one of a value and a body.

    Four shapes, because the grammar is not plain key-value:
        `key = value`            an attribute
        `key = { ... }`          a child - a widget, or a property group like `size`
        `type NAME = PARENT {}`  a template definition, `arg` holds NAME and `value` PARENT
        `block "NAME" { ... }`   a named slot, and `blockoverride` the thing that fills it
    A bare token inside a block, as in `size = { 0 310 }`, becomes an entry without a key.
    """
    found = tokens(text)
    at, out = _block(found, 0, out=[])
    if at != len(found):
        raise GuiError(f'stray {found[at][1]!r} after the last block')
    return out


def _block(found: list[Token], at: int, out: list[Entry]) -> tuple[int, list[Entry]]:
    """Entries until the matching `}` or the end of the file. Returns where it stopped."""
    while at < len(found):
        kind, body = found[at][0], found[at][1]
        if body == '}' and kind == 'punct':
            return at + 1, out
        at, entry = _one(found, at)
        out.append(entry)
    return at, out


def _want(found: list[Token], at: int, body: str) -> int:
    if at >= len(found) or found[at][1] != body:
        if at >= len(found):
            raise GuiError(f'expected {body!r} at the end of the file')
        raise GuiError(f'line {int(found[at][2])}: expected {body!r}, found {found[at][1]!r}')
    return at + 1


def _skip_equals(found: list[Token], at: int) -> int:
    """`block "x" {}` and `block = "x" {}` both occur, and so do both spellings of
    `blockoverride`. Measured 26 August 2026: eleven of the 563 files use the second form, and a
    reader that knows only the first stops dead on them."""
    return at + 1 if at < len(found) and found[at][1] == '=' and found[at][0] == 'punct' else at


def _body(found: list[Token], at: int) -> tuple[int, list[Entry]]:
    at = _want(found, at, '{')
    return _block(found, at, out=[])


def _one(found: list[Token], at: int) -> tuple[int, Entry]:
    """One entry, starting at `at`."""
    kind, word, line = found[at]
    at += 1
    if kind == 'punct':
        if word == '{':
            # An unnamed block inside a block. No gui file does this, but the game's script files
            # do - a list whose items are themselves blocks - and the same grammar reads both, so
            # refusing here would mean a second parser for the data folders.
            at, body = _block(found, at, out=[])
            return at, _entry(None, body=body)
        raise GuiError(f'line {int(line)}: a stray {word!r}')

    if word in ('block', 'blockoverride'):
        at = _skip_equals(found, at)
        name = found[at][1]
        at, body = _body(found, at + 1)
        return at, _entry(word, arg=name, body=body)

    if word == 'types':
        name = found[at][1]
        at, body = _body(found, at + 1)
        return at, _entry(word, arg=name, body=body)

    # `template = peasant_faction_leader_template` with no body is an attribute: a character
    # created in a script names the template it is made from (common/casus_belli_types, 1.21).
    if word in ('template', 'local_template'):
        at = _skip_equals(found, at)
        name = found[at][1]
        if at + 1 < len(found) and found[at + 1][:2] == ('punct', '{'):
            at, body = _body(found, at + 1)
            return at, _entry(word, arg=name, body=body)
        return at + 1, _entry(word, value=name)

    # `type = title_type_holy_order` is an attribute and no template: the landed titles carry it
    # since 1.21, and the map data is read with this grammar.
    if word in ('type', 'local_type') and found[at][:2] != ('punct', '='):
        name = found[at][1]
        at = _want(found, at + 1, '=')
        parent = found[at][1]
        at += 1
        if at < len(found) and found[at][1] == '{':
            at, body = _body(found, at)
            return at, _entry(word, arg=name, value=parent, body=body)
        return at, _entry(word, arg=name, value=parent)

    if at < len(found) and found[at][1] == '=' and found[at][0] == 'punct':
        at += 1
        if found[at][1] == '{' and found[at][0] == 'punct':
            at, body = _body(found, at)
            return at, _entry(word, body=body)
        return at + 1, _entry(word, value=found[at][1])

    if at < len(found) and found[at][1] == '{' and found[at][0] == 'punct':
        at, body = _body(found, at)
        return at, _entry(word, body=body)

    return at, _entry(None, value=word)


def files(with_mods: bool = True) -> list[Row]:
    """Every gui file the engine has loaded, **in load order**, as (layer, virtual path, disk path).

    The virtual path is what the console wants and what the layers share: `game/gui/hud.gui`,
    `clausewitz/gui/x.gui` and `jomini/gui/x.gui` all live under `gui/` as far as the engine is
    concerned. A file at a virtual path that already exists replaces it completely; that is
    exactly how Agami's mod fell apart, so the replacement is modelled rather than merged.

    **The order is the point and must not be sorted away.** Templates are global and the last
    definition wins, so a mod that redefines `portrait_status_icons_small` only shows up if its
    file comes after the game's. Sorting this list by path put the mod's `00_...gui` first and
    the redefinition vanished - measured 26 August 2026 against the harvest, where two widget
    names of the Historical Figure mod were missing from 70 windows.
    """
    game = paths.require('GAME')
    layers = [('clausewitz', os.path.join(game, 'clausewitz')),
              ('jomini', os.path.join(game, 'jomini')),
              ('game', os.path.join(game, 'game'))]
    if with_mods:
        layers += [('mod', folder) for folder in paths.mod_folders()]
    found: list[Row] = []
    for layer, base in layers:
        for root, _, names in os.walk(base):
            for name in sorted(names):
                if not name.endswith('.gui'):
                    continue
                full = os.path.join(root, name)
                virtual = os.path.relpath(full, base).replace(os.sep, '/')
                found.append((layer, virtual, full))
    return last_wins(found)


def last_wins(found: list[Row]) -> list[Row]:
    """Of the files at one virtual path, the last in load order, which replaces the rest whole."""
    out: list[Row] = []
    seen: set[str] = set()
    for row in reversed(found):
        if row[1] not in seen:
            seen.add(row[1])
            out.append(row)
    return list(reversed(out))


def read(path: str) -> list[Entry]:
    return parse(pathlib.Path(path).read_text(encoding='utf-8-sig', errors='replace'))


MAX_DEPTH = 60


def walk(nodes: list[Entry]) -> Iterator[Entry]:
    """Every entry in a parsed file, at any depth."""
    for entry in nodes:
        yield entry
        if entry['body']:
            yield from walk(entry['body'])


def type_table(rows: list[Row] | None = None) -> tuple[Table, LocalTable]:
    """Every template the engine knows, as name -> definition.

    Three keywords, and the difference is reach. `type` and `template` are global: a window in one
    file uses one that is defined in another, and 78 per cent of the widget names in the harvest
    come from such shared definitions. The common ones - `tooltip_es`, `Font_Size_Small` - sit in
    the preload folder and are pulled in tens of thousands of times, so treating `template` as
    file-local leaves the reader blind to most of what a widget inherits. Only `local_type` holds
    inside its own file, which is what its name says, and so does `local_template`.

    Later layers win, which is why `files()` hands them over in the order the engine loads them.
    """
    table: Table = {}
    local: LocalTable = {}
    for layer, virtual, full in (rows if rows is not None else files()):
        for entry in walk(read(full)):
            if entry['key'] in ('type', 'template'):
                table[entry['arg']] = {'parent': entry['value'], 'body': entry['body'] or [],
                                       'file': virtual, 'layer': layer}
            elif entry['key'] in ('local_type', 'local_template'):
                local[(virtual, entry['arg'])] = {'parent': entry['value'],
                                                  'body': entry['body'] or [],
                                                  'file': virtual, 'layer': layer}
    return table, local


class Templates:
    """The template tables. A local name is looked up in the file of the entry that uses it, and
    that is not the window's file when the entry came in through a template written elsewhere:
    measured 21 October 2026 on 1.20.1.2, `era_innov_blockers` is local to cooltip.gui and used
    there, by tooltips that three windows in other files pull in."""

    def __init__(self, table: Table, local: LocalTable) -> None:
        self.table, self.local = table, local

    def look_up(self, name: str, scope: str) -> Definition | None:
        return self.local.get((scope, name)) or self.table.get(name)

    def inherited(self, name: str | None, scope: str) -> list[Scoped]:
        """The bodies of the inheritance chain, the base first, each entry with its own file.

        `type textbox = textbox` is how the engine's own widgets get their defaults, so a type
        whose parent is itself is where the chain ends and the C++ begins."""
        bodies: list[list[Scoped]] = []
        while name:
            found = self.look_up(name, scope)
            if found is None:
                break
            bodies.append([(entry, found['file']) for entry in _using_first(found['body'])])
            if found['parent'] == name:
                break
            if len(bodies) > MAX_DEPTH:
                raise GuiError(f'{scope}: the inheritance of {name!r} goes round')
            name, scope = found['parent'], found['file']
        return [scoped for body in reversed(bodies) for scoped in body]


def _using_first(body: list[Entry]) -> list[Entry]:
    """The entries of one body with its `using` lines in front, the rest in file order.

    **What a template brings stands before what the body writes itself, wherever the `using` line
    is written.** The herd leaderboard writes a label and then `using = VisibleArmyComposition`,
    which brings an icon, the number and a second icon; the game built icon, number, icon, label,
    in all eight rows, and in file order the number landed on the label's key (measured
    11 December 2026 on the harvest). Per body - a type's, an instance's, a template's, the
    content of a slot - and not across them: with every template of a widget in front of
    everything it inherits, one window lost four names.
    """
    return [entry for entry in body if entry['key'] == 'using'] + [entry for entry in body if entry['key'] != 'using']


def _inline_using(nodes: list[Scoped], templates: Templates, depth: int = 0) -> list[Scoped]:
    """`using = X` drops the body of template X in at that spot, each entry keeping its file.

    Only its own body, not the bodies of its ancestors: `using = Font_Size_Small` inside a button
    is meant to add a font size, not to make the button inherit whatever textbox happens to
    default to. The caller has put the `using` lines of a body in front (`_using_first`)."""
    out: list[Scoped] = []
    for entry, scope in nodes:
        name = entry['value']
        if entry['key'] != 'using' or not name:
            out.append((entry, scope))
            continue
        found = templates.look_up(name, scope)
        if found is None:
            raise GuiError(f'{scope}: using = {name}, and no template has that name')
        if depth >= MAX_DEPTH:
            raise GuiError(f'{scope}: using = {name} nests deeper than {MAX_DEPTH}')
        out += _inline_using([(inner, found['file']) for inner in _using_first(found['body'])], templates,
                             depth + 1)
    return out


def _fill_blocks(nodes: list[Scoped], overrides: Overrides, templates: Templates,
                 seen: frozenset[str | None] = frozenset()) -> list[Filled]:
    """Named slots take the content that was written for them, or their own default; each entry
    comes back with the slots in force for it.

    `seen` holds the slots being filled right now. Content written for a slot can declare a slot
    of the same name again, and then filling it means filling it forever - measured on 39 of the
    196 windows, which ran Python out of stack before anything said why. The engine fills it once,
    so the repeat is left out.

    **A `blockoverride` written inside the content of a slot is in force for that content, and
    for nothing beside it.** The marriage window fills `container_implementation` of its character
    list with a grid and, next to the grid, a `blockoverride "bottom_middle_box"` for the rows of
    that grid: the game builds the alliances there, and until 10 December 2026 the rows kept their
    default box on disk, because only the overrides a widget wrote itself counted. The event
    window sets the limit: its portrait fills `coa` with status icons and a `blockoverride
    "dead_icon" {}`, and the game still builds the dead icon in the portrait's own status row,
    which stands outside that content (three in the harvested event window).
    """
    out: list[Filled] = []
    for entry, scope in nodes:
        if entry['key'] == 'blockoverride':
            continue
        if entry['key'] != 'block':
            out.append((entry, scope, overrides))
            continue
        if entry['arg'] in seen:
            continue
        source, where = overrides.get(entry['arg'], (entry, scope))
        content = _inline_using([(inner, where) for inner in _using_first(source['body'] or [])], templates)
        brought: Overrides = {inner['arg']: (inner, at) for inner, at in content
                              if inner['key'] == 'blockoverride'}
        out += _fill_blocks(content, {**overrides, **brought} if brought else overrides, templates,
                            seen | {entry['arg']})
    return out


def _flattened(key: str | None, body: list[Entry], scope: str, templates: Templates,
               overrides: Overrides | None) -> list[Filled]:
    """The entries of one widget after inheritance, `using` and slots, each with the slots in
    force for it: the ones from above, then the ones this widget writes itself."""
    nodes = _inline_using(templates.inherited(key, scope) + [(entry, scope) for entry in _using_first(body)],
                          templates)
    effective: Overrides = dict(overrides or {})
    for entry, where in nodes:
        if entry['key'] == 'blockoverride':
            effective[entry['arg']] = (entry, where)
    return _fill_blocks(nodes, effective, templates)


def build(key: str | None, body: list[Entry], scope: str, templates: Templates,
          overrides: Overrides | None = None, depth: int = 0, in_tooltip: bool = False,
          above: tuple[tuple[Entry, Overrides], ...] = (), built: tuple[Node, ...] = ()) -> Node:
    """One widget, fully expanded: inherited defaults, mixed-in templates, slots filled.

    Every block becomes a node, including property groups like `size` and `state`. Nothing has to
    guess which keys are widgets and which are properties: a key that is not a template simply
    finds no defaults, and its own body is all there is. Guessing that list is how a reader starts
    quietly dropping the containers it did not recognise.

    **A tooltip inside a tooltip is not expanded, and that boundary is measured rather than
    chosen for tidiness.** The deepest paths in `character_window` run portrait button ->
    tooltipwidget -> coat of arms -> tooltipwidget -> coat of arms, without end: on screen the
    engine builds a tooltip only when the pointer arrives, so on disk the definition is allowed to
    be circular. Expanding it anyway turned one window into three and a half million nodes.

    **A widget met again inside itself, with the same slots filled, stays an empty node of its
    type**, because building it would repeat the same expansion without end. Measured 21 October
    2026 on 1.20.1.2, in two of 282 windows: `dynasty_tree_item` sits in an `item` marked
    `recursive = yes`, and `current_struggle_phase_progress` comes back through the slots of the
    phase banner. Cutting on the entry alone also cut finite nestings, a scroll box inside a
    scroll box among them, and cost `window_tgp_dynastic_cycle` 17 paired names; the pairing of
    the harvest stays the same with this rule. Past MAX_DEPTH is then a GuiError: the deepest
    window goes 46 levels down.

    **The empty node names the node it repeats**, under `repeats`: the widget above it that was
    built from the same entry with the same slots, which is what the game builds there again for
    as many levels as it has data. A walk over `children` stays finite; whoever follows the live
    tree down, as `pairing.pairs` does, steps from the empty node to the one it repeats.
    """
    if depth >= MAX_DEPTH:
        raise GuiError(f'{scope}: {key} lies deeper than {MAX_DEPTH} widgets')
    node: Node = {'type': key, 'attrs': [], 'children': []}
    # `above` ends at the entry this node was built from and `built` at the node, so the two run
    # in step from the end; `built` starts one earlier, at the window, which no entry stands for.
    built += (node,)
    for entry, where, effective in _flattened(key, body, scope, templates, overrides):
        if entry['body'] is None:
            node['attrs'].append((entry['key'], entry['value']))
        elif entry['key'] == 'tooltipwidget' and in_tooltip:
            continue
        else:
            again = [earlier for (met, slots), earlier in zip(reversed(above), reversed(built), strict=False)
                     if entry is met and _same(slots, effective)]
            node['children'].append(
                {'type': entry['key'], 'attrs': [], 'children': [], 'repeats': again[0]} if again
                else build(entry['key'], entry['body'], where, templates, effective, depth + 1,
                           in_tooltip or entry['key'] == 'tooltipwidget',
                           above + ((entry, effective),), built))
    return node


def _same(one: Overrides, other: Overrides) -> bool:
    """Do these slots take their content from the same `blockoverride` entries?"""
    return one.keys() == other.keys() and all(one[slot][0] is other[slot][0] for slot in one)


def attribute(node: Node, key: str) -> str | None:
    """The value of the last attribute with this key, or None when the widget has none.

    **The last, because an instance overrides what its type wrote first.** `window_character_filter
    = { name = "court_character_filter_window" }` inherits `name = "character_filter_window"` from
    its type, and the live tree carries the instance's name. Reading the first one cost 100 names
    their own source over the harvest of 218 windows, and hid the filter windows from the chain
    routes (measured 22 October 2026).
    """
    found = None
    for name, value in node['attrs']:
        if name == key:
            found = value
    return found


def contexts(node: Node) -> tuple[str, ...]:
    """Every data context this widget sets, in file order, the last one last.

    **All of them, not the last:** a widget can carry several, and each gives its children one
    more object. The candidate list of the marriage window sets
    `[MatchmakerInteractionWindow.GetCharacterList]` and then a filter of it; with only the last,
    its filter button did not match the context of `filter_window`, which it opens (measured
    24 October 2026 on Ghur played). Over every window on disk this adds that button and Faith
    Details in the faith window, and takes no toggle away.
    """
    return tuple(value for name, value in node['attrs'] if name == 'datacontext' and value)


def written(node: Node) -> str | None:
    """What the file puts in this widget as its text: `text`, a localization key, or else
    `raw_text`, a sentence written in the file itself.

    Counted 22 October 2026 over the merged files of 1.20.1.2: 7339 `text` against 1536 `raw_text`,
    and 2888 `tooltip` against 588 `raw_tooltip`. 18 of the `raw_text` are a bare localization key,
    and the one of those the harvest holds showed its sentence on screen, so a key is looked up
    there too (`pairing.text_source`).

    **Of the two, the one written last counts**, as with any attribute: a type writes
    `text = DEFAULT_TEXT` and its instance `raw_text` after it, and the screen shows the
    `raw_text`, 20 of 20 such texts in the harvest (10 December 2026), "1/2" under the district
    header of the holding view among them. No harvested text has a source with both a real key and
    a `raw_text`.
    """
    found = None
    for name, value in node['attrs']:
        if name in ('text', 'raw_text') and value:
            found = value
    return found


def windows(rows: list[Row] | None = None, table: Table | None = None) -> Known:
    """Every window on disk, as name -> (virtual path, its entry).

    The same list `reports\\windows.json` is built from, but with the body attached, so a caller
    can go straight from a window name to what it is made of.

    **Two shapes, and reading only the first missed a whole kind.** A literal `window = { name }`
    is counted wherever it sits, which is how `colorpicker_window` comes along from inside a type
    definition. But a window may also be declared through a type of its own that inherits from
    `window`, and Agami's mod laid bare on 29 August 2026 that the map had never seen those - among
    them event windows and the confirmation dialogs, which is the one thing a blind player cannot
    be left without. **Counted at any depth, and the live tree is why.** The rule here used to be
    top level only, reasoning that a window-derived type used inside another window is a part of
    it. The game disagrees: `window_character_filter = { name = "vassal_filter_window" }` sits
    inside the character window and comes out as its own window object with its own name.

    **A third shape, found 20 September 2026 and the reason the map was never complete.** A type
    can inherit from `window` and carry the name itself - `type window_character_filter = window {
    name = "character_filter_window" }` - and it may sit inside a `types` block, a level below
    where the shape above looks. Forty windows are declared that way, the search filter and the
    ledger's filter among them.

    **Stop enumerating shapes here.** This is the second time a shape nobody thought of was
    missing, and a window the map does not know cannot even refuse - it is absent from the count
    rather than reported. The closed test is `windowmap.unmapped`, which asks the running game:
    the engine builds every window up front, so the live tree is the whole list.
    """
    rows = rows if rows is not None else files()
    if table is None:
        table, _ = type_table(rows)
    root = root_finder(table)
    out: Known = {}
    unnamed: dict[str | None, list[tuple[str, Entry]]] = {}
    for _, virtual, full in rows:
        entries = read(full)
        for entry in walk(entries):
            if entry['key'] != 'window' or not entry['body']:
                continue
            name = None
            for inner in entry['body']:
                if inner['key'] == 'name':
                    name = inner['value']
                    break
            if name:
                out[name] = (virtual, entry)
        for entry in walk(entries):
            if entry['key'] == 'window' or entry['body'] is None:
                continue
            if root(entry['key']) != 'window':
                continue
            named = _own_name(entry['body'], 'blockoverride')
            if named:
                out.setdefault(named, (virtual, entry))
            else:
                unnamed.setdefault(entry['key'], []).append((virtual, entry))
    for type_name, found in table.items():
        if root(found['parent']) != 'window':
            continue
        named = _own_name(found['body'], 'block')
        if named:
            # **The one place the type is used carries its conditions**, `visible` above all:
            # `window_religion_sub_window = { visible = "[ReligionWindow.IsVisible]" }` in the
            # faith window, where the type says nothing (read 22 October 2026). Used in more
            # than one place, no one use speaks for the window. An instance with an empty
            # body: `build` takes the type's own body from the table, and handing it in as well
            # built these windows twice over (measured 21 October 2026:
            # character_filter_window 6138 nodes against 3070).
            uses = unnamed.get(type_name, [])
            out.setdefault(named, uses[0] if len(uses) == 1 else
                           (found['file'], {'key': type_name, 'arg': None,
                                            'value': found['parent'], 'body': []}))
    return out


_PARTS: Known | None = None


def parts(known: Known) -> Known:
    """Every named block at the top of a gui file that is no window, as name -> (virtual path,
    its entry), read once. The parts of the main screen are among them: the game builds the top
    bar, the bottom bar and the clock under the root as plain widgets (`ingame_topbar`,
    `bottom_bar` and `timeline_widget` in hud.gui), so no window describes them, and this is what
    lays the gui files beside them all the same. 468 of them on 1.21.1.1, most of them tools of
    the developers. A later file wins, as the engine has it."""
    global _PARTS
    if _PARTS is None:
        _PARTS = {}
        for _, virtual, full in files():
            for entry in read(full):
                if not entry['body'] or entry['key'] in DEFINITIONS:
                    continue
                name = _own_name(entry['body'], 'blockoverride')
                if name and name not in known:
                    _PARTS[name] = (virtual, entry)
    return _PARTS


def _own_name(body: list[Entry], block: str) -> str | None:
    """The name a window gives itself: written in its body, or else in a block of it.

    **A fourth shape, new in 1.21.** The trade window's two side windows keep their name in a
    block - `type trader_character_list_window = window { block "properties" { name = ... } }` -
    so that a second use can rename it with `blockoverride "properties"`, as the route planner
    does for `trader_planner_character_list_window`. The game built all three and the map knew
    none (`windowmap.unmapped`, 21 November 2026). A type looks in its `block`, a use in its
    `blockoverride`.
    """
    for inner in body:
        if inner['key'] == 'name' and inner['value']:
            return inner['value']
    for inner in body:
        if inner['key'] == block:
            for deeper in inner['body'] or []:
                if deeper['key'] == 'name' and deeper['value']:
                    return deeper['value']
    return None


def root_finder(table: Table) -> Root:
    """Type name -> the end of its inheritance chain, remembered, because the walk repeats itself
    tens of thousands of times over one window."""
    known: dict[str | None, str | None] = {}

    def root(name: str | None) -> str | None:
        if name not in known:
            seen: set[str] = set()
            walk = name
            while walk and walk not in seen:
                seen.add(walk)
                found = table.get(walk)
                if not found or found['parent'] == walk:
                    break
                walk = found['parent']
            known[name] = walk
        return known[name]
    return root


def tables() -> Tables:
    """Everything a window is expanded with, built once.

    Some six hundred files, a few seconds, and nothing in them changes while the game runs, so a
    caller that expands more than one window builds this once and hands it on. The templates are
    read once here and handed to `windows`, which would otherwise read them a second time.
    """
    rows = files()
    table, local = type_table(rows)
    return table, local, windows(rows, table), root_finder(table)


def window(name: str, table: Table | None = None, local: LocalTable | None = None,
           known: Known | None = None) -> Node:
    """A window resolved into a widget tree. A file that does not fit the grammar raises GuiError.

    **Build it under the key the block was written with, not under `window`.** A window declared
    through a type of its own inherits everything it is made of from that type, and building it as
    a plain `window` throws all of that away: measured 30 August 2026, `scheme_failed_event` came
    out as two nodes against 283 live ones, and every text in the 22 windows of that shape was left
    without a source. Under its own key it expands like any other.

    **The file list is only walked when it is needed.** It used to be fetched at the top whatever
    the caller handed in, and with the tables passed in that is dead work: measured 20 September
    2026, walking 4595 folders cost 0,76 of the 2,8 seconds a read of the character window took -
    on every single read.
    """
    rows = None
    if table is None or local is None:
        rows = files()
        table, local = type_table(rows)
    if known is None:
        known = windows(rows if rows is not None else files())
    if name not in known:
        raise GuiError(f'no window named {name!r} on disk')
    virtual, entry = known[name]
    return build(entry['key'], entry['body'] or [], virtual, Templates(table, local))


def window_attributes(name: str, tables: Tables) -> list[tuple[str | None, str | None]]:
    """The attributes of the window itself, inherited and mixed in the way `window` expands it,
    without building what is inside it: for a question asked of every window at once.

    **A window's own entry can be empty.** One declared as a type stands in `windows` as an empty
    instance of that type, and one written as an instance of a window type keeps the type's lines
    in the type: on 22 October 2026 that hid the `visible` rule of `ledger_filter_window` and of the
    filter windows from `chaingoals.goal_of`, and with it every chain route to them.
    """
    table, local, known, _root = tables
    virtual, entry = known[name]
    flat = _flattened(entry['key'], entry['body'] or [], virtual, Templates(table, local), None)
    return [(inner['key'], inner['value']) for inner, _, _ in flat if inner['body'] is None]


DECISION_WIDGETS = 'gui/decision_view_widgets/'
ACTIVITY_WIDGETS = 'gui/activity_window_widgets/'
SETTING_WIDGETS = 'gui/settings/settings.gui'
MAP_ICONS = 'gui/map_icon_layer.gui'
DEFINITIONS = ('types', 'template', 'local_template')


def plugin_widget(place: str, name: str, table: Table, local: LocalTable) -> Node:
    """A widget the engine puts into a window by its name, resolved like a window. `place` is a
    folder with one file per widget, or one file that holds them all.

    **The settings window is built from one file**, gui/settings/settings.gui: a bare instance of
    a type per kind of setting - a grouping, a title, a value with its scrollbar - and the engine
    puts one in for every setting it has; the `settings` grid is empty on disk. The name sits in
    the type, so the block is built before it is asked for its name (measured 10 December 2026:
    the harvested settings window went from 33 to 147 of its 153 named widgets on their own name).


    A decision can name a gui file of its own with `widget = { gui = "..." }` in common\\decisions,
    and the engine puts that file's widget into `custom_widgets_container` of the decision window;
    an activity type names widgets of `gui/activity_window_widgets` for containers of the activity
    window and the planner. Which ones depends on what is open, so the files of the window cannot
    say it and the live tree can: the child there carries the name of its file. Measured 1 October
    2026 on 1.20: 91 decision references to 15 files, and the top block of each file is a widget
    with exactly the file's name; the same for the activity widgets, 22 October 2026. The last file
    of that name in load order wins, as everywhere in the engine.
    """
    rows = files()
    wanted = place if place.endswith('.gui') else place + name.lower() + '.gui'
    found = [(virtual, full) for _, virtual, full in rows if virtual.replace('\\', '/').lower() == wanted]
    if not found:
        raise GuiError(f'no widget {name!r} in {place}')
    virtual, full = found[-1]
    for entry in read(full):
        if entry['body'] is not None and entry['key'] not in DEFINITIONS:
            node = build(entry['key'], entry['body'], virtual, Templates(table, local))
            if attribute(node, 'name') == name:
                return node
    raise GuiError(f'{virtual} has no block named {name!r}')


# A sentence runs from the first quote to the last one on its line, because it may hold quotes
# of its own (`"#EMP You failed too?!#!" yells ...`); what follows the last quote is a comment.
# Until 10 December 2026 the line had to end at that quote, which dropped every sentence with a
# comment behind it: 12526 lines of 1.21.1.1, 10618 of them in the folders `names` and
# `dynasties`, so `Ning_5BE7: "Níng" # 寧` was no key. No comment in those files holds a quote.
LOCALIZATION = re.compile(r'^\s*([^\s:#][^\s:]*):\s*\d*\s*"(.*)"[^"]*$')
# The game's own setting in pdx_settings.txt: `"language"={ version=0 value="l_english" }`.
LANGUAGE = re.compile(r'"language"\s*=\s*\{[^}]*?value\s*=\s*"l_(\w+)"')


def game_language() -> str:
    """The language the game shows, as its own setting names it in pdx_settings.txt, `l_spanish`
    for Spanish; where the file sets none, the default its launcher's settings layout gives, which
    is `l_english` on 1.21.1.1 (`launcher\\settings-layout.json`, the setting `language` with
    nine languages; read 13 December 2026). So a player who plays in another language hears the
    names, concepts and regions the reader looks up in that language too."""
    found = LANGUAGE.search(pathlib.Path(paths.require('SETTINGS')).read_text(encoding='utf-8-sig', errors='replace'))
    if found:
        return found.group(1)
    layout = json.loads(pathlib.Path(paths.require('GAME'), 'launcher', 'settings-layout.json').read_text(encoding='utf-8-sig'))
    default: str = next(setting['default'] for group in layout for setting in group.get('settings', [])
                        if setting.get('name') == 'language')
    return default.removeprefix('l_')


@functools.cache
def localization() -> dict[str, str]:
    """Key -> sentence, from the localization files of every layer the engine loads - `clausewitz`,
    `jomini`, the game - and of the active mods. **Read once a run**, over a thousand files and a
    second or more: the reader asked for it three times on the first opening of the map grid
    (13 December 2026), and the files do not change while a game runs. Nobody writes into it.

    This is the other half of the meaning: the gui file says which key a widget carries, and this
    says what that key reads as. A later layer that ships a key of the same name replaces it, so
    the layers come in the order of `files` and the mods last. The file writes a line break as
    `\\n`, and it comes out as one.

    **A file belongs to a language by the end of its name, `l_english.yml`, not by its folder**
    - without the underscore before it, because one event file of the game writes a space there
    and its 95 keys were in the table before. The game
    keeps its own under `localization\\english`, but jomini and clausewitz sort theirs by subject,
    and the game overrides those under `localization\\jomini`. Until 11 December 2026 only the
    folder `english` of the game was read, which left out the keys of the engine:
    `EFFECT_LIST_BULLET` among them, the bullet that 406 lines of the concept descriptions quote.
    **The language is the game's** (`game_language`); until 13 December 2026 it was English always.
    """
    language = game_language()
    game = paths.require('GAME')
    folders = [os.path.join(game, layer, 'localization') for layer in ('clausewitz', 'jomini', 'game')]
    folders += [os.path.join(folder, 'localization') for folder in paths.mod_folders()]
    out: dict[str, str] = {}
    for base in folders:
        for root, below, names in os.walk(base):
            below.sort()
            for name in sorted(names):
                if not name.endswith(f'l_{language}.yml'):
                    continue
                with open(os.path.join(root, name), encoding='utf-8-sig',
                                 errors='replace') as file:
                    out.update(keyed(file))
    return out


def keyed(lines: Iterable[str]) -> dict[str, str]:
    """Key -> sentence, from the lines of one localisation file; `\\n` comes out as a line break.
    The reader's own sentences are written the same way (`wording`)."""
    out: dict[str, str] = {}
    for line in lines:
        found = LOCALIZATION.match(line)
        if found:
            out[found.group(1)] = found.group(2).replace('\\n', '\n')
    return out


STYLE = re.compile(r'#[A-Za-z0-9_;:,]+\s|#!')
PLACEHOLDER = 'DEFAULT_TEXT'


def strip_style(text: str | None) -> str:
    """The style markup as it is written in the localization files: `#weak ... #!`.

    A different thing from `widgettree.strip_markup`, which strips the byte codes the game has
    already turned that into by the time the text sits in a widget. Comparing the two sides without
    this makes every styled sentence look like a mismatch.
    """
    return STYLE.sub('', text or '')
