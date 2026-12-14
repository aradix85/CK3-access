"""The help on Ctrl+F1: the keys of the game that work in the window on top, and those of the
reader.
"""

from product import (
    buttons,
    hotkeys,
    onscreen,
    readerbase,
    readerkeys,
    reading,
    screenkeys,
    speech,
    wording,
)


class Help(readerbase.ReaderBase):
    """The help on Ctrl+F1."""

    def help(self) -> None:
        """Ctrl+F1: help for the window on top as lines to step through, what it is, the keys of the game
        its drawn buttons hold (`buttons.keyed_buttons`) or those of the main screen, and the keys of
        the reader; Ctrl+F1 again or a key of the game leaves it."""
        if self.helping:
            self.refresh(asked=True, stay=self.returning[2])
            return
        if self.cursor is None:
            self.returning = self.place()
        if self.window is None or self.window == readerbase.MAP or self.record is None:
            title = wording.say('help_bare_screen')
            game, self.ground = screenkeys.main_screen_keys(self.game, self.tables)
        else:
            title = self.lines[0]['say'] if self.lines else self.window
            game = buttons.keyed_buttons(self.window, self.tables, self.record, onscreen.drawing_area())
        if self.cursor is not None:     # the map grid lies over what was read; the help leaves it
            title, self.cursor = wording.say('help_map_grid'), None
        lines: list[reading.Line] = [{'say': wording.say('help_for', title=title), 'explain': None}]
        stops = [0]
        if game:
            stops.append(len(lines))
            lines.append({'say': wording.say('help_game_keys'), 'explain': None})
            for entry in game:
                # A key of the game is a line on its button: Enter presses it. Where only the
                # words for its shortcut name it, the line says the title of the game's own
                # tooltip instead, asked when the reader stands on it.
                line: reading.Line = {'say': wording.say('help_key', keys=entry['keys'], does=entry['what']),
                                      'explain': None, 'address': entry['address']}
                if not entry['named']:
                    line['tip'], line['shown'] = True, entry['what']
                lines.append(line)
        stops.append(len(lines))
        lines.append({'say': wording.say('help_reader_keys'), 'explain': None})
        lines += [{'say': wording.say('help_key', keys=hotkeys.spelled(key['key']), does=readerkeys.does(key)), 'explain': None}
                  for key in readerkeys.KEYS]
        self.helping = True
        self.lines, self.at, self.stops = lines, 0, stops
        self.claim()
        speech.output(self.said())
