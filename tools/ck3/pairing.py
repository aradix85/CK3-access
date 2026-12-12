"""Pairs the widget tree on disk with the widget tree the game actually built.

The gui files say *why* a widget shows what it shows; the harvested tree says *that* it is there
and what it currently reads. Neither half is worth much alone: a quarter of the harvested widgets
can be found back on disk by their name, and the rest carry a name that repeats, or none at all.
This pairs the two on structure instead - class and child order - so the name is free to be used
as a scorecard afterwards. Measured 27 August 2026 over six windows holding 6584 named live
widgets: 6477 of them come out on the right name, 98.4 per cent, without a name ever entering the
alignment. Seven land on a different name and the rest find no source at all.

Nothing here talks to the game. It reads `harvest\\` and the gui files, so it runs with the game
shut down, which is the whole point: this is the half of the sweep that needs no running game.
"""
import collections
import glob
import json
import os
import pathlib
import re
from typing import NotRequired, TypedDict

from tools import paths
from tools.ck3 import database, guimap, widgettree

# One widget as the harvest writes it (`harvest.widget_record`): addresses in hex, rectangles as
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
    """What this module reads of a harvested window: its widgets. The harvest writes much more."""
    tree: list[Harvested]


# A live widget with its source on disk, or None, and the data contexts it inherits.
Paired = tuple[guimap.Node | None, Harvested, tuple[str, ...]]

# The head of a data function call: `[Character.GetName]` names Character, `[GetPlayer]` names
# GetPlayer. Only the head is taken, because that is the object the text is about and the rest is
# the question asked of it.
FUNCTION = re.compile(r'\[([A-Za-z_][A-Za-z_0-9]*)')

# `@warning_icon!` is an icon the game draws in place of the token, so it is in the localization
# and never in the text. Sibling of `guimap.strip_style`, which does the same for `#weak ... #!`.
ICON = re.compile(r'@\w+!')

# Which gui type becomes which C++ class. Derived 27 August 2026, not copied from a wiki: over all
# 178 harvested windows, every name that occurs exactly once in the live tree and resolves to one
# inheritance root on disk was tallied - 7299 such names, 24 roots, and each root pointed at
# exactly one class with no exceptions. Everything absent from this table is a property block:
# `size`, `state`, `fontcolor`, `modify_texture` and the like never reach the tree in memory. Keyed
# by `str | None` because that is what `guimap.Root` gives back for a node without a type.
CLASS_OF: dict[str | None, str] = {
    'icon': 'Icon', 'game_button': 'PushButton', 'vbox': 'VBoxLayout',
    'textbox': 'Textbox', 'widget': 'Widget', 'hbox': 'HBoxLayout', 'window': 'Window',
    'scrollarea': 'ScrollArea', 'editbox': 'Editbox', 'fixedgridbox': 'FixedGridBox',
    'flowcontainer': 'FlowContainer', 'container': 'Container', 'scrollbar': 'ScrollBar',
    'button_group': 'ButtonGroup', 'checkbutton': 'CheckButton',
    'progressbar': 'ProgressBar', 'dropDown': 'Dropdown', 'margin_widget': 'MarginWidget',
    'dynamicgridbox': 'DynamicGridBox', 'cameracontrolwidget': 'CameraControl',
    'overlappingitembox': 'OverlappingItemBox', 'zoomarea': 'ZoomArea',
    'portrait_button': '.?AVCGuiPortraitButton'}


def widget_children(node: guimap.Node, root: guimap.Root) -> list[guimap.Node]:
    """The children of a node that can reach the live tree, in file order.

    A `tooltipwidget` is not followed: the engine builds a tooltip when the pointer arrives, so on
    disk it is there and in memory it never is. Leaving them in put 120109 nodes of council_window
    against 5892 live ones; taking them out leaves 23699, and the rest of that gap is property
    blocks. A block that is not a widget is still walked through, because a widget can sit inside
    one and then belongs at its parent's place.

    **Inside a scroll area the engine puts the scrollbar last, whatever the file says.** Measured
    30 August 2026 on the ledger: the file declares the scrollbar and then the content, the game
    built the content and then the scrollbar, and since this alignment runs on class and order the
    two rows could not both match. The content lost, so the whole list under it came out with no
    source - eleven category buttons of the ledger, the counties among them, and everything below
    them. Reordering here rather than in the alignment keeps the rule where the reason for it is.
    """
    out: list[guimap.Node] = []
    for child in node['children']:
        if child['type'] == 'tooltipwidget':
            continue
        if root(child['type']) in CLASS_OF:
            out.append(child)
        else:
            out += widget_children(child, root)
    if root(node['type']) == 'scrollarea' and len(out) > 1:
        out.sort(key=lambda child: root(child['type']) == 'scrollbar')
    return out


def item_templates(node: guimap.Node, root: guimap.Root) -> set[int]:
    """Which of `widget_children(node)` a data model repeats: the widgets written inside an `item`
    block, by their id.

    The treasury budget window writes a header row and, in `item`, a row per law group, both an
    hbox. On class and order alone repeating the header three times and repeating the item row
    three times cost the same, the header won, and six numbers landed on the header's keys
    (measured 11 December 2026). Only an item is built once per record, so its repeat is the
    cheaper one (`REPEAT` against `REPEAT_OTHER`).
    """
    out: set[int] = set()
    for child in node['children']:
        if child['type'] == 'tooltipwidget' or root(child['type']) in CLASS_OF:
            continue
        if child['type'] == 'item':
            out |= {id(inner) for inner in widget_children(child, root)}
        else:
            out |= item_templates(child, root)
    return out


PAIR, MISMATCH, REPEAT, REPEAT_OTHER, LIVE_ONLY, DISK_ONLY = 0.0, 3.0, 0.3, 0.4, 2.0, 1.0

# What wins when two moves cost the same. Spelled out, because leaving it to `min` means the
# alphabet of the internal labels decides it: renaming the moves into English moved 34 texts
# between the tallies before this was here, which is a difference no reader could have predicted
# from the code. A real correspondence goes first, a repeat before a gap, and a widget that the
# game did not build before one the files do not describe.
ORDER = {'pair': 0, 'repeat': 1, 'disk': 2, 'live': 3}


Row = list[tuple[guimap.Node | None, Harvested]]

RESTACK = '[PdxGuiWidget.StackTop]'


def restacks(node: guimap.Node) -> bool:
    """Does this widget put itself on top of its siblings when one of its states runs?"""
    return any(child['type'] == 'state' and any(value == RESTACK for _, value in child['attrs'])
               for child in node['children'])


def align_children(disk: list[guimap.Node], live: list[Harvested], root: guimap.Root,
                   items: frozenset[int] = frozenset()) -> Row:
    """The children of one widget aligned: in file order, or with a widget that restacks itself
    moved behind its siblings, whichever fits the live row better.

    **A widget that calls `PdxGuiWidget.StackTop` when it is shown moves to the end of its parent's
    children, and stays there.** The holding view of 1.21 declares its building window first and
    its content second; opened fresh the tree has them so, after a press on a district the window
    stands last, and it still does once the view was shut and opened again (measured 2 December
    2026 on Harold, five records). Aligned in file order the content then lost its source: 669 of
    1806 widgets landed on a disk block and none carried the call of a district button. Which
    order holds is only in the live row, so both are tried and file order wins a tie.
    """
    cost, out = align_row(disk, live, root, items)
    moved = True
    while moved:
        moved = False
        for child in [node for node in disk if restacks(node)]:
            behind = [node for node in disk if node is not child] + [child]
            again = align_row(behind, live, root, items)
            if again[0] < cost:
                disk, (cost, out), moved = behind, again, True
                break
    return out


def align_row(disk: list[guimap.Node], live: list[Harvested], root: guimap.Root,
              items: frozenset[int] = frozenset()) -> tuple[float, Row]:
    """Two rows of children laid against each other on class and order alone, with what it cost.

    Four moves, because the difference runs both ways. A widget can sit on disk and never be
    built - a branch behind a condition that is false right now. And one template row on disk can
    become as many live rows as there are records behind it, which is `REPEAT`: the same disk node
    takes another live node of the same class with it. Without that move every list in the game
    aligns one row deep and then slips for the rest of the window. A node of `items`, written
    inside an `item` block, repeats for less than any other (`item_templates`).

    Returns the pairs in order; a live node with no source on disk comes back paired with None,
    which is a finding rather than a gap - it says the game built something the files do not
    describe at that place.
    """
    n, m = len(disk), len(live)
    cost = [[0.0] * (m + 1) for _ in range(n + 1)]
    came: list[list[str | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        cost[i][0], came[i][0] = cost[i - 1][0] + DISK_ONLY, 'disk'
    for j in range(1, m + 1):
        cost[0][j], came[0][j] = cost[0][j - 1] + LIVE_ONLY, 'live'
    for i in range(1, n + 1):
        on_disk = CLASS_OF.get(root(disk[i - 1]['type']))
        for j in range(1, m + 1):
            same = on_disk == live[j - 1]['class']
            again = REPEAT if id(disk[i - 1]) in items else REPEAT_OTHER
            best = min((cost[i - 1][j - 1] + (PAIR if same else MISMATCH), ORDER['pair'], 'pair'),
                       (cost[i - 1][j] + DISK_ONLY, ORDER['disk'], 'disk'),
                       (cost[i][j - 1] + (again if same else LIVE_ONLY),
                        ORDER['repeat' if same else 'live'], 'repeat' if same else 'live'))
            cost[i][j], came[i][j] = best[0], best[2]
    out: Row = []
    i, j = n, m
    while i or j:
        step = came[i][j]
        if step == 'pair':
            out.append((disk[i - 1], live[j - 1]))
            i -= 1
            j -= 1
        elif step == 'repeat':
            out.append((disk[i - 1], live[j - 1]))
            j -= 1
        elif step == 'disk':
            i -= 1
        else:
            out.append((None, live[j - 1]))
            j -= 1
    return cost[n][m], list(reversed(out))


def live_tree(record: Record) -> tuple[dict[str, list[Harvested]], Harvested]:
    """The harvest is a flat list with an address and a parent address; this is it as a tree."""
    by_parent: collections.defaultdict[str, list[Harvested]] = collections.defaultdict(list)
    for widget in record['tree']:
        by_parent[widget['parent']].append(widget)
    for address in by_parent:
        by_parent[address].sort(key=lambda w: w['index'])
    return by_parent, min(record['tree'], key=lambda w: w['depth'])


def pairs(window: str, table: guimap.Table, local: guimap.LocalTable, known: guimap.Known,
          root: guimap.Root, record: Record | None = None,
          disk_tree: guimap.Node | None = None) -> list[Paired]:
    """Every live widget of one window with its source on disk, and the data context it inherits.

    The context rides along because a widget almost never names its own subject: the window says
    `datacontext = "[CharacterWindow.GetCharacter]"` and everything under it says
    `[Character.GetName]`. A text key read without that chain gives you a sentence and no idea who
    it is about.
    A live widget whose parent has no source on disk is still walked, and still counted, with no
    source of its own. Skipping it looks tidy and quietly shrinks the denominator: everything
    below an unmatched node vanished from the tally, so the share of texts whose origin is known
    was measured against a total that had already dropped the hard cases.

    `record` is normally read from the harvest, but a caller can hand one in that it built from the
    tree of the moment. That is what the chain needs: to press a button inside a window you have to
    align the window that is open right now, not the one that was harvested days ago.

    `disk_tree` is the same story for the other half. Expanding a window costs a second or two, and
    a caller that has already expanded it - to mark which widgets sit inside a repeated container,
    say - must hand that same tree in rather than let this build a second one: the nodes that come
    back are nodes of the tree that was used, so two trees means every lookup on the caller's side
    silently misses.
    """
    if record is None:
        record = json.loads(pathlib.Path(os.path.join(paths.HARVEST, window + '.json')).read_text(encoding='utf-8'))
    by_parent, top = live_tree(record)
    if disk_tree is None:
        disk_tree = guimap.window(window, table, local, known)

    out: list[Paired] = []
    work: list[Paired] = [(disk_tree, top, ())]
    while work:
        source, built, context = work.pop()
        if source is None:
            out.append((None, built, context))
            for child in by_parent.get(built['address'], []):
                work.append((None, child, context))
            continue
        # A widget met again inside itself is on disk an empty node naming the one it repeats
        # (`guimap.build`); the live tree says how many levels deep the game built it.
        source = source.get('repeats', source)
        here = context + guimap.contexts(source)
        out.append((source, built, here))
        children = by_parent.get(built['address'], [])
        folder = insertion_folders().get(guimap.attribute(source, 'name') or '')
        if folder:
            # What the engine put in by file name is paired by name; the rest is aligned as always.
            plugged = {c['address']: _plugin(folder, c['name'], table, local) for c in children}
            work += [(plugged[c['address']], c, here) for c in children if plugged[c['address']]]
            children = [c for c in children if not plugged[c['address']]]
        for child_source, child_built in align_children(widget_children(source, root), children, root,
                                                        frozenset(item_templates(source, root))):
            work.append((child_source, child_built, here))
    return out


_plugins: dict[tuple[str, str], guimap.Node | None] = {}
_insertions: dict[str, str] = {}


def insertion_folders() -> dict[str, str]:
    """Container -> the folder whose widgets the engine puts into it, each under its file's name:
    the open decision's own widget into `custom_widgets_container`, and into every container that
    common/activities names under `activity_window_widgets` or `activity_planner_widgets` the
    widgets of every activity type, one of each, in the load order of the activity files and after
    the container's own children (measured 22 October 2026 on the hunt and the planner: nine
    containers, 21 widgets, all in that order). Read once; the files do not change while it runs.
    """
    if not _insertions:
        _insertions[CUSTOM_WIDGETS] = guimap.DECISION_WIDGETS
        # The settings window: a widget per setting into the grid, and per setting of a group into
        # the grid of that group, all written in one file (`guimap.plugin_widget`).
        _insertions['settings'] = _insertions['grouping_gridbox'] = guimap.SETTING_WIDGETS
        # The map: an icon per province into the middle layer of `layer_window`, its name banner
        # with the barony's name among them, all written in one file (measured 12 December 2026
        # on Harold: the six names on the bare screen each in a `province_map_icon` there).
        _insertions['middle_layer'] = guimap.MAP_ICONS
        for _, _, full in database.files('activities/activity_types'):
            # Script, not gui: lists without `=` that the gui grammar refuses, so a plain match on
            # the two flat blocks, `widget = "container"` per line.
            text = pathlib.Path(full).read_text(encoding='utf-8-sig')
            for block in INSERTED.finditer(text):
                for _, container in re.findall(r'(\w+)\s*=\s*"?(\w+)"?', block.group(1)):
                    _insertions[container] = guimap.ACTIVITY_WIDGETS
    return _insertions


INSERTED = re.compile(r'activity_(?:window|planner)_widgets\s*=\s*\{([^}]*)\}')


CUSTOM_WIDGETS = 'custom_widgets_container'


def _plugin(folder: str, name: str | None, table: guimap.Table,
            local: guimap.LocalTable) -> guimap.Node | None:
    """The widget of that name in that folder on disk, or None when no file carries the name - which
    the tally then reports as a live widget the files do not describe, the same as anywhere else.
    Kept per name, because expanding means walking the file list, and a reader reads these windows
    often."""
    if not name:
        return None
    if (folder, name) not in _plugins:
        try:
            _plugins[folder, name] = guimap.plugin_widget(folder, name, table, local)
        except guimap.GuiError:
            _plugins[folder, name] = None
    return _plugins[folder, name]


def text_source(source: guimap.Node, localization: dict[str, str]) -> str:
    """What fills this widget: a key, a data function, both, a sentence written in the file, or a
    placeholder.

    **`raw_text` is the file writing the sentence itself**, with no key behind it
    (`guimap.written`). Until 22 October 2026 only `text` was read here, and 74 harvested texts came
    out as having no key on disk while the file spelled them out, such as the `+1` of further
    defenders in a war row of the ledger.

    `DEFAULT_TEXT` is its own answer and not a failure. It is what the gui file carries where the
    code sets the text at run time, so for those widgets the files positively cannot tell you what
    will be on screen - only a running game can. Counting them as ordinary keys made the agreement
    between key and screen look like 57 per cent.

    A localization value can also quote another key, written `$OTHER_KEY$`. That is a third thing
    again: the sentence is fixed but not here, so reading this file alone gives you the wrong words
    - `DIARCHY_WINDOW_HEADER` is `$game_concept_diarchy$` on disk and "Power Sharing" on screen.
    """
    key = guimap.written(source)
    if not key:
        return 'no key on disk'
    if key == guimap.attribute(source, 'raw_text') and key not in localization:
        return 'data function' if '[' in key else 'sentence in the file'
    if key == guimap.PLACEHOLDER:
        return 'placeholder, code fills it'
    if '[' in key:
        return 'data function'
    if key not in localization:
        return 'key not in localization'
    value = localization[key]
    if '[' in value:
        return 'data function through key'
    return 'key quoting another key' if '$' in value else 'plain key'


UNEXPLAINED = ('placeholder, code fills it', 'no key on disk', 'no source on disk')

# Digits plus the punctuation a number carries. Everything with a letter left over is a word,
# and a word says what it is; a bare number does not.
NUMBER_NOISE = set('+-.,%()/:kKmM ')


# The folders of the developers' tools: debug menus and watch windows, the node editor of the
# particle and texture editors, and the search of the gui tools.
DEVELOPER_FOLDERS = ('gui/debug/', 'gui/node_editor/', 'gui/particle_editor/', 'gui/applicationutils/')


def developer_window(name: str, path: str) -> bool:
    """Is this window the developers' own tooling rather than something a player opens?

    Counting rule: its gui file sits in one of `DEVELOPER_FOLDERS`, or its name carries the word
    debug. They are set apart because a leftover text in them needs no origin - nobody reads them.
    Until 24 October 2026 only `gui/debug/` counted, and the node editor went among the player
    windows (`tools.ck3.missing`).
    """
    return path.startswith(DEVELOPER_FOLDERS) or 'debug' in name


def bare_number(text: str) -> bool:
    """A text that is only a number. This is the case the origin question exists for: `150`
    with no word beside it, which cannot be read out as a sentence.
    """
    if not any(character.isdigit() for character in text):
        return False
    return not ''.join(character for character in text
                       if not character.isdigit() and character not in NUMBER_NOISE)


def unexplained(count: collections.Counter[str], kind: str, context: tuple[str, ...],
                built: Harvested, developer: bool, drawn: bool) -> None:
    """The texts the gui files do not predict, split the way the decision needed them.

    Four questions decide whether the missing origin costs anything: does the widget inherit a
    data context, so that it is at least known what the text is about; does it sit in a window a
    player ever opens; is it a bare number, which is the only shape that cannot be read out as it
    stands; and does the reading rule say it at all, in the state the harvest took. Measured
    1 September 2026 over the whole harvest; the last question since 22 October 2026, when 3 of
    the 403 bare numbers in player windows turned out to be drawn.
    """
    if kind not in UNEXPLAINED:
        return
    count['unexplained'] += 1
    if context:
        count['unexplained with data context'] += 1
    if developer:
        count['unexplained in developer windows'] += 1
        return
    count['unexplained in player windows'] += 1
    count['unexplained in player windows, drawn'] += drawn
    if bare_number(widgettree.strip_markup(built['text'] or '').strip()):
        count['unexplained bare number in player windows'] += 1
        count['unexplained bare number in player windows, drawn'] += drawn


REPORT = os.path.join(paths.PROJECT, 'reports', 'pairing.json')
# The key of the report under which each window keeps [on its own name, named] (`sweep`).
OWN_NAME = 'on their own name, per window'


def sweep() -> tuple[collections.Counter[str], collections.Counter[str], collections.Counter[str],
                     dict[str, list[int]]]:
    """Every harvested window paired, as one tally. About twenty seconds for 204 windows (measured
    4 October 2026).

    **The names score the alignment**, because they never enter it: a live widget with a name
    whose source on disk carries the same name was put in the right place. **Kept per window too,
    as [on its own name, named], because that is what a patch moves:** laid against the files of
    1.21 the harvest of 1.20 lost 7928 of 77059, and which windows lost them could not be said
    for want of the score per window before (24 November 2026). After the next patch, run this
    on the old harvest and compare with the report in git: a window the patch rebuilt drops.
    """
    from tools.ck3 import reading  # it imports this module
    table, local, known, root = guimap.tables()
    localization = guimap.localization()

    count: collections.Counter[str] = collections.Counter()
    functions: collections.Counter[str] = collections.Counter()
    unplaced: collections.Counter[str] = collections.Counter()
    own_name: dict[str, list[int]] = {}
    for record_path in sorted(glob.glob(os.path.join(paths.HARVEST, '*.json'))):
        window = os.path.basename(record_path)[:-5]
        record = json.loads(pathlib.Path(record_path).read_text(encoding='utf-8'))
        if not record.get('opened') or window not in known:
            continue
        count['windows'] += 1
        count['widgets in harvest'] += len(record['tree'])
        developer = developer_window(window, known[window][0])
        seen = 0
        scored = own_name[window] = [0, 0]
        rows_here = pairs(window, table, local, known, root, record)
        by_address = {built['address']: source for source, built, _ in rows_here}
        live = {built['address']: built for built in record['tree']}
        for source, built, context in rows_here:
            seen += 1
            if built['name']:
                count['named live widgets'] += 1
                scored[1] += 1
                if source is not None and guimap.attribute(source, 'name') == built['name']:
                    count['named live widgets on their own name'] += 1
                    scored[0] += 1
            if not built['text']:
                continue
            drawn = reading.on_screen(built, live, record['size'])
            count['texts'] += 1
            if source is None:
                # A button carries its caption itself and the engine hangs a text box under it to
                # draw it. That box is not in the file, so the alignment cannot pair it - but its
                # parent is paired and does carry the text. This is the widget above answering for
                # it, not a guess: the check below compares the caption with what was on screen.
                above = by_address.get(built['parent'])
                if above is not None and guimap.written(above):
                    count['caption of the widget above'] += 1
                    source = above
                else:
                    count['no source on disk'] += 1
                    unplaced[window] += 1
                    unexplained(count, 'no source on disk', context, built, developer, drawn)
                    continue
            count['paired'] += 1
            if context:
                count['with data context'] += 1
            kind = text_source(source, localization)
            count[kind] += 1
            unexplained(count, kind, context, built, developer, drawn)
            key = guimap.written(source)
            if kind == 'data function' and key is not None:
                for name in FUNCTION.findall(key):
                    functions[name] += 1
            if kind in ('plain key', 'sentence in the file') and key is not None:
                # The check that can fail: the sentence the file promises against what was on
                # screen. A sentence in the file is compared the same way, without the lookup.
                # White space is layout: a line break in the localization stands in memory as a
                # space (measured 22 October 2026, the checksum warning of the load window).
                shown = ' '.join(widgettree.strip_markup(built['text'] or '').split())
                sentence = localization[key] if kind == 'plain key' else key
                expected = ' '.join(ICON.sub('', guimap.strip_style(sentence)).split())
                count[f"{kind} {'agrees' if shown == expected else 'differs'}"] += 1
        if seen != len(record['tree']):
            raise AssertionError(f"{window}: the walk saw {int(seen)} of the {len(record['tree'])} harvested widgets - a share of "
                                 'texts is only worth anything against the whole tree')
    count['data functions together'] = (count['data function']
                                        + count['data function through key'])
    return count, functions, unplaced, own_name


def harvested_at() -> str:
    """When the newest record in the harvest was measured: which harvest a report drawn from it
    describes, written into the report so that `tools.check` can see a report outlive its harvest."""
    moments: list[str] = [record['measured'] for path in glob.glob(os.path.join(paths.HARVEST, '*.json'))
                          if 'measured' in (record := json.loads(pathlib.Path(path).read_text(encoding='utf-8')))]
    return max(moments)


def main() -> None:
    count, functions, unplaced, own_name = sweep()
    report: dict[str, str | int | dict[str, int] | dict[str, list[int]]] = dict(count)
    report['harvest'] = harvested_at()
    report['top functions'] = dict(functions.most_common(20))
    # Which windows the leftover texts sit in, per window. Without this the share that lands in
    # the developers' own windows - the reason for leaving the rest alone - is a number nobody can
    # recompute after the next round, and it quietly ages into a claim no one can check.
    report['no source on disk, per window'] = dict(unplaced.most_common())
    report[OWN_NAME] = own_name
    pathlib.Path(REPORT).write_text(json.dumps(report, indent=1, sort_keys=True), encoding='utf-8')
    width = max(len(k) for k in count)
    for key in sorted(count):
        print(f'{key!s:<{width}} {int(count[key]):6d}')
    print(f'\nwritten to {os.path.relpath(REPORT, paths.PROJECT)}')


if __name__ == '__main__':
    main()
