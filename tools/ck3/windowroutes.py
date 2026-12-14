"""The routes of the window map, per window how it opens, and every window the gui files declare."""
import os
from typing import TypedDict

from product import paths
from product.disk import guifiles, guimap, guiparse

OUT = os.path.join(paths.REPORTS, 'windows.json')


class OnDisk(TypedDict):
    """A window as the gui files declare it (`windows_on_disk`)."""
    file: str
    shape: str
    console: bool


class Route(TypedDict, total=False):
    """One window of `reports\\windows.json`, or a click route that `windowopen.click_routes` builds
    from `reports\\openers.json`: what `windowopen.open_window` and `close_window` go by. Phase 0 writes
    the declaration, the shortcut and the console round; a click route carries the button, the view
    it opens when that view has no window name, and the window to open first with the key that
    opens it."""
    file: str | None
    shape: str
    console: bool
    shortcut: str | None
    created: bool | None
    drawn: bool
    message: str
    cleaned_up: bool | None
    nodes_added: int
    seconds: float
    reason: str
    click: bool
    button: str
    view: str
    first: tuple[str, str]
    event: str


class WindowMap(TypedDict):
    """`reports\\windows.json` as a whole."""
    measured: str
    exe: str
    windows: dict[str, Route]


def pressed(how: str) -> Route:
    """A route given by hand: a key, `button:<name>` for a button on the bare screen, or `event:<id>`
    for an event the console fires, tried once, since a second try fires a second event.

    On Ghur played `debug.1000` showed its title, 2805 characters and five options in the game's
    own window, where the window the console builds had captions only (27 October 2026)."""
    if how.startswith('button:'):
        return {'click': True, 'button': how[len('button:'):], 'drawn': True}
    if how.startswith('event:'):
        return {'event': how[len('event:'):]}
    return {'shortcut': how}


def windows_on_disk() -> dict[str, OnDisk]:
    """Every window the gui files declare (`guimap.windows`), with its virtual path and whether
    the console can build it: not inside a `types` block, where a window is only a template.

    On 1.20.1.1 the console built all six nested windows outside one, and found neither of the
    two inside one (21 October 2026)."""

    def name_of(entry: guiparse.Entry) -> str | None:
        return next((inner['value'] for inner in entry['body'] or [] if inner['key'] == 'name'), None)

    rows = guifiles.files()
    table, _ = guifiles.type_table(rows)
    known = guimap.windows(rows, table)
    root = guifiles.root_finder(table)

    def is_window(entry: guiparse.Entry) -> bool:
        return bool(entry['body']) and root(entry['key']) == 'window'

    def outside_types(entries: list[guiparse.Entry], into: set[str | None]) -> None:
        for entry in entries:
            if entry['key'] == 'types' or not entry['body']:
                continue
            if is_window(entry):
                into.add(name_of(entry))
            outside_types(entry['body'], into)

    top_level: set[str | None] = set()
    reachable: set[str | None] = set()
    for _, _, full in rows:
        entries = guiparse.read(full)
        top_level.update(name_of(entry) for entry in entries if is_window(entry))
        outside_types(entries, reachable)
    out: dict[str, OnDisk] = {}
    for name, (virtual, _entry) in known.items():
        shape = ('top level' if name in top_level else
                 'nested window block' if name in reachable else
                 'type definition')
        out[name] = {'file': virtual, 'shape': shape, 'console': name in reachable}
    return out
