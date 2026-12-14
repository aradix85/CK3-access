"""Stepping through the lines and acting on them: the arrows, a jump, Enter, the right click, a
slider, a dropdown, a row that unfolds, and Ctrl+Tab.
"""

from product import controls, livewindow, notices, readerbase, reading, speech, tooltip, wording


class Lines(readerbase.ReaderBase):
    """The keys that step through the lines and act on them, and what the reader does when a key of
    the game goes by or something arrives by itself."""

    def move(self, step: int) -> None:
        """One unit further, or nothing at all at the ends."""
        goal = self.at + step
        if not self.lines or goal < 0 or goal >= len(self.lines):
            return
        self.at = goal
        self.claim()
        speech.output(self.said())

    def jump(self, step: int) -> None:
        """Ctrl+down to the first line of the next group, Ctrl+up to the first of this group and then of
        the one before; nothing at the ends."""
        ahead = [stop for stop in self.stops if (stop > self.at if step > 0 else stop < self.at)]
        if not ahead:
            return
        self.at = ahead[0] if step > 0 else ahead[-1]
        self.claim()
        speech.output(self.said())

    def back(self) -> None:
        """Ctrl+left: back from the explanation to the line itself, which is said again."""
        if self.lines:
            speech.output(self.said())

    def press(self) -> None:
        """Enter: a click on the control of the line or on its own widget, and the line read again and
        said, so the new state is heard."""
        if not self.lines or self.ground is None:
            return
        line = self.lines[self.at]
        address = (line.get('act') or {}).get('press') or line.get('address')
        # An item opened under its row is not there after the window is read again: the row is.
        if address and self.click(address, self.ground):
            self.refresh(asked=False, stay=line.get('within', self.at))

    def context(self) -> None:
        """Shift+F10 or the Applications key: a right click on what the gui files give a right click
        nearest to the line (`rightclick.right_targets`), the window it opens read from its top."""
        if not self.lines or self.ground is None:
            return
        address = self.lines[self.at].get('right')
        if not address:
            speech.output(wording.say('no_right_click'))
            return
        if self.click(address, self.ground, right=True):
            self.refresh(asked=False, stay=self.at)

    def adjust(self, step: int) -> None:
        """Left or right: a slider one step with its own buttons, a dropdown one entry by opening it and
        clicking the entry, and a row that unfolds folded (`fold`)."""
        if self.lines and ('inner' in self.lines[self.at] or 'within' in self.lines[self.at]):
            self.fold(step)
            return
        act = self.lines[self.at].get('act') if self.lines else None
        if not act or self.ground is None or self.window is None:
            return
        if 'lower' in act:
            if self.click(act['lower'] if step < 0 else act['higher'], self.ground):
                    self.refresh(asked=False, stay=self.at)
            return
        if 'dropdown' not in act or not self.click(act['press'], self.ground):
            return
        record, nodes, scales, classes = livewindow.record(self.game, self.window)
        found = controls.entries(record, act['dropdown'])
        names = [text for text, _ in found]
        if act['choice'] not in names:
            speech.failure(wording.say('where_dropdown'), wording.say('dropdown_unread'),
                           wording.say('dropdown_unread_remedy'))
            return
        at = names.index(act['choice'])
        goal = min(max(at + step, 0), len(found) - 1)
        if self.click(found[goal][1], (nodes, scales, classes)):
            self.refresh(asked=False, stay=self.at, quiet=goal == at)

    def fold(self, step: int) -> None:
        """Right on a row that holds a list puts its items under it and says the first, Left on the row or
        an item takes them away and says the row, one row open at a time, as a tree view in Windows."""
        line = self.lines[self.at]
        if step > 0 and 'within' in line:
            return          # Right on an item: its row is open already
        row = self.at if 'inner' in line else line['within']
        opened = [at for at, other in enumerate(self.lines) if 'within' in other]
        open_row = opened[0] - 1 if opened else None      # its items stand just after it
        if step < 0 and open_row != row:
            return          # Left on a row that is not open
        if step > 0 and open_row == row:
            self.at = row + 1           # Right on an open row: to its first item
        else:
            if open_row is not None:
                del self.lines[opened[0]:opened[-1] + 1]
                self.stops = [stop - len(opened) if stop > open_row else stop for stop in self.stops]
                if row > open_row:
                    row -= len(opened)
            self.at = row
            if step > 0:
                items: list[reading.Line] = [{**item, 'within': row} for item in self.lines[row]['inner']]
                self.lines[row + 1:row + 1] = items
                self.stops = [stop + len(items) if stop > row else stop for stop in self.stops]
                self.at = row + 1
        self.claim()
        speech.output(self.said())

    def switch(self, step: int) -> None:
        """Ctrl+Tab: the next window down the stack a player sees, back to the top after the lowest, and
        Ctrl+Shift+Tab the other way, said with where it stands: "Constructions, window 2 of 2"."""
        names = [name for _, name in self.stacked]
        if len(names) < 2:
            return
        at = names.index(self.window) if self.window in names else 0
        goal = (at + step) % len(names)
        self.picked = names[goal] if goal else None
        self.refresh(asked=True, quiet=True)
        names = [name for _, name in self.stacked]
        if self.lines and self.window in names:
            place = wording.say('stack_place', place=names.index(self.window) + 1, count=len(names))
            # The first line of the domicile counts its scenes, "5 scene items:", and its colon
            # leads to nothing here (heard 13 December 2026 on Andronikos).
            speech.output(f"{self.said().removesuffix(':')}, {place}")

    def own_key(self, code: int) -> None:
        """A key the window on top shares with the main screen: its button in the window is clicked
        and the window read again."""
        if self.ground is not None and self.click(self.own[code], self.ground):
            self.refresh(asked=False, stay=self.at)

    def game_key(self) -> None:
        """Keys of the game went by: the reader reads again once and says where it stands, unless the
        watch said this very window since those keys.

        One read took 2.5 seconds on the council window, and after F4 Council was said twice
        (12 December 2026, Harold)."""
        before, told = (self.window, [line['say'] for line in self.lines]), self.told
        self.refresh(asked=True, quiet=True)
        same = (self.window, [line['say'] for line in self.lines]) == before
        if self.lines and not (same and told):
            speech.output(self.said())
        self.tell_arrived()

    def notice(self, notice: notices.Notice) -> None:
        """Something came by itself: a window is read from its top, a request stops the clock and is
        said between the lines with its tooltip, and a court event or a line of the feed as it is."""
        if notice.kind in ('window', 'clock'):
            before = (self.window, [line['say'] for line in self.lines])
            self.refresh(asked=False, quiet=True)
            if (self.window, [line['say'] for line in self.lines]) != before and self.lines:
                speech.output(self.said())
                self.told = True
            self.tell_arrived()
            return
        if notice.kind == 'request':
            if not self.watch.stop_clock():
                speech.failure(wording.say('where_clock'), wording.say('clock_not_stopped'),
                               wording.say('clock_not_stopped_remedy'))
            # The icon carries no text: what the request is, only its tooltip says.
            named = tooltip.title(self.tip_at(notice.address, self.watch.nodes)) if notice.address else None
            said = wording.say('notice_request_tip', request=notice.text, tip=named) if named else notice.text
            if notice.hidden:
                said = f"{said}, {wording.say('notice_out_of_view', count=notice.hidden)}"
            speech.output(said, speech.QUEUE)
            if self.window is None and self.cursor is None:     # the map grid stays where it is
                self.refresh(asked=False, quiet=True)
            return
        speech.output(notice.text, speech.QUEUE)
