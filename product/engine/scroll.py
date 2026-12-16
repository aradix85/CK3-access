"""Turns the wheel over a scroll area, as a player does, so that what lies outside its frame comes in.

One posted notch moves the area under the point sixty points, a run of them adds up, and only with
the game in front (measured 11 and 16 December 2026, Harold). A fixed grid builds its rows as they
come into view and uses the widgets of the ones that leave for them, so after a turn a widget may
show another row than before: `changed`.
"""
import time

from product.engine import channel, geometry, onscreen, widgettree

NOTCH = 60          # points one notch of the wheel moves a scroll area
WAIT = 1.0          # seconds a turn is given; forty notches over a list of 181 people took 0.3
STEP = 0.04
SPOTS = 8           # the wheel turns over one of the crossings of the frame cut in this many


def areas(nodes: widgettree.Nodes, address: int, classes: dict[int, str | None]) -> list[int]:
    """The scroll areas with a size above this widget, the nearest first."""
    found: list[int] = []
    walk = nodes[address][5]
    while walk in nodes:
        if classes.get(walk) == 'ScrollArea' and nodes[walk][3] > 1 and nodes[walk][4] > 1:
            found.append(walk)
        walk = nodes[walk][5]
    return found


def content(nodes: widgettree.Nodes, area: int) -> int | None:
    """What the area scrolls, its first child."""
    return next((a for a, node in nodes.items() if node[5] == area), None)


def spot(area: int, nodes: widgettree.Nodes, scales: geometry.Scales,
         classes: dict[int, str | None]) -> tuple[int, int] | None:
    """A point in the frame of the area and in no scroll area inside it, which would take the wheel."""
    x, y = geometry.screen_pos(nodes, area, scales)
    width, height = geometry.screen_size(nodes, area, scales)
    inner = [a for a, kind in classes.items() if kind == 'ScrollArea' and a in nodes and area in areas(nodes, a, classes)]
    boxes = [(*geometry.screen_pos(nodes, a, scales), *geometry.screen_size(nodes, a, scales)) for a in onscreen.shown(nodes, inner)]
    reach = onscreen.drawing_area()
    for down in (4, 3, 5, 2, 6, 1, 7):
        for across in (4, 3, 5, 2, 6, 1, 7):
            px, py = x + width * across / SPOTS, y + height * down / SPOTS
            if 0 < px < reach[0] and 0 < py < reach[1] and not any(
                    left <= px < left + wide and top <= py < top + high for left, top, wide, high in boxes):
                return int(px), int(py)
    return None


def turn(area: int, points: float, over: tuple[int, int], nodes: widgettree.Nodes) -> widgettree.Nodes:
    """The tree after the area moved this many points towards its end, or towards its start when
    negative, as far as it goes."""
    held = content(nodes, area)
    if held is None:
        return nodes
    start, most = nodes[held][2], max(0.0, nodes[held][4] - nodes[area][4])
    notches = max(1, round(abs(points) / NOTCH))
    goal = min(0.0, max(-most, start - (notches if points > 0 else -notches) * NOTCH))
    if abs(goal - start) < 1:
        return nodes
    for _ in range(notches):
        channel.ask(f"{'wheel' if points > 0 else 'wheelup'} {over[0]} {over[1]} 1")
    deadline = time.time() + WAIT
    while True:
        below = widgettree.widgets(area)
        if abs(below[held][2] - goal) < 1 or time.time() > deadline:
            return widgettree.grafted(nodes, area, below)
        time.sleep(STEP)


def into_view(address: int, nodes: widgettree.Nodes, scales: geometry.Scales,
              classes: dict[int, str | None]) -> widgettree.Nodes:
    """The tree after every scroll area around this widget was turned until its middle lies inside,
    for an entry of an open dropdown, whose list the game builds whole."""
    for area in areas(nodes, address, classes):
        y, high = geometry.screen_pos(nodes, address, scales)[1], geometry.screen_size(nodes, address, scales)[1]
        top, height = geometry.screen_pos(nodes, area, scales)[1], geometry.screen_size(nodes, area, scales)[1]
        over = None if top <= y + high / 2 < top + height else spot(area, nodes, scales, classes)
        if over is not None:
            nodes = turn(area, y + high / 2 - (top + height / 2), over, nodes)
    return nodes


def changed(area: int, before: widgettree.Nodes, after: widgettree.Nodes, classes: dict[int, str | None]) -> bool:
    """Did the turn build, drop, fill again or lay elsewhere a widget in the area, so that what was
    read of it no longer holds?"""
    old = {a for a, _, _ in widgettree.subtree(before, area)} - {content(before, area)}
    new = {a for a, _, _ in widgettree.subtree(after, area)} - {content(after, area)}
    return old != new or any(before[a][1:6] != after[a][1:6] or (
        classes.get(a) in widgettree.TEXT_CLASSES and before[a][7] != after[a][7]) for a in old)


def spot_in(nodes: widgettree.Nodes, address: int, area: int, scales: geometry.Scales) -> tuple[float, float]:
    """Where a widget stands, from the start of what this area scrolls when it lies in there, which no
    turn changes, and else on the screen."""
    x, y = geometry.screen_pos(nodes, address, scales)
    walk = address
    while walk in nodes:
        if walk == area:
            held = content(nodes, area)
            left, top = geometry.screen_pos(nodes, held, scales) if held is not None else (0.0, 0.0)
            return x - left, y - top
        walk = nodes[walk][5]
    return x, y
