"""Scrolling along with the reader: the line it goes to is brought into view, and the rows the game
has not built yet are built before it steps past them.
"""
from product.engine import gamewindow, geometry, recorded, scroll
from product.reader import readerbase
from product.reading import reading, tooltip, topwindow, unbuilt
from product.voice import speech

ROOM = 1.5          # rows between the edge of the frame and the stretch that comes in: the line it came from
EDGE = 40           # points between the edge of the frame and a line that comes in


class Scrolling(readerbase.ReaderBase):
    """What the reader does with the wheel before it says a line."""
    surveyed: tuple[recorded.Record, dict[str, int], list[unbuilt.Gap]] | None = None      # of the record last looked at
    barren: frozenset[int] = frozenset()        # grids that built nothing when they came into view

    def scrolls(self) -> bool:
        """Can a line be scrolled to: a window is read, and the game is in front, where the wheel lands?"""
        return (self.ground is not None and self.record is not None and not self.helping and self.cursor is None
                and self.window not in (None, readerbase.MAP) and gamewindow.in_front(self.pid))

    def survey(self) -> tuple[dict[str, int], list[unbuilt.Gap]]:
        """The drawing order of the window that was read and its unbuilt rows, worked out once per read."""
        assert self.record is not None
        if self.surveyed is None or self.surveyed[0] is not self.record:
            places = unbuilt.order(self.record)
            self.surveyed = (self.record, places, unbuilt.gaps(self.record, places))
        return self.surveyed[1], self.surveyed[2]

    def place_of(self, at: int, places: dict[str, int]) -> float:
        """Where a line stands in drawing order, one without a widget, such as the count of a list,
        just after the line before it, and the ends before and after everything."""
        if at >= len(self.lines):
            return float('inf')
        for before in range(at, -1, -1):
            address = self.lines[before].get('address')
            if address in places:
                return places[address] + (0.1 if before < at else 0)
        return -1.0

    def build(self, step: int) -> None:
        """Has the game build the rows between the line the reader stands on and the next, if it left
        any out there, and reads the window again."""
        if not self.lines or not self.scrolls():
            return
        places, gaps = self.survey()
        here, there = self.place_of(self.at, places), self.place_of(self.at + step, places) if self.at + step >= 0 else -1.0
        between = [gap for gap in gaps if min(here, there) < gap.place < max(here, there) and gap.grid not in self.barren]
        if not between or self.ground is None:
            return
        gap = between[0] if step > 0 else between[-1]
        nodes, scales, classes = self.ground
        area = scroll.areas(nodes, gap.grid, classes)[0]
        _, top = geometry.screen_pos(nodes, area, scales)
        _, height = geometry.screen_size(nodes, area, scales)
        edge = geometry.screen_pos(nodes, gap.grid, scales)[1] + (gap.top if step > 0 else gap.bottom)
        room = ROOM * gap.row or EDGE
        self.turn(area, edge - (top + room) if step > 0 else edge - (top + height - room), always=True)
        if any(left.grid == gap.grid and (left.top, left.bottom) == (gap.top, gap.bottom) for left in self.survey()[1]):
            self.barren |= {gap.grid}

    def show(self, step: int) -> None:
        """Brings the line the reader stands on into view where it lies outside the frame of its scroll
        area, near the side it came from."""
        address = self.lines[self.at].get('address') if self.lines else None
        if not address or not self.scrolls() or self.ground is None or int(address, 16) not in self.ground[0]:
            return
        for area in scroll.areas(self.ground[0], int(address, 16), self.ground[2]):
            nodes, scales, _ = self.ground
            if int(address, 16) not in nodes or area not in nodes:
                return
            y, high = geometry.screen_pos(nodes, int(address, 16), scales)[1], geometry.screen_size(nodes, int(address, 16), scales)[1]
            top, height = geometry.screen_pos(nodes, area, scales)[1], geometry.screen_size(nodes, area, scales)[1]
            if top <= y + high / 2 < top + height:
                continue
            self.turn(area, y - (top + EDGE) if step > 0 else y + high - (top + height - EDGE))

    def turn(self, area: int, points: float, always: bool = False) -> None:
        """Turns the wheel over a scroll area, and reads the window again when its widgets changed, or
        `always`."""
        assert self.ground is not None
        nodes, scales, classes = self.ground
        over = scroll.spot(area, nodes, scales, classes)
        if over is None or not tooltip.cleared(self.game, *over):
            return
        after = scroll.turn(area, points, over, nodes)
        if after is nodes:
            return
        self.ground = (after, scales, classes)
        if always or scroll.changed(area, nodes, after, classes):
            self.reread(area)

    def reread(self, area: int) -> None:
        """Reads the same window again after this area was scrolled and stands on the line in the same
        place, an item the reader opened under its row opened again.

        The place and not the widget: going up in the character finder the game gave the row of Earl
        Wulfstan to the king, and the reader left the list (16 December 2026, Harold)."""
        if self.ground is None or self.window is None:
            return
        anchor = next((at for at in range(self.at, -1, -1) if self.lines[at].get('address')), None)
        while anchor and self.lines[anchor - 1].get('address') == self.lines[anchor]['address']:
            anchor -= 1         # the first paragraph of a text of more
        stood, past = (self.spot_of(self.lines[anchor], area), self.at - anchor) if anchor is not None else (None, self.at)
        here = next((address for address, name in self.stacked if name == self.window), None)
        _, self.lines, self.record, self.ground = topwindow.live(
            self.pid, self.window, game=self.game, tables=self.tables, nodes=self.ground[0], here=here)
        self.stops = reading.stops(self.lines, self.record) if self.record else []
        at = self.nearest(stood, area) if stood is not None else 0
        self.at = min(at + past, max(len(self.lines) - 1, 0))

    def spot_of(self, line: reading.Line, area: int) -> tuple[float, float] | None:
        """Where the widget of a line stands in what the area scrolls (`scroll.spot_in`)."""
        if self.ground is None or 'address' not in line or int(line['address'], 16) not in self.ground[0]:
            return None
        return scroll.spot_in(self.ground[0], int(line['address'], 16), area, self.ground[1])

    def nearest(self, stood: tuple[float, float], area: int) -> int:
        """The line whose widget stands nearest to this place, its row opened when it is an item folded
        into one."""
        found: list[tuple[float, int, int]] = []
        for row, line in enumerate(self.lines):
            for item, one in enumerate([line, *line.get('inner', [])]):
                spot = self.spot_of(one, area)
                if spot is not None:
                    found.append((abs(spot[0] - stood[0]) + abs(spot[1] - stood[1]), item, row))
        if not found:
            return 0
        _, item, row = min(found)
        if item:
            self.unfold(row)
        return row + item

    def again(self, quiet: bool = False) -> None:
        """Reads the window again after a click and says the line the reader stood on, the row of an item
        it opened opened again; another window from its top."""
        within = self.lines[self.at].get('within')
        if within is None:
            self.refresh(asked=False, stay=self.at, quiet=quiet)
            return
        item, before = self.at - within - 1, (self.window, self.lines[0]['say'])
        self.refresh(asked=False, stay=within, quiet=True)
        if not self.lines:
            return
        if (self.window, self.lines[0]['say']) == before and item < len(self.lines[self.at].get('inner', [])):
            self.unfold(self.at)
            self.at += 1 + item
            self.claim()
        if not quiet:
            speech.output(self.said())
        self.tell_arrived()

    def unfold(self, row: int) -> None:
        """Puts the items of a row under it as lines."""
        items: list[reading.Line] = [{**item, 'within': row} for item in self.lines[row]['inner']]
        self.lines[row + 1:row + 1] = items
        self.stops = [stop + len(items) if stop > row else stop for stop in self.stops]
