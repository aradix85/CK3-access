"""Drags a zoom area, the dynasty tree, until a widget in it stands in view, as a player drags it with
the mouse, since the game gives what lies outside its frame no tooltip and takes no click there.

The tree moves as far as the drag, at once and also with the game behind another window (measured
16 December 2026, Harold, 1.21.2).
"""
from product.engine import channel, geometry, onscreen, widgettree

Point = tuple[float, float]
Box = tuple[float, float, float, float]         # x, y, width, height on the drawing area
STROKES = 12        # a drag reaches no farther than the drawing area, so a far widget takes more
SPOTS = 8           # a drag starts on one of the crossings of the frame cut in this many, its edges left out


def stroke(frame: Box, taken: list[Box], goal: Point, area: tuple[int, int]) -> tuple[Point, Point] | None:
    """One drag, from a spot of the frame that no box in `taken` covers to a point of the drawing
    area, that brings (x, y) `goal` nearest to the middle of the frame; None with no spot free."""
    left, top, width, height = frame
    want = (left + width / 2 - goal[0], top + height / 2 - goal[1])
    found: list[tuple[float, Point, Point]] = []
    for across in range(1, SPOTS):
        for down in range(1, SPOTS):
            x, y = left + width * across / SPOTS, top + height * down / SPOTS
            if any(bx <= x < bx + bw and by <= y < by + bh for bx, by, bw, bh in taken):
                continue
            end = (min(max(x + want[0], 1), area[0] - 2), min(max(y + want[1], 1), area[1] - 2))
            found.append((abs(x + want[0] - end[0]) + abs(y + want[1] - end[1]), (x, y), end))
    if not found:
        return None
    _, start, end = min(found)
    return start, end


def into_view(address: int, nodes: widgettree.Nodes, scales: geometry.Scales,
              classes: dict[int, str | None]) -> widgettree.Nodes:
    """The tree after this widget was dragged into view, the same tree where it stands there
    already, hangs in no zoom area or cannot be brought."""
    above = []
    walk = nodes[address][5]
    while walk in nodes:
        above.append(walk)
        walk = nodes[walk][5]
    zoom = next((a for a in above if classes.get(a) == 'ZoomArea'), None)
    if zoom is None:
        return nodes
    frame: Box = (*geometry.screen_pos(nodes, zoom, scales), *geometry.screen_size(nodes, zoom, scales))
    for _ in range(STROKES):
        if not geometry.middle_clipped(nodes, address, scales, classes):
            break
        held = stroke(frame, _taken(zoom, nodes, scales, classes), geometry.middle(geometry.rect(nodes, address, scales)), onscreen.drawing_area())
        if held is None:
            break
        for command, (x, y) in (('mousedown', held[0]), ('drag', held[1]), ('mouseup', held[1])):
            channel.ask(f'{command} {int(x)} {int(y)}')
        nodes = widgettree.grafted(nodes, zoom, widgettree.widgets(zoom))
    return nodes


def _taken(zoom: int, nodes: widgettree.Nodes, scales: geometry.Scales, classes: dict[int, str | None]) -> list[Box]:
    """Where a drag may not start: on a button, which it would click, and on what the window draws
    beside the zoom area and so over it."""
    inside, around = {zoom}, set()
    walk = zoom
    while walk in nodes:
        around.add(walk)
        walk = nodes[walk][5]
    for address in nodes:       # a parent stands before its children
        if nodes[address][5] in inside:
            inside.add(address)
    held = [a for a, kind in classes.items()
            if a in nodes and a not in around and (a not in inside or 'Button' in (kind or ''))]
    return [(*geometry.screen_pos(nodes, a, scales), *geometry.screen_size(nodes, a, scales)) for a in onscreen.shown(nodes, held)]
