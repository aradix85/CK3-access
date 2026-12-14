"""The keys of the main screen: its drawn buttons with a shortcut, and the keys a window on top
shares with them.
"""

from product import (
    buttons,
    guimap,
    hotkeys,
    livewindow,
    onscreen,
    readerkeys,
    topwindow,
    widgettree,
)


def screen_buttons(game: livewindow.Game, nodes: widgettree.Nodes) -> dict[int, str]:
    """Button -> its shortcut, for the buttons of the main screen, those that hang in no named
    window.

    On Harold 79 of them were drawn on the bare screen, of the 2977 buttons with a shortcut in
    the tree (12 December 2026)."""
    named = hotkeys.names_for(nodes, widgettree.class_map(game.pid, {a: n[0] for a, n in nodes.items()}))
    found: dict[int, str] = {}
    for address, name in named.items():
        above = nodes[address][5]
        while above in nodes and not (nodes[above][0] in game.window_classes and nodes[above][6]):
            above = nodes[above][5]
        if above not in nodes:
            found[address] = name
    return found


# The keys of the main screen as they were last worked out, with the buttons that were drawn then.
_SCREEN_KEYS: list[tuple[frozenset[int], list[buttons.Keyed], topwindow.Ground]] = []


def main_screen_keys(game: livewindow.Game, tables: guimap.Tables) -> tuple[list[buttons.Keyed], topwindow.Ground]:
    """The keys of the game on the bare screen: every drawn button of the main screen with a
    shortcut, read beside the block of the gui files that describes its part, and the tree
    a hover or a click on one of them asks."""
    nodes = game.tree()
    named = screen_buttons(game, nodes)
    drawn = [address for address in named if address in onscreen.shown(nodes, list(named))]
    # Laying the parts beside their files took 4.4 seconds on Harold, the first time 11.7
    # (12 December 2026), so the answer is kept for as long as the same buttons are drawn.
    if _SCREEN_KEYS and _SCREEN_KEYS[0][0] == frozenset(drawn):
        return _SCREEN_KEYS[0][1], _SCREEN_KEYS[0][2]
    table, local, known, root = tables
    described = guimap.parts(known)
    within: dict[int, list[int]] = {}       # a part of the main screen -> its drawn buttons with a key
    for address in drawn:
        part, above = None, nodes[address][5]
        while above in nodes:
            if nodes[above][6] in described:
                part = above        # the highest one: a name further down may be another block's by chance
            above = nodes[above][5]
        if part is not None:
            within.setdefault(part, []).append(address)
    said: dict[str, buttons.Keyed] = {}
    for part in within:
        record, nodes, _, _ = livewindow.record(game, nodes[part][6], part, nodes)
        for entry in buttons.keyed_buttons(nodes[part][6], (table, local, described, root), record,
                                           onscreen.drawing_area()):
            held = named.get(int(entry['address'], 16), entry['address'])
            before = said.get(held)
            if before is None or (entry['count'], entry['named']) > (before['count'], before['named']):
                said[held] = entry
    loose = set(drawn) - {address for found in within.values() for address in found}
    for address in drawn:
        key = hotkeys.said([named[address]])
        if address in loose and key:
            said.setdefault(named[address], {'keys': key, 'count': 1, 'what': hotkeys.words(named[address]),
                                             'address': f'{address:x}', 'named': False})
    needed: set[int] = set()
    for entry in said.values():
        above = int(entry['address'], 16)
        while above in nodes:
            needed.add(above)
            above = nodes[above][5]
    ground = (nodes, onscreen.scales_for(needed), widgettree.class_map(game.pid, {a: nodes[a][0] for a in needed}))
    _SCREEN_KEYS[:] = [(frozenset(drawn), list(said.values()), ground)]
    return list(said.values()), ground


def shared_keys(mine: dict[str, str], screen: set[str]) -> dict[int, str]:
    """The keys a button of the window on top shares with a drawn button of the main screen, each
    with the button of the window, which goes first, a key of the reader's own excepted.

    In the activity planner Alt+T opened the culture window with both buttons drawn
    (12 December 2026, Saru)."""
    theirs = {hotkeys.pressed(name) for name in screen}
    found: dict[int, str] = {}
    for name, address in mine.items():
        key = hotkeys.pressed(name)
        if key is not None and key in theirs and key not in readerkeys.BOUND:
            found.setdefault(key, address)
    return found
