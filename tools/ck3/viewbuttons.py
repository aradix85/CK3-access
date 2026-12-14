"""The buttons that open a window, read off the gui files: an onclick that only opens a view, or
a shortcut named after a window.
"""
import json
import os
import pathlib
import re
from typing import NotRequired, TypedDict

from product import paths
from product.disk import guifiles, guiparse
from tools.ck3 import windowroutes

OUT = os.path.join(paths.REPORTS, 'openers.json')
ONLY_A_VIEW = re.compile(r"^\[\s*(?:Open|Toggle)GameView(?:Data)?\s*\(\s*'([^']+)'[^\[\]]*\)\s*\]$")


class Button(TypedDict):
    """A widget that opens a window when pressed, as `buttons_on_disk` finds it, with what a round adds
    once it pressed it or why it was not pressed: one row of the openers report."""
    via: str
    target: str
    widget: str
    file: str
    under: NotRequired[bool]
    point: NotRequired[list[int]]
    box: NotRequired[list[int]]
    reason: NotRequired[str | None]
    opens: NotRequired[list[str] | None]
    found_in: NotRequired[str]
    state_returned: NotRequired[str]


class _Block(TypedDict):
    """A brace block on its way through `buttons_on_disk`."""
    name: str | None
    views: list[str | None]
    shortcut: str | None


def _opens(block: _Block, windows: set[str]) -> tuple[str, str] | None:
    """(how, window) when pressing this block opens a window, by its one onclick that only opens a view
    or by its shortcut naming a window, else None."""
    view = block['views'][0] if len(block['views']) == 1 else None
    if view:
        return 'onclick', view
    shortcut = block['shortcut']
    if shortcut is not None and shortcut in windows:
        return 'shortcut', shortcut
    return None


def buttons_on_disk() -> list[Button]:
    """Every widget that opens a window when pressed, by an onclick that only opens a view or a
    shortcut named after a window, the trigger bubbling up through `blockoverride` blocks to
    the name above it.

    Requiring the trigger in the named block itself lost all eight main tabs of `hud.gui`
    (25 August 2026)."""
    windows = set(json.loads(pathlib.Path(windowroutes.OUT).read_text(encoding='utf-8'))['windows'])
    found: dict[str, Button] = {}
    beneath: dict[str, Button] = {}
    for _layer, _virtual, path in guifiles.files():
        _settle({'key': None, 'arg': None, 'value': None, 'body': guiparse.read(path)},
                 os.path.basename(path), windows, found, beneath)
    for widget, row in beneath.items():
        found.setdefault(widget, row)
    return sorted(found.values(), key=lambda row: row['widget'])


def _settle(entry: guiparse.Entry, file: str, windows: set[str], found: dict[str, Button],
            beneath: dict[str, Button]) -> _Block:
    """One block, its children settled first: each child that opens a window becomes a row under its
    own name or its parent's, and a nameless `blockoverride` carrying a call hands it upwards."""
    block: _Block = {'name': None, 'views': [], 'shortcut': None}
    body = entry['body'] or []
    for item in body:
        if item['key'] == 'name':
            block['name'] = item['value']
        elif item['key'] == 'shortcut':
            block['shortcut'] = item['value']
        elif (item['key'] or '').lower() == 'onclick':
            only = ONLY_A_VIEW.match((item['value'] or '').strip())
            block['views'].append(only.group(1) if only else None)
    for item in body:
        if item['body'] is None:
            continue
        inner = _settle(item, file, windows, found, beneath)
        if item['key'] == 'blockoverride' and not inner['name'] and (inner['views'] or inner['shortcut']):
            block['views'] += inner['views']
            block['shortcut'] = block['shortcut'] or inner['shortcut']
            continue
        opens = _opens(inner, windows)
        if opens and inner['name']:
            found.setdefault(inner['name'], {'via': opens[0], 'target': opens[1],
                                             'widget': inner['name'], 'file': file})
        elif opens and block['name']:
            beneath.setdefault(block['name'], {'via': opens[0], 'target': opens[1],
                                               'widget': block['name'], 'file': file, 'under': True})
    return block
