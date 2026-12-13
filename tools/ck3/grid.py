"""The map as a grid to walk freely, a cell a step: where the cell lies from the player, "2 west,
1 north of your capital", and what lies in it, as a sighted player reads it off the map.

The cells are Agami's, from a map explorer she drew up for her OCR mod and never shipped (her
dev/map_explorer.txt, and its code left commented out in sgui_map_explorer_todo.txt; her code is
not taken): 100 pixels of the map, and in each the county
capitals, the seas and the rivers whose middle lies in it. Here a lake counts as water too, and a
cell where nothing has its middle says what lies at its own middle, "within Kola". The side of a
cell is tuning (`places.json`, with what other sides gave). **A cell is counted from the cell of the
player's capital** (her decision, 13 December 2026): what she shipped said everything from the
player, days and a direction from the capital, and a sighted player judges the map from his own
realm; the game shows no coordinates anywhere. Counted from the edge of the map, London was
"9 east, 33 north".

The cells come from disk, like the map layer under them: the counties, the water and their names
from the files of the game through `places.Places`, and the province image is read once more, here,
for what lies at the middle of each cell, and not kept. Only the realm that holds a county is read
from the game, at every cell, for it changes in play: what the realm map shows a sighted player.

Product side: nothing here loads a measuring tool.
"""
import collections
from typing import NamedTuple

from tools.ck3 import mapdata, places

FROM_CAPITAL, AT_CAPITAL = '{} of your capital', 'at your capital'
FROM_START, AT_START = '{} of where the grid opened', 'where the grid opened'
STEPS = '{} {}'
HERE = '{}: {}'
WITHIN = '{}: within {}'
HERE_TOO = '{}, {}'

Cell = tuple[int, int]      # (east, north), from the southwest corner of the map


def position(cell: Cell, origin: Cell, capital: bool) -> str:
    """Where a cell lies from the cell of the capital, or from where the grid opened for a player
    who holds none: "at your capital", "1 east of your capital", "2 west, 1 north of your capital"."""
    east, north = cell[0] - origin[0], cell[1] - origin[1]
    steps = [STEPS.format(abs(east), 'east' if east > 0 else 'west')] if east else []
    steps += [STEPS.format(abs(north), 'north' if north > 0 else 'south')] if north else []
    if not steps:
        return AT_CAPITAL if capital else AT_START
    return (FROM_CAPITAL if capital else FROM_START).format(', '.join(steps))


class Mark(NamedTuple):
    """A landmark of a cell: its name, the place the place key tells of it, and its point on the
    map, which orders the landmarks of a cell as a page is read, from the north and the west."""
    name: str
    place: places.Named
    point: tuple[float, float]


class Grid:
    """The cells of the map with their landmarks, built once, asked per step."""

    def __init__(self, atlas: places.Places, size: int) -> None:
        self.atlas = atlas
        world = atlas.world
        numbers = mapdata.province_image()
        self.height, width = numbers.shape
        self.size = size
        self.columns, self.rows = -(-width // size), -(-self.height // size)
        self.marks: collections.defaultdict[Cell, list[Mark]] = collections.defaultdict(list)
        for county in world.counties:
            point = world.where(county)
            if point is not None:
                name = world.name(county)
                self.marks[self.cell_at(point)].append(Mark(name, places.Named(name, {county: county}, False), point))
        for province, kind in world.kinds.items():
            if kind in mapdata.WATER and province in world.centres:
                point = (float(world.centres[province][0]), float(world.centres[province][1]))
                name = atlas.water(province)
                self.marks[self.cell_at(point)].append(Mark(name, places.Named(name, {}, False, province), point))
        for found in self.marks.values():
            found.sort(key=lambda mark: (mark.point[1], mark.point[0]))
        # What lies at the middle of each cell, for a cell where no landmark has its middle.
        self.middle: dict[Cell, places.Named] = {}
        for east in range(self.columns):
            for north in range(self.rows):
                x = min(east * size + size // 2, width - 1)
                y = self.height - 1 - min(north * size + size // 2, self.height - 1)
                province = int(numbers[y, x])
                within = world.county_of.get(province)
                self.middle[east, north] = atlas.province(world.name(within) if within else atlas.water(province), province)

    def cell_at(self, point: tuple[float, float]) -> Cell:
        """The cell a point of the map lies in; y runs down the image, north up the grid."""
        return int(point[0]) // self.size, (self.height - 1 - int(point[1])) // self.size

    def step(self, cell: Cell, east: int, north: int) -> Cell:
        """The cell this many cells east and north, or the last one on the map that way."""
        return (min(max(cell[0] + east, 0), self.columns - 1), min(max(cell[1] + north, 0), self.rows - 1))

    def told(self, cell: Cell, origin: Cell, capital: bool) -> list[tuple[str, list[places.Named]]]:
        """What a cell says, a line each, with the places each line names: first where it lies
        from the origin (`position`) and what lies in it, then each landmark by its name, a county
        with the realm that holds it now, read from the game as the place key reads it
        (`places.Places.realms`)."""
        where = position(cell, origin, capital)
        marks = self.marks.get(cell, [])
        if not marks:
            middle = self.middle[cell]
            return [(WITHIN.format(where, middle.shown), [middle])]
        realms = self.atlas.realms([county for mark in marks for county in mark.place.counties])
        head = (HERE.format(where, ', '.join(mark.name for mark in marks)), [mark.place for mark in marks])
        return [head] + [(self.landmark(mark, realms), [mark.place]) for mark in marks]

    @staticmethod
    def landmark(mark: Mark, realms: dict[str, str] | None) -> str:
        """A landmark by its name, and a county with its realm: "Middlesex, realm: the kingdom of
        England"."""
        county = next(iter(mark.place.counties), None)
        if county is None or (realms is not None and county not in realms):
            return mark.name
        return HERE_TOO.format(mark.name, places.NO_REALM if realms is None else places.REALM.format(realms[county]))
