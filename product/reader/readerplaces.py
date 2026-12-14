"""The place key and the map grid: where what a line names lies, and the map cell by cell."""

from product.map import grid, placenames, places, tallies
from product.model import counties
from product.reader import readerbase
from product.reading import labels, reading
from product.voice import speech, wording


class PlaceKey(readerbase.ReaderBase):
    """The place key and the map grid."""

    def where(self) -> None:
        """Ctrl+M: where the place a line names lies from the player's capital, and on the same line
        again what else the map says of it, a sentence a press; a place the game's tooltip names
        stands in where the line names none, a faith or culture is told by its counties, and a cell
        of the map grid by its places."""
        if not self.lines:
            return
        spot = (self.window, self.at)
        if self.locating != spot:
            atlas = self.map_atlas()
            line = self.lines[self.at]
            if self.cursor is not None:
                found, groups = self.marks[self.at], []
            else:
                raw = self.raw(line)
                found = atlas.named(raw, line.get('source'), labels.words_table())
                groups = self.groups(raw, line.get('source'))
                if not found and not groups:
                    found = self.tooltip_places(line)
            self.located = tuple(atlas.said(found)) + tuple(groups)
            self.locating, self.heard_where = spot, 0
            if not self.located:
                speech.output(wording.say('place_none'))
                return
        if self.heard_where < len(self.located):
            speech.output(self.located[self.heard_where])
            self.heard_where += 1

    def map_atlas(self) -> places.Places:
        """The map and every name on it, built at the first press of a key that needs it."""
        if self.atlas is None:
            self.atlas = places.Places(self.pid)
        return self.atlas

    def tooltip_places(self, line: reading.Line) -> list[placenames.Named]:
        """The places the game's tooltip names, on the widget of the line and then on what takes
        a right click beside it, the portrait of a name: "Located in Middle Seaxe"."""
        for address in (line.get('address'), line.get('right')):
            found = self.map_atlas().in_tooltip(self.tip_on(address).raw) if address else []
            if found:
                return found
        return []

    def explore(self) -> None:
        """Ctrl+Shift+M: the map as a grid (`grid`), opened at the first place the line names, else the
        player's capital, else the middle of the map; pressed again it leaves for what was read."""
        if self.cursor is not None:
            self.refresh(asked=True, stay=self.returning[2])
            return
        if not self.helping:
            self.returning = self.place()
        atlas = self.map_atlas()
        if self.map_grid is None:
            self.map_grid = grid.Grid(atlas, places.TUNING['grid'])
        line = self.lines[self.at] if self.lines and not self.helping else None
        found = (atlas.named(self.raw(line), line.get('source'), labels.words_table())
                 or self.tooltip_places(line)) if line else []
        home = atlas.home()
        capital = atlas.world.where(home) if home else None
        start = next((point for point in map(atlas.point, found) if point), capital)
        cell = (self.map_grid.cell_at(start) if start
                else (self.map_grid.columns // 2, self.map_grid.rows // 2))
        self.origin = (self.map_grid.cell_at(capital), True) if capital else (cell, False)
        self.helping = False
        self.show_cell(self.map_grid, cell)

    def walk(self, step: list[int]) -> None:
        """Shift or Ctrl+Shift with an arrow, on the map grid: this many cells east and north, or
        as far as the map goes; nothing at its edge."""
        if self.cursor is None or self.map_grid is None:
            return
        goal = self.map_grid.step(self.cursor, step[0], step[1])
        if goal != self.cursor:
            self.show_cell(self.map_grid, goal)

    def show_cell(self, found: grid.Grid, cell: grid.Cell) -> None:
        """Stand on this cell of the map grid: its lines, said from the top."""
        told = found.told(cell, *self.origin)
        self.cursor = cell
        self.lines = [{'say': say, 'explain': None} for say, _ in told]
        self.marks = [named for _, named in told]
        self.at, self.stops = 0, [0]
        self.claim()
        speech.output(self.said())

    def groups(self, raw: str, source: str | None) -> list[str]:
        """What the place key says of the faiths, rites and cultures this line names; where the counties
        are not derived for this build it says so and goes on."""
        words = labels.words_table()
        if not tallies.mentions(raw, source, words) or self.atlas is None:
            return []
        if counties.layout() is None:
            speech.failure(wording.say('where_place_key'), wording.say('counties_unknown'),
                           wording.say('counties_unknown_remedy'))
            return []
        if self.tally is None:
            self.tally = tallies.Tallies(self.atlas)
        return self.tally.told(raw, source, words)
