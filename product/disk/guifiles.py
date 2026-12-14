"""The gui files as the engine loads them, in load order with the mods last, and the templates they define."""
import os
from collections.abc import Callable
from typing import TypedDict

from product import paths
from product.disk import guiparse

# One gui file: its layer, its virtual path, and where it sits on disk.
Row = tuple[str, str, str]


class Definition(TypedDict):
    """A template: what it inherits from, its own body, and where it is written."""
    parent: str | None
    body: list[guiparse.Entry]
    file: str
    layer: str


# Template name -> definition, global; (file, name) -> definition for `local_type` and
# `local_template`.
Table = dict[str | None, Definition]
LocalTable = dict[tuple[str, str | None], Definition]
# Type name -> the end of its inheritance chain, as `root_finder` builds it.
Root = Callable[[str | None], str | None]


def files(with_mods: bool = True) -> list[Row]:
    """Every gui file the engine has loaded, in load order with the mods last, as (layer, virtual path,
    disk path), a later file at a virtual path replacing the earlier whole.

    Sorting by path put a mod's redefinition of a template first, and two of its widget names
    vanished from 70 windows (26 August 2026)."""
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


def type_table(rows: list[Row] | None = None) -> tuple[Table, LocalTable]:
    """Every template the engine knows, `type` and `template` global and `local_type` and
    `local_template` within their file, a later layer winning.

    78 per cent of the widget names in the harvest come from shared definitions."""
    table: Table = {}
    local: LocalTable = {}
    for layer, virtual, full in (rows if rows is not None else files()):
        for entry in guiparse.walk(guiparse.read(full)):
            if entry['key'] in ('type', 'template'):
                table[entry['arg']] = {'parent': entry['value'], 'body': entry['body'] or [],
                                       'file': virtual, 'layer': layer}
            elif entry['key'] in ('local_type', 'local_template'):
                local[(virtual, entry['arg'])] = {'parent': entry['value'],
                                                  'body': entry['body'] or [],
                                                  'file': virtual, 'layer': layer}
    return table, local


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
