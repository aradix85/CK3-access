"""Pairs the widget tree on disk with the widget tree the game built, window by window, with the
data context each widget inherits, and with the widgets the engine puts in by file name.

Nothing here talks to the game: it reads a harvest record or a tree handed in, and the gui files.
"""
import collections
import json
import os
import pathlib
import re

from product import paths
from product.disk import database, guibuild, guifiles, guimap, guiparse
from product.engine import recorded
from product.reading.alignment import align_children, item_templates, widget_children

# A live widget with its source on disk, or None, and the data contexts it inherits.
Paired = tuple[guibuild.Node | None, recorded.Harvested, tuple[str, ...]]


def live_tree(record: recorded.Record) -> tuple[dict[str, list[recorded.Harvested]], recorded.Harvested]:
    """The harvest is a flat list with an address and a parent address; this is it as a tree."""
    by_parent: collections.defaultdict[str, list[recorded.Harvested]] = collections.defaultdict(list)
    for widget in record['tree']:
        by_parent[widget['parent']].append(widget)
    for address in by_parent:
        by_parent[address].sort(key=lambda w: w['index'])
    return by_parent, min(record['tree'], key=lambda w: w['depth'])


def pairs(window: str, table: guifiles.Table, local: guifiles.LocalTable, known: guimap.Known,
          root: guifiles.Root, record: recorded.Record | None = None,
          disk_tree: guibuild.Node | None = None) -> list[Paired]:
    """Every live widget of one window with its source on disk, or None, and the data context it
    inherits, walking on below a widget without a source so that the total stays whole.

    `record` defaults to the harvest and `disk_tree` to a fresh expansion; a caller hands in the
    tree of the moment, or the expansion it holds, since the nodes that come back are those of the
    tree used."""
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
        # (`guibuild.build`); the live tree says how many levels deep the game built it.
        source = source.get('repeats', source)
        here = context + guibuild.contexts(source)
        out.append((source, built, here))
        children = by_parent.get(built['address'], [])
        folder = insertion_folders().get(guibuild.attribute(source, 'name') or '')
        if folder:
            # What the engine put in by file name is paired by name; the rest is aligned as always.
            plugged = {c['address']: _plugin(folder, c['name'], table, local) for c in children}
            work += [(plugged[c['address']], c, here) for c in children if plugged[c['address']]]
            children = [c for c in children if not plugged[c['address']]]
        for child_source, child_built in align_children(widget_children(source, root), children, root,
                                                        frozenset(item_templates(source, root))):
            work.append((child_source, child_built, here))
    return out


_plugins: dict[tuple[str, str], guibuild.Node | None] = {}
_insertions: dict[str, str] = {}


def insertion_folders() -> dict[str, str]:
    """Container -> the folder whose widgets the engine puts into it under their file's name: the
    open decision's widget, the settings, the map icons, and a widget of every activity type into
    each container common/activities names; read once.

    The activity widgets stood after the container's own children in the load order of their files,
    nine containers and 21 widgets on the hunt and the planner (22 October 2026)."""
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


def _plugin(folder: str, name: str | None, table: guifiles.Table,
            local: guifiles.LocalTable) -> guibuild.Node | None:
    """The widget of that name in that folder on disk, kept per name, or None when no file carries
    the name, which counts as a live widget the files do not describe."""
    if not name:
        return None
    if (folder, name) not in _plugins:
        try:
            _plugins[folder, name] = guimap.plugin_widget(folder, name, table, local)
        except guiparse.GuiError:
            _plugins[folder, name] = None
    return _plugins[folder, name]
