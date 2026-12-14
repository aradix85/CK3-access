"""Pressing in the running game: the widgets that reach a goal, the press itself, and the state
put back after it.
"""
import time

from product.disk import guimap
from product.engine import channel, click, geometry, onscreen, recorded, widgettree
from product.reading import livewindow, pairing
from tools.ck3 import chaingoals, clickmap, gamecontrol, viewbuttons
from tools.ck3.roundguard import FREE_MEMORY_FLOOR, free_memory, game_date

SETTLE = 1.8


def spots_for_goal(game: gamecontrol.Game, window: str, goal: chaingoals.Goal,
                   tables: guimap.Tables) -> tuple[list[clickmap.Spot], recorded.Record, set[str], widgettree.Nodes,
                                                          geometry.Scales, dict[int, str | None]]:
    """Every widget of an open window that the files say reaches `goal`, found by aligning the gui
    file with the live tree, with the record, the widgets that act and the tree a click asks."""
    record, nodes, scales, classes = livewindow.record(game, window)
    table, local, known, root = tables
    out: list[clickmap.Spot] = []
    acting: set[str] = set()
    for source, built, context in pairing.pairs(window, table, local, known, root, record=record):
        if source is not None and any(key == 'onclick' and value
                                      for key, value in source['attrs']):
            acting.add(built['address'])
        wanted, others = chaingoals.fires_for(source, goal, context)
        if not wanted:
            continue
        address = int(built['address'], 16)
        out.append({'address': address, 'rect': built['screen_rect'],
                    'class': built['class'], 'name': built['name'],
                    'fires': wanted, 'also_does': others,
                    'why_not': click.on_screen(address, nodes, scales, classes)})
    return out, record, acting, nodes, scales, classes


def reachable_spots(game: gamecontrol.Game, window: str, goal: chaingoals.Goal, tables: guimap.Tables,
                    showing: str | None = None) -> tuple[list[clickmap.Spot], list[tuple[clickmap.Spot, tuple[int, int]]], str]:
    """In `window`, open: every widget that reaches `goal`, those a click can reach with their
    point, and why none can; `showing` keeps those whose row shows a text, `group>text` the one
    alone in its group.

    Aligning the character window again for every portrait cost 7.5 seconds a try
    (29 October 2026, Ghur played)."""
    spots, record, acting, _, _, _ = spots_for_goal(game, window, goal, tables)
    if showing is not None:
        group, _, text = showing.rpartition('>')
        spots = [spot for spot in spots if clickmap.shows(record, spot['address'], text)]
        if group:
            candidates = {spot['address'] for spot in spots}
            spots = [spot for spot in spots if clickmap.grouped(record, spot['address'], group, candidates)]
    flags = onscreen.flags_for(spot['address'] for spot in spots)
    for spot in spots:
        if spot['why_not'] is None and flags[spot['address']] & onscreen.SWITCHED_OFF:
            spot['why_not'] = 'switched off by the game'
    buttons = clickmap.clickable_map(record, acting)
    reachable: list[tuple[clickmap.Spot, tuple[int, int]]] = []
    for spot in spots:
        if spot['why_not'] is not None:
            continue
        point = clickmap.reachable_point(buttons, spot['address'], spot['rect'])
        if point is not None:
            reachable.append((spot, point))
            continue
        x, y, w, h = spot['rect']
        top = clickmap.lands_on(buttons, (int(x + w / 2), int(y + h / 2)))
        spot['why_not'] = 'covered everywhere, at its middle by {}'.format(
            (top['name'] or top['class']) if top else 'nothing readable')
    why = 'nothing in {} can be pressed for it: {}'.format(
        window, ', '.join(sorted({s['why_not'] for s in spots if s['why_not']})) or 'no live widget carries the call')
    return spots, reachable, why


def press_spot(game: gamecontrol.Game, goal: chaingoals.Goal, spot: clickmap.Spot, point: tuple[int, int]) -> str | None:
    """Presses one widget `reachable_spots` gave, a named one at its middle through `click.press`, a
    nameless one and every right click at the point a click reaches; None, or why it refused.

    The offer and demand portraits of the hostage exchange share a name, and pressing by name
    opened the offer for both (23 October 2026, Harold)."""
    if goal.kind == 'right':
        channel.ask(f'rmouse {point[0]} {point[1]}')
    elif spot['name']:
        full = game.tree()
        return click.press(spot['address'], full, geometry.scales_for(list(full)),
                     widgettree.class_map(game.pid, {a: k[0] for a, k in full.items()}))
    else:
        channel.ask(f'mouse {point[0]} {point[1]}')
    return None


def press_toward(game: gamecontrol.Game, window: str, goal: chaingoals.Goal, tables: guimap.Tables,
                 showing: str | None = None) -> tuple[list[clickmap.Spot], clickmap.Spot | None, str | None]:
    """In `window`, open, presses the first widget that reaches `goal` and a click can reach, the
    first whose row shows `showing` when given; returns every widget that reaches it, the one
    pressed or None, and why nothing was."""
    spots, reachable, why = reachable_spots(game, window, goal, tables, showing)
    if not reachable:
        return spots, None, why
    spot, point = reachable[0]
    refused = press_spot(game, goal, spot, point)
    return (spots, None, refused) if refused else (spots, spot, None)


def trigger_spots(row: viewbuttons.Button, named: list[int], nodes: widgettree.Nodes) -> list[int]:
    """Where the click for this row could land: the widget itself, or for a trigger named one
    level up the nameless children of its namebearer."""
    if not row.get('under'):
        return named
    return [a for a in nodes if nodes[a][5] in named and not nodes[a][6]]


def back_to(game: gamecontrol.Game, target: set[str]) -> bool:
    """Shuts whatever opened until `target` is drawn again, with Escape only while more than it is drawn."""
    for _ in range(4):
        drawn = game.state()[2]
        if drawn <= target:
            return drawn == target
        channel.ask('sendkey 27')
        time.sleep(1.5)
    return game.state()[2] == target


def subtree_of(nodes: widgettree.Nodes, window: str) -> set[int]:
    """The addresses under the drawn window object of that name; a name with no object is a fault,
    since every window is built up front."""
    window_classes = click.window_classes()
    candidates = [a for a, k in nodes.items() if k[6] == window and k[0] in window_classes]
    if not candidates:
        raise SystemExit(f'no window object called {window} in the tree')
    root = onscreen.drawn_one(nodes, candidates, window)
    children: dict[int, list[int]] = {}
    for address, k in nodes.items():
        children.setdefault(k[5], []).append(address)
    seen: set[int] = set()
    stack = [root]
    while stack:
        address = stack.pop()
        seen.add(address)
        stack.extend(children.get(address, []))
    return seen


def try_button(game: gamecontrol.Game, row: viewbuttons.Button, address: int, nodes: widgettree.Nodes,
               scales: geometry.Scales, classes: dict[int, str | None], floor: set[str],
               date: str | None, number: int, total: int, where: str,
               fallback: set[str] | None = None) -> str:
    """Presses one button, records what opened, and puts the state back, a fall back to `fallback`
    accepted when Escape took the parent window with it; anything else stops the round."""
    row['reason'] = click.press(address, nodes, scales, classes)
    if row['reason'] is None:
        # Where it went, so a click that landed somewhere else shows in the result.
        x, y = geometry.screen_pos(nodes, address, scales)
        width, height = geometry.screen_size(nodes, address, scales)
        row['point'] = list(click.middle(address, nodes, scales))
        row['box'] = [round(x), round(y), round(width), round(height)]
    if row['reason'] is not None:
        row['opens'] = None
        return 'skipped'
    time.sleep(SETTLE)
    row['opens'] = sorted(game.state()[2] - floor)
    row['found_in'] = where
    landed = 'ok' if back_to(game, floor) else None
    if landed is None and fallback is not None and back_to(game, fallback):
        landed = 'fell back'
    row['state_returned'] = landed or 'stuck'
    print(f"{int(number):3d}/{int(total)} {row['widget']!s:<32} {row['target']!s:<24} {where!s:<18} opened {row['opens'] or 'nothing'}{'' if landed == 'ok' else '  (%s)' % (landed or 'STUCK')}")
    if landed is None:
        raise SystemExit('something stayed open after clicking {}; stopping, because every '
                         'measurement after this one would be contaminated'.format(row['widget']))
    if free_memory() < FREE_MEMORY_FLOOR:
        raise SystemExit(f'free memory {free_memory():.1f} GB is under the floor of {FREE_MEMORY_FLOOR:.1f} GB')
    if game_date(game.tree()) != date:
        raise SystemExit(f'the date moved from {date} to {game_date(game.tree())}: the clock is running')
    return landed
