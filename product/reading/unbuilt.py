"""The rows of a fixed grid the game has not built: it builds a row only once it comes into view, while
the grid is as high as all its rows, so the missing stretch is known.

The character finder held 10 of 181 rows, the message settings 15 of 210 (11 and 16 December 2026).
"""
import itertools
from typing import NamedTuple

from product.engine import geometry, onscreen, recorded
from product.reading import pairing, widgets

PART = 0.6          # a stretch counts from this part of a row, since a grid may end in a little space


class Gap(NamedTuple):
    """A stretch of rows that is not built, from `top` to `bottom` measured from the top of its grid."""
    grid: int
    place: float        # where it stands among the widgets in drawing order (`order`)
    top: float
    bottom: float
    row: float          # the height of a row, or 0 while none is built


def order(record: recorded.Record) -> dict[str, int]:
    """Per widget its place in drawing order, depth first."""
    by_parent, top = pairing.live_tree(record)
    out: dict[str, int] = {}
    work = [top]
    while work:
        node = work.pop()
        out[node['address']] = len(out)
        work += reversed(by_parent.get(node['address'], []))
    return out


def gaps(record: recorded.Record, places: dict[str, int]) -> list[Gap]:
    """Every such stretch in a drawn grid inside a scroll area, in drawing order."""
    by_address = {node['address']: node for node in record['tree']}
    by_parent, _ = pairing.live_tree(record)
    found: list[Gap] = []
    for node in record['tree']:
        _, top, _, height = node['screen_rect']
        if (node['class'] != widgets.FIXED_GRID or height <= 1 or geometry.scroll_box(node, by_address) is None
                or not onscreen.shown_in_record(node, by_address)):
            continue
        grid, at = int(node['address'], 16), places[node['address']]
        rows = by_parent.get(node['address'], [])
        if not rows:
            found.append(Gap(grid, at + 0.05, 0, height, 0))
            continue
        row = pitch(rows, height, by_parent)
        first, last = min(one['screen_rect'][1] for one in rows) - top, max(one['screen_rect'][1] for one in rows) - top + row
        if first > PART * row:
            found.append(Gap(grid, at + 0.5, 0, first, row))
        if height - last > PART * row:
            found.append(Gap(grid, _end(node, by_parent, places) + 0.05, last, height, row))
    return sorted(found, key=lambda gap: gap.place)


def pitch(rows: list[recorded.Harvested], height: float, by_parent: dict[str, list[recorded.Harvested]]) -> float:
    """How far apart the rows of a grid of this height stand, and of a single row how high it or the
    highest widget in it is that is lower than the grid.

    In the decisions every row is a container as high as the whole grid (16 December 2026)."""
    tops = sorted({round(one['screen_rect'][1], 1) for one in rows})
    if len(tops) > 1:
        return min(after - before for before, after in itertools.pairwise(tops))
    own = rows[0]['screen_rect'][3]
    if 1 < own < height:
        return own
    return max((one['screen_rect'][3] for one in by_parent.get(rows[0]['address'], []) if one['screen_rect'][3] < height), default=height)


def totals(record: recorded.Record) -> dict[str, int | None]:
    """Per fixed grid whose rows are not all built, how many items it has: its height by the pitch of
    its rows, 181 for the 10 the character finder held, as the game says itself, or None for a grid of
    more columns, whose last row may not be full."""
    by_parent, _ = pairing.live_tree(record)
    out: dict[str, int | None] = {}
    for node in record['tree']:
        rows = by_parent.get(node['address'], []) if node['class'] == widgets.FIXED_GRID else []
        if len(rows) > 1:
            height = node['screen_rect'][3]
            lines, built = int(height / pitch(rows, height, by_parent) + 1 - PART), {round(one['screen_rect'][1]) for one in rows}
            if lines > len(built):
                out[node['address']] = lines if len({round(one['screen_rect'][0]) for one in rows}) == 1 else None
    return out


def _end(node: recorded.Harvested, by_parent: dict[str, list[recorded.Harvested]], places: dict[str, int]) -> int:
    """The place of the last widget under this one."""
    while by_parent.get(node['address']):
        node = by_parent[node['address']][-1]
    return places[node['address']]
