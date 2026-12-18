"""The windows of the gui files: every window on disk, the named blocks the game builds under the
root, and either expanded into its widget tree.
"""

from product.disk import guibuild, guifiles, guiparse

# Window name -> the file it is written in, and its entry.
Known = dict[str, tuple[str, guiparse.Entry]]
# Everything a window is expanded with, as `tables` builds it once.
Tables = tuple[guifiles.Table, guifiles.LocalTable, Known, guifiles.Root]


def windows(rows: list[guifiles.Row] | None = None, table: guifiles.Table | None = None) -> Known:
    """Every window on disk as name -> (virtual path, its entry), in four shapes: a literal window at
    any depth, an instance of a window type, a type that names itself, and a name kept in a block.

    Forty windows were declared as a type that names itself, the search filter and the ledger's
    filter among them (20 September 2026)."""
    rows = rows if rows is not None else guifiles.files()
    if table is None:
        table, _ = guifiles.type_table(rows)
    root = guifiles.root_finder(table)
    out: Known = {}
    unnamed: dict[str | None, list[tuple[str, guiparse.Entry]]] = {}
    for _, virtual, full in rows:
        entries = guiparse.read(full)
        for entry in guiparse.walk(entries):
            if entry['key'] != 'window' or not entry['body']:
                continue
            name = None
            for inner in entry['body']:
                if inner['key'] == 'name':
                    name = inner['value']
                    break
            if name:
                out[name] = (virtual, entry)
        for entry in guiparse.walk(entries):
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


def parts(known: Known, table: guifiles.Table) -> Known:
    """Every named block at the top of a gui file that is no window, read once, among them the top bar,
    the bottom bar, the clock and the screens of the main menu, which the game builds under the root; a
    block that writes no name has the one of its type, as the toasts and the message feed.

    478 of them on 1.21.2, most of them tools of the developers."""
    global _PARTS
    if _PARTS is None:
        _PARTS = {}
        for _, virtual, full in guifiles.files():
            for entry in guiparse.read(full):
                if entry['body'] is None or entry['key'] in DEFINITIONS:
                    continue
                name = _own_name(entry['body'], 'blockoverride') or _type_name(entry['key'], table)
                if name and name not in known:
                    _PARTS[name] = (virtual, entry)
    return _PARTS


def _type_name(key: str | None, table: guifiles.Table) -> str | None:
    """The name a type gives what is built from it, its own or that of the type it inherits from."""
    seen: set[str | None] = set()
    while key in table and key not in seen:
        seen.add(key)
        name = _own_name(table[key]['body'], 'block')
        if name:
            return name
        key = table[key]['parent']
    return None


def _own_name(body: list[guiparse.Entry], block: str) -> str | None:
    """The name a window gives itself, in its body or in a block of it, `block` for a type and
    `blockoverride` for a use.

    1.21 keeps the names of the trade window's side windows in a block (21 November 2026)."""
    for inner in body:
        if inner['key'] == 'name' and inner['value']:
            return inner['value']
    for inner in body:
        if inner['key'] == block:
            for deeper in inner['body'] or []:
                if deeper['key'] == 'name' and deeper['value']:
                    return deeper['value']
    return None


def tables() -> Tables:
    """Everything a window is expanded with, built once, a few seconds over some six hundred files."""
    rows = guifiles.files()
    table, local = guifiles.type_table(rows)
    return table, local, windows(rows, table), guifiles.root_finder(table)


def window(name: str, table: guifiles.Table | None = None, local: guifiles.LocalTable | None = None,
           known: Known | None = None) -> guibuild.Node:
    """A window, or a named block the game builds under the root (`parts`), resolved into a widget
    tree, built under the key its block was written with; a file that does not fit the grammar raises
    GuiError.

    Built as a plain `window`, `scheme_failed_event` came out as two nodes against 283 live ones
    (30 August 2026)."""
    rows = None
    if table is None or local is None:
        rows = guifiles.files()
        table, local = guifiles.type_table(rows)
    if known is None:
        known = windows(rows if rows is not None else guifiles.files())
    if name not in known:
        known = parts(known, table)
    if name not in known:
        raise guiparse.GuiError(f'no window or block named {name!r} on disk')
    virtual, entry = known[name]
    return guibuild.build(entry['key'], entry['body'] or [], virtual, guibuild.Templates(table, local))


def window_attributes(name: str, tables: Tables) -> list[tuple[str | None, str | None]]:
    """The attributes of the window itself, inherited and mixed in as `window` expands it,
    without building what is inside it."""
    table, local, known, _root = tables
    virtual, entry = known[name]
    flat = guibuild.flattened(entry['key'], entry['body'] or [], virtual, guibuild.Templates(table, local), None)
    return [(inner['key'], inner['value']) for inner, _, _ in flat if inner['body'] is None]


DECISION_WIDGETS = 'gui/decision_view_widgets/'
ACTIVITY_WIDGETS = 'gui/activity_window_widgets/'
SETTING_WIDGETS = 'gui/settings/settings.gui'
MAP_ICONS = 'gui/map_icon_layer.gui'
DEFINITIONS = ('types', 'template', 'local_template')


def plugin_widget(place: str, name: str, table: guifiles.Table, local: guifiles.LocalTable) -> guibuild.Node:
    """A widget the engine puts into a window by its name, from a folder with one file per widget or
    one file that holds them all, resolved like a window.

    The settings window went from 33 to 147 of its 153 named widgets on their own name
    (10 December 2026)."""
    rows = guifiles.files()
    wanted = place if place.endswith('.gui') else place + name.lower() + '.gui'
    found = [(virtual, full) for _, virtual, full in rows if virtual.replace('\\', '/').lower() == wanted]
    if not found:
        raise guiparse.GuiError(f'no widget {name!r} in {place}')
    virtual, full = found[-1]
    for entry in guiparse.read(full):
        if entry['body'] is not None and entry['key'] not in DEFINITIONS:
            node = guibuild.build(entry['key'], entry['body'], virtual, guibuild.Templates(table, local))
            if guibuild.attribute(node, 'name') == name:
                return node
    raise guiparse.GuiError(f'{virtual} has no block named {name!r}')
