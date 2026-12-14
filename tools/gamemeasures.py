"""The measures of the claims about the game: its executable, gui files, databases, map and
shortcuts, and what the harvest holds unseen.
"""
import glob
import json
import os
import pathlib
import re

from product import paths
from tools import measures


def type_names_in_exe() -> int:
    from product.engine import memory
    return memory.type_name_count()


def widget_vtables() -> int:
    from product.engine import memory
    return len(memory.widget_vtables())


def gui_merged(with_mods: bool) -> int:
    """Gui files as the engine sees them: the three layers merged, mods on top."""
    from product.disk import guifiles
    return len(guifiles.files(with_mods=with_mods))


def gui_templates(scope: str) -> int:
    """Templates in the merged set, `global` for `type` and `template`, else `local_type` and
    `local_template`."""
    from product.disk import guifiles
    table, local = guifiles.type_table()
    return len(table if scope == 'global' else local)


def gui_windows() -> int:
    from product.disk import guimap
    return len(guimap.windows())


DLC_CHECK = re.compile(r"HasDlcFeature\(\s*'([^']+)'\s*\)")


def gui_dlc(what: str) -> int:
    """How the gui set gates content behind an expansion, over the merged files: `checks`, or the
    distinct features.

    No window block carries such a check, every one sits on a widget deeper down (1 October 2026,
    282 windows)."""
    from product.disk import guifiles
    found = set()
    total = 0
    for _, _, full in guifiles.files():
        for name in DLC_CHECK.findall(pathlib.Path(full).read_text(encoding='utf-8-sig', errors='replace')):
            found.add(name)
            total += 1
    return total if what == 'checks' else len(found)


def database_entries(kind: str, what: str) -> int:
    """Entries of one of the game's databases as the engine merges them, `keys`, or those
    `named` in the localization too."""
    from product.disk import database
    if what == 'keys':
        return len(database.entries(kind))
    return len(database.named(kind))


def cultures_numbered(save: str) -> int:
    """Cultures whose number in this save is their place in the file order, for a save named
    and never the newest.

    A save from before the mods dropped the claim of 463 to 244 (29 August 2026)."""
    from product.disk import database
    from tools.ck3 import savegame
    keys = [k for k, _, _ in database.entries('culture')]
    return sum(1 for n, key in database.culture_numbers(savegame.unpack(measures.expanded(save))).items()
               if n < len(keys) and keys[n] == key)


def unseen_texts(what: str) -> int:
    """Texts in the harvest that are in the tree but not on the screen: `texts` the text boxes with
    words, `all` those the reading rule skips (`widgets.on_screen`)."""
    from product.engine import widgettree
    from product.reading import widgets
    texts = unseen = 0
    for name in sorted(glob.glob(os.path.join(paths.HARVEST, '*.json'))):
        record = json.loads(pathlib.Path(name).read_text(encoding='utf-8'))
        if not record['opened']:
            continue            # a refusal record: a reason and no window, so nothing to read
        by_address = {node['address']: node for node in record['tree']}
        for node in record['tree']:
            if widgettree.strip_markup(node['text'] or '').strip():
                texts += 1
                unseen += not widgets.on_screen(node, by_address, record['size'])
    return {'texts': texts, 'all': unseen}[what]


def mod_windows(part: str) -> int:
    """Windows in the map whose gui file is not part of the game itself, which has to stay zero."""
    from product.disk import guifiles
    rows = json.loads(pathlib.Path(measures.expanded(part)).read_text(encoding='utf-8'))['windows']
    vanilla = {virtual for _, virtual, _ in guifiles.files(with_mods=False)}
    return sum(1 for row in rows.values() if row['file'] not in vanilla)


_MAP: dict[str, int] = {}


def map_layer(what: str) -> int:
    """A count of the static map layer, recomputed from the game files, all held after the first call."""
    from product.disk import mapdata, mapfiles
    if not _MAP:
        numbers = mapfiles.province_image()
        _MAP['pairs'] = len(mapfiles.touching(numbers))
        world = mapdata.Map()
        _MAP['provinces'] = len(world.centres)
        _MAP['counties'] = len(set(world.county_of.values()))
        _MAP['neighboured'] = len(world.neighbours)
        _MAP['titles'] = len(world.titles)
        _MAP['capitals'] = sum(1 for row in world.titles.values() if 'capital' in row)
        _MAP['placed'] = sum(1 for key in world.titles if world.county_for(key))
        _MAP['anchors'] = len(world.anchor_points)
        _MAP['metres_per_pixel'] = round(1000 * world.km_per_pixel)
    return _MAP[what]


def _shortcut_rows() -> list[tuple[str, str]]:
    """Every binding of `shortcuts.shortcuts` as (name, keys), read here and not through the window
    map, since a check that uses the code it checks measures itself."""
    path = os.path.join(paths.require('GAME'), 'game', 'gui', 'shortcuts.shortcuts')
    text = pathlib.Path(path).read_text(encoding='utf-8-sig', errors='replace')
    return re.findall(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*"([^"]*)"', text, re.MULTILINE)


def shortcuts(what: str) -> int:
    """How many key bindings the game defines, by kind: all, named, unbound, plain, or with a
    modifier.

    The documents once said nine shortcuts, the number tried; the file bound 909 on 1.19.0.6."""
    rows = _shortcut_rows()
    named = [(n, k) for n, k in rows if not n.startswith('_')]
    # A binding with an empty key string is declared and bound to nothing - `event_option_14`,
    # `menu_14`, `sub_tab_14`, `tab_14`. Counting those among the keys we could press was wrong
    # here on 1 September 2026 and the sweep found it: 119 became 115 the moment a key was needed.
    bound = [(n, k) for n, k in named if k.strip()]
    plain = [(n, k) for n, k in bound if not re.search(r'alt|ctrl|shift', k, re.IGNORECASE)]
    if what == 'bindings':
        return len(rows)
    if what == 'named':
        return len(named)
    if what == 'unbound':
        return len(named) - len(bound)
    if what == 'plain':
        return len(plain)
    if what == 'modified':
        return len(bound) - len(plain)
    raise KeyError(f'no such shortcut count: {what!r}')


def shortcut_words(what: str) -> int:
    """How far a shortcut can be given a meaning from disk: the bindings a widget declares, those a
    computed name reaches, those nowhere, and those whose text or tooltip is localized.

    Reading only the first `shortcut` line of a block gave 173 where 192 are declared
    (2 October 2026)."""
    from product.disk import gamewords, guifiles, guiparse
    bindings = {n for n, _ in _shortcut_rows() if not n.startswith('_')}

    def value_of(body: list[guiparse.Entry], key: str) -> str | None:
        for child in body:
            if child['key'] == key:
                return child['value']
        return None

    found: dict[str, list[tuple[str | None, str | None]]] = {}

    for _, _, full in guifiles.files():
        for node in guiparse.walk(guiparse.read(full)):
            body = node['body'] or []
            for child in body:
                value = child['value']
                if child['key'] == 'shortcut' and value:
                    found.setdefault(value, []).append((value_of(body, 'text'), value_of(body, 'tooltip')))
    declared = bindings & set(found)
    if what == 'declared':
        return len(declared)
    # A computed name - [Concatenate('tab_', ...)], [Select_CString(..., 'tab_3', 'tab_2')] - covers
    # a binding that one of its quoted pieces names outright, or as a prefix with only digits after.
    pieces = {piece for value in found if value.startswith('[')
              for piece in re.findall(r"'([A-Za-z_][A-Za-z0-9_]*)'", value)}
    computed = {n for n in bindings - declared
                if any(n == p or (n.startswith(p) and n[len(p):].isdigit()) for p in pieces)}
    if what == 'computed':
        return len(computed)
    if what == 'nowhere':
        return len(bindings - declared - computed)
    words = gamewords.localization()
    worded = {n for n in declared
              if any((k or '').strip('"') in words for pair in found[n] for k in pair)}
    if what == 'worded':
        return len(worded)
    raise KeyError(f'no such shortcut word count: {what!r}')
