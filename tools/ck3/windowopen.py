"""Opening a window along its route, a key, a click, an event or the console, and shutting it
until the state before it is back.
"""
import time

from product.disk import guimap
from product.engine import channel, geometry, onscreen, widgettree
from tools.ck3 import (
    buttonpress,
    chaingoals,
    gamecontrol,
    harvestrecord,
    quit_game,
    shortcutround,
    windowroutes,
)

OPEN_TRIES = 3


def click_routes(windows: dict[str, windowroutes.Route]) -> dict[str, windowroutes.Route]:
    """Window -> the button that opens it, from the openers report, with the window it sits in
    opened first by its shortcut.

    Through the console a window showed 7.4 text boxes, through a key 23.7 (26 August 2026)."""
    out: dict[str, windowroutes.Route] = {}
    for row in harvestrecord.measured_buttons():
        for name in row.get('opens') or ():
            if name in out:
                continue
            route: windowroutes.Route = {'click': True, 'button': row['widget'],
                                      'file': windows.get(name, {}).get('file'), 'drawn': True}
            if row['via'] == 'onclick' and row['target'] not in windows:
                route['view'] = row['target']
            if row['found_in'].startswith('in '):
                inside = row['found_in'][3:]
                key = (windows.get(inside) or {}).get('shortcut')
                if not key:
                    continue
                route['first'] = (inside, key)
            out[name] = route
    return out


def open_window(game: gamecontrol.Game, name: str, row: windowroutes.Route,
                baseline: set[str]) -> tuple[widgettree.Nodes | None, int]:
    """Opens one window along its route and proves it drawn by its flag, polling the window objects
    of its name for a key and the tree for the other routes.

    Polling the parked object of the name for `GUI.CreateWidget` reported `levy_view` failed
    while it stood open."""
    # Every window object carrying the name, because a parked copy of the same name never flips.
    # Measured 21 September 2026: C opens the character finder and its filter together, and
    # watching only the first object called `character_filter_window` saw nothing open.
    candidates: list[int] = []
    shortcut = row.get('shortcut')
    if shortcut:
        nodes = game.tree()
        candidates = [a for a, k in nodes.items() if k[6] == name and k[0] in game.window_classes]
    # Phase 0 already tried every window once. Where it saw nothing drawn, three attempts buy
    # nothing and cost a minute each, so those get one - which over a full round is the difference
    # between ten minutes and half an hour of proving the same negative.
    tries = OPEN_TRIES if row.get('drawn') else 1
    for attempt in range(1, tries + 1):
        if shortcut:
            shortcutround.press(shortcut)
            for _ in range(14):
                time.sleep(0.6)
                if onscreen.shown(nodes, candidates):
                    return game.tree(), attempt
        elif row.get('click'):
            # The parent window first, and only if it is not already standing: its shortcut is a
            # toggle, so sending it a second time shuts the very window the button sits in.
            first = row.get('first')
            if first:
                parent, key = first
                for _ in range(10):
                    _, _, drawn = game.state()
                    if parent in drawn:
                        break
                    shortcutround.press(key)
                    time.sleep(1.2)
                else:
                    continue
            # Clicked where the live tree puts the button now, never at the point stored in the
            # openers file: that point belongs to the resolution it was measured at (1600x900 until
            # 1 September 2026), and a posted click lands on whatever lies there today.
            nodes = game.tree()
            classes = widgettree.class_map(game.pid, {a: k[0] for a, k in nodes.items()})
            refused = quit_game.press(nodes, geometry.scales_for(list(nodes)), classes, row['button'])
            if refused:
                print(f'   {name}: {refused}')
                continue
            for _ in range(6):
                time.sleep(1.0)
                nodes, _, drawn = game.state()
                if name in drawn - baseline:
                    return nodes, attempt
        elif row.get('event'):
            # The console only fires it; the game shows it in its own window, with its data.
            game.command(f"event {row['event']}")
            game.set_console(False)
            for _ in range(10):
                time.sleep(1.0)
                nodes, _, drawn = game.state()
                if name in drawn - baseline:
                    return nodes, attempt
        else:
            game.command('GUI.CreateWidget {} {}'.format(row['file'], name))
            for _ in range(5):
                time.sleep(1.0)
                nodes, _, drawn = game.state()
                if name in drawn - baseline:
                    return nodes, attempt
    return None, tries


def close_window(game: gamecontrol.Game, row: windowroutes.Route, baseline: set[str]) -> bool:
    """Shuts it again until the state before it is back, a question of the game answered yes and
    an event answered (`answer_event`); False when it does not come back."""
    limit: int = 12
    shortcut = row.get('shortcut')
    for attempt in range(limit):
        # The shortcut once, and Escape after that. Pressing a toggle in every round reopens what
        # Escape just shut - with a key that opens two windows at once the loop never ends.
        if shortcut:
            if attempt == 0:
                shortcutround.press(shortcut)
        elif row.get('event'):
            if attempt == 0:
                answer_event(game, baseline)
        elif not row.get('click'):
            game.command('GUI.ClearWidgets')
        # The click route closes on Escape alone, at the foot of this loop, and that key is only
        # ever sent while something is still standing - with nothing open Escape opens the pause
        # menu, which is the state it was meant to clear.
        time.sleep(1.2)
        nodes, _, drawn = game.state()
        if drawn == baseline:
            return True
        if quit_game.QUESTION in drawn:
            classes = widgettree.class_map(game.pid, {a: k[0] for a, k in nodes.items()})
            if quit_game.press(nodes, geometry.scales_for(list(nodes)), classes, 'accept_button') is None:
                continue
        channel.ask('sendkey 27')
    return False


def answer_event(game: gamecontrol.Game, baseline: set[str]) -> None:
    """Presses the first option of every window standing that the baseline does not have, as a
    click would, since an event shuts only on an answer.

    The anonymous letter declares no shortcut on its option and stayed open on Shift+1
    (27 October 2026, Ghur played)."""
    tables = guimap.tables()
    for window in sorted(game.state()[2] - baseline):
        buttonpress.press_toward(game, window, chaingoals.Goal('call', 'EventOption.Select'), tables)
