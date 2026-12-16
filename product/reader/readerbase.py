"""Where the reader stands and what it reads: the window on top or the one picked, its lines,
the keys it claims, and a click or a tooltip on a widget of it.
"""
import time
from collections.abc import Container

from product.disk import guimap, guiparse
from product.engine import channel, click, geometry, memory, onscreen, recorded, widgettree
from product.map import grid, placenames, places, tallies
from product.reader import hud, notices, readerkeys, screenkeys
from product.reading import buttons, icons, labels, livewindow, reading, tooltip, topwindow
from product.voice import speech, wording

OPENS = 0.6         # seconds a dropdown takes to draw its entries after the click on its button
MAP = 'layer_window'        # the labels on the map: the window that is drawn when no other is
# After the game built its windows anew the screen is read once two walks this many seconds apart
# agree, and after this many walks as it stands (`still`).
STILL = 0.5
STILL_WALKS = 20


def gui_tables() -> guimap.Tables:
    """The templates of every gui file, once, with the localisation and the widget classes warmed,
    so that the first keystroke does not wait seconds."""
    tables = guimap.tables()
    labels.words_table()
    memory.widget_vtables()
    return tables


def toast_text(pid: int, containers: list[int], above: widgettree.Nodes) -> str | None:
    """The text of the toast showing now, from the text classes drawn in its containers, or None
    when none is."""
    showing = onscreen.shown(above, containers)
    texts: list[str] = []
    for container in showing:
        below = widgettree.widgets(container)
        kinds = widgettree.class_map(pid, {a: n[0] for a, n in below.items()})
        candidates = [a for a, n in below.items()
                      if kinds[a] in widgettree.TEXT_CLASSES and widgettree.strip_markup(n[7]).strip()]
        drawn = onscreen.shown({**above, **below}, candidates)
        for address in candidates:
            text = icons.spoken(below[address][7], labels.words_table())
            if address in drawn and text not in texts:
                texts.append(text)
    return ', '.join(texts) or None


class ReaderBase:
    """Where the reader stands: which window, which line, and whether it is listening at all."""


    # Where the explain key was pressed last, the concepts named there and how many were said.
    explaining: tuple[str | None, int] | None = None
    terms: tuple[str, ...] = ()
    heard = 0
    # Where the place key was pressed last, what it says there and how much of it was said.
    locating: tuple[str | None, int] | None = None
    located: tuple[str, ...] = ()
    heard_where = 0
    atlas: places.Places | None = None      # the map, built at the first press of the place key
    tally: tallies.Tallies | None = None    # which object is which county, read at the first faith or culture
    map_grid: grid.Grid | None = None       # the map as a grid, built when it is first opened
    cursor: grid.Cell | None = None         # the cell the map grid stands on, while it is open
    origin: tuple[grid.Cell, bool] = ((0, 0), False)    # the cell a cell is counted from, and whether it is the capital's
    marks: list[list[placenames.Named]]         # per line of the map grid, the places it names
    helping = False     # the lines are the help of Ctrl+F1 and not a window
    # The window the help or the map grid was opened over, by its first line, and the line it stood on.
    returning: tuple[str | None, str | None, int] = (None, None, 0)
    record: recorded.Record | None = None    # the window the lines were read from, for the keys in it
    told = False        # the watch said a window by itself, and the keys pressed until then are still to come
    picked: str | None = None       # the window Ctrl+Tab chose to read instead of the one on top
    # The windows a player sees, the top first, as the last read found them (`topwindow.stack`),
    # and those that came in under the top since the read before, still to be said.
    stacked: tuple[tuple[int, str], ...] = ()
    arrived: tuple[tuple[int, str], ...] = ()

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.game = livewindow.Game(pid, player=True)
        self.tables = gui_tables()
        self.on = False
        self.lines: list[reading.Line] = []
        self.at = 0
        self.window: str | None = None
        self.ground: topwindow.Ground | None = None       # the tree the lines were read from, for a click
        self.stops: list[int] = []                      # the lines a jump lands on
        self.claimed: list[int] = []
        self.own: dict[int, str] = {}       # a key the window on top shares with the main screen -> its button there
        self.marks = []
        self.screen: dict[int, str] = {}    # the buttons of the main screen with their shortcut, found once
        click.game_classes = self.game.window_classes
        tree = widgettree.widgets(self.game.root)
        self.layers = {a: (n[6] or '-') for a, n in tree.items() if n[5] == self.game.root}
        self.counted = self.counts()
        self.find_toasts(tree)
        self.toast_said: str | None = None
        self.parts: Container[str] = guimap.parts(self.tables[2])     # the blocks, the screen out of a play
        self.watch = notices.Watch(self.game, self.parts)

    def find_toasts(self, tree: widgettree.Nodes) -> None:
        """Takes the toast containers from this tree, each with its chain up to the root, so
        `onscreen.shown` can walk it."""
        self.toasts = [a for a, n in tree.items() if n[6] == 'toast_container_widget']
        self.above: widgettree.Nodes = {}
        for container in self.toasts:
            walk = container
            while walk in tree:
                self.above[walk] = tree[walk]
                walk = tree[walk][5]

    def counts(self) -> dict[int, int]:
        """How many children each layer holds, one question a round: an event builds a new window
        object in a layer, most of them in `events`."""
        return channel.field_for(self.layers, self.game.fields['count'], 4)

    def toast(self) -> str | None:
        """The text of the toast that is showing now, or None when none is."""
        return toast_text(self.pid, self.toasts, self.above)

    def claim(self) -> None:
        """Tells the DLL which keys to keep from the game, the list replaced: the toggle always, left and
        right only on a line with a value to step or a row that unfolds, and the keys of the map grid
        only while it is open."""
        codes = [code for code, key in readerkeys.BOUND.items() if key.get('always')]
        if self.on:
            line = self.lines[self.at] if self.lines else None
            act = line.get('act') if line else None
            # A value to step, or a row whose items open under it and their items, which fold
            # back with Left (`fold`).
            stepping = bool(act and ('lower' in act or 'dropdown' in act)) or bool(
                line and ('inner' in line or 'within' in line))
            codes += [code for code, key in readerkeys.BOUND.items()
                      if not key.get('always') and (stepping or not key.get('value'))
                      and (self.cursor is not None or not key.get('grid'))]
            if not self.helping:
                codes += list(self.own)
        if codes != self.claimed:
            channel.ask('swallow ' + ' '.join(str(code) for code in codes))
            self.claimed = codes

    def refresh(self, asked: bool, stay: int | None = None, quiet: bool = False) -> str | None:
        """Reads whatever is on top and stands at its top, or on the line `stay` when the same window
        is still on top, `quiet` reading without saying; no window is said only when asked.

        Shutting down, the game clears every window seconds before it ends, and Exit to Desktop said
        "no window open" twice (21 October 2026)."""
        # Counted first: a window the reader cannot read is said once, not again every round.
        counted = self.counts()
        rebuilt, self.counted = counted != self.counted, counted
        # Over the help or the map grid, what was read before is the window under it.
        before = (self.returning[:2] if self.helping or self.cursor is not None
                  else (self.window, self.lines[0]['say'] if self.lines else None))
        self.helping, self.cursor = False, None
        nodes, stacked = self.windows()
        if rebuilt:
            # A layer gained or lost children: an event came, or the game built its windows anew
            # for a play or the main menu, and what the reader keeps by address is found again.
            # Loaded from the main menu, the play had none of the menu's blocks (14 December
            # 2026, Harold).
            nodes, stacked = self.still(nodes, stacked)
            self.find_toasts(nodes)
            self.watch.look(nodes)
        names = [name for _, name in stacked]
        # A window Ctrl+Tab picked is read for as long as it is there and the same window lies on top.
        if self.picked not in names[1:] or names[:1] != [name for _, name in self.stacked[:1]]:
            self.picked = None
        # The labels of the map lie under every window, and saying so would say nothing.
        known = {name for _, name in self.stacked} | {MAP}
        self.arrived = tuple((address, name) for address, name in stacked[1:] if name not in known)
        self.stacked = tuple(stacked)
        try:
            here, name = next(((a, n) for a, n in stacked if n == self.picked), stacked[0] if stacked else (None, None))
            window, lines, self.record, self.ground = (
                topwindow.live(self.pid, name, game=self.game, tables=self.tables, nodes=nodes, here=here)
                if name else (None, [], None, None))
        except guiparse.GuiError as trouble:
            self.lines, self.at, self.window, self.ground, self.stops, self.record = [], 0, None, None, [], None
            self.own = {}
            self.claim()
            speech.failure(wording.say('where_reader'), wording.say('window_unknown', trouble=trouble),
                           wording.say('window_unknown_remedy'))
            return None
        self.watch.rebase()
        stops = reading.stops(lines, self.record) if self.record else []
        if window in (None, MAP):
            # The bare screen: the top bar first, then the labels the map shows, which are all
            # layer_window holds. So a request that waits is always one Escape away. The bar is
            # one group, in front of the groups of the map.
            bar, ground = self.top_bar()
            stops = ([0] if bar else []) + [stop + len(bar) for stop in stops]
            lines = bar + lines
            if self.ground is None:
                self.ground = ground
            else:
                self.ground = ({**ground[0], **self.ground[0]}, {**ground[1], **self.ground[1]},
                               {**ground[2], **self.ground[2]})
        self.lines, self.window = lines, window
        # A block of the screen has no main screen beside it to share keys with.
        self.own = self.shared() if window not in (None, MAP) and window not in self.parts else {}
        # The place is kept only in what is still the same thing: the same window under the same
        # first line. A message shut with Enter makes room for the next one in the very same
        # window, and that one is read from its top (measured 12 December 2026 on Harold, where
        # the reader stood on the date of the next message).
        same = (window, lines[0]['say'] if lines else None) == before
        self.at = stay if stay is not None and same and stay < len(lines) else 0
        self.stops = stops
        self.claim()
        if window is None and not lines:
            if asked:
                speech.failure(wording.say('where_reader'), wording.say('no_window'), wording.say('no_window_remedy'))
            return None
        if lines and not quiet:
            speech.output(self.said())
            self.tell_arrived()
        return window

    def windows(self) -> tuple[widgettree.Nodes, list[tuple[int, str]]]:
        """The tree of now and the windows a player sees in it, the top first (`topwindow.stack`); with
        none, out of a play, the blocks of the screen (`topwindow.screens`), and in a play the bare
        screen, read as the top bar and the map (`refresh`)."""
        nodes = self.game.tree()
        stacked = topwindow.stack(self.pid, self.game, nodes)
        if not stacked and hud.clock(nodes) is None:
            stacked = topwindow.screens(self.pid, self.game, nodes, self.parts)
        return nodes, stacked

    def still(self, nodes: widgettree.Nodes,
              stacked: list[tuple[int, str]]) -> tuple[widgettree.Nodes, list[tuple[int, str]]]:
        """The tree and its windows once two walks `STILL` seconds apart hold as many widgets and the
        same windows, or as they stand after `STILL_WALKS`.

        Loading a play, four windows a player never sees stood drawn for three seconds while the tree
        grew from 3752 to 119248 widgets, and the reader said them (14 December 2026, Harold)."""
        for _ in range(STILL_WALKS):
            time.sleep(STILL)
            again, restacked = self.windows()
            if len(again) == len(nodes) and restacked == stacked:
                return again, restacked
            nodes, stacked = again, restacked
        return nodes, stacked

    def tell_arrived(self) -> None:
        """Says each window that came in under the one read since the read before, the highest
        first, by its first line: "behind this window: Constructions".

        With the domicile open the comma opens the build queue under it, in a layer the tree
        draws first (13 December 2026, Andronikos)."""
        for address, name in self.arrived:
            _, lines, _, _ = topwindow.live(self.pid, name, game=self.game, tables=self.tables, here=address)
            if lines:
                speech.output(wording.say('notice_behind', line=lines[0]['say']), speech.QUEUE)
        self.arrived = ()

    def shared(self) -> dict[int, str]:
        """The keys the window just read shares with the main screen (`screenkeys.shared_keys`), its
        buttons looked up once and again when one of them is gone."""
        if self.record is None or self.ground is None:
            return {}
        mine = buttons.own_keys(self.record, onscreen.drawing_area())
        nodes = self.ground[0]
        if not mine:
            return {}
        if not self.screen or any(address not in nodes for address in self.screen):
            self.screen = screenkeys.screen_buttons(self.game, nodes)
        return screenkeys.shared_keys(mine, {self.screen[address] for address in onscreen.shown(nodes, list(self.screen))})

    def top_bar(self) -> tuple[list[reading.Line], topwindow.Ground]:
        """With no window open, the lines of the top bar: every warning and request a click reaches,
        one a line, where a request waits that was left for later."""
        found, nodes = self.watch.bar()
        if not found:
            return [], (nodes, {}, {})
        needed: list[int] = []
        for _, icon in found:
            while icon in nodes:
                needed.append(icon)
                icon = nodes[icon][5]
        ground = (nodes, geometry.scales_for(needed),
                  widgettree.class_map(self.pid, {a: nodes[a][0] for a in needed}))
        lines: list[reading.Line] = []
        for say, icon in found:
            line: reading.Line = {'say': say, 'explain': None}
            if icon:
                line['address'], line['tip'] = f'{icon:x}', True
            lines.append(line)
        return lines, ground

    def said(self) -> str:
        """What the line the reader stands on says: a line whose widget shows no text says the title of
        its tooltip, or what kind of thing it is while that cannot be read."""
        self.explaining = None      # the line is said again: the explain key starts over on it
        self.locating = None        # and so does the place key
        line = self.lines[self.at]
        say = line['say']
        if line.get('tip'):
            named = tooltip.title(self.tip(line))
            if named:
                # its title in the place of the words that stood in for it; the rest waits for the
                # explain key
                say = say.replace(line.get('shown', say), named, 1)
        value = line.get('value')
        if value:
            # A number takes the line of the game's tooltip on it that names it, "Diplomacy: 9
            # (Average)", and where none does and no concept names it, the title before it, "Vassals
            # 8.5" for "value breakdown 8.5" (14 December 2026, Harold); "Prowess 5" said less than
            # "Prowess: 5 (Poor)" (15 December 2026, Doge Domenico).
            named = tooltip.naming(self.tip(line), value, line.get('concept', False))
            if named:
                say = say.replace(line.get('shown', value), named, 1)
        # A picture folded into the line stands after the line's own words, so the last stand-ins
        # are its, and the line's own picture in front is never taken for one of them. A title the
        # line says already is not said twice: the picture of a dynasty perk is named by the perk,
        # "Heroes of Old, Unlock, Heroes of Old" (14 December 2026, Harold).
        parts, end = say.split(', '), len(say.split(', '))
        for address, shown, hover in reversed(line.get('folded', [])):
            at = next((index for index in range(end - 1, -1, -1) if parts[index] == shown), None)
            if at is None:
                break
            named = tooltip.title(self.tip_on(address, hover))
            if named in parts:
                del parts[at]
            elif named:
                parts[at] = named
            end = at
        return ', '.join(parts)

    def place(self) -> tuple[str | None, str | None, int]:
        """Where the reader stands: the window, by its first line, and the line in it, to come back to on
        leaving the help or the map grid."""
        return self.window, self.lines[0]['say'] if self.lines else None, self.at

    def click(self, address: str, ground: topwindow.Ground, right: bool = False) -> bool:
        """Clicks a widget of the window that was read, with the right button when `right`, after the
        questions a click asks; one that cannot land says why and is not made.

        Two seconds after a posted click on a check box the tooltip root was empty, so the hover
        point stays where the click put it (11 December 2026, Ghur played)."""
        if tooltip.cleared(self.game, *click.middle(int(address, 16), *ground[:2])):
            why = click.press(int(address, 16), *ground, right=right)
        else:
            why = wording.say('click_covered', window=wording.say('click_a_tooltip'))
        if why:
            speech.failure(wording.say('where_click'), wording.say('not_clickable', why=why),
                           wording.say('not_clickable_remedy'))
            return False
        time.sleep(OPENS)       # the game acts on a posted click a frame later, and then lays out
        return True

    def tip(self, line: reading.Line) -> tooltip.Tip:
        """The tooltip the game itself shows for the widget of this line (`tip_on`)."""
        return self.tip_on(line.get('address'), line.get('hover', False))

    def tip_on(self, address: str | None, hover: bool = False) -> tooltip.Tip:
        """The tooltip the game shows for this widget of the window, or nothing when there is no widget,
        a click would not reach it or the game is not in front (`tooltip.at`); `hover`: it appears
        when the mouse enters."""
        if not address or self.ground is None:
            return tooltip.NONE
        nodes, scales, classes = self.ground
        if click.on_screen(int(address, 16), nodes, scales, classes, hover):
            return tooltip.NONE
        return tooltip.at(self.game, *click.middle(int(address, 16), nodes, scales))

    def tip_at(self, address: int, nodes: widgettree.Nodes) -> tooltip.Tip:
        """The game's tooltip for a widget of the HUD, found in a tree the watch walked."""
        chain, walk = [], address
        while walk in nodes:
            chain.append(walk)
            walk = nodes[walk][5]
        return tooltip.at(self.game, *click.middle(address, nodes, geometry.scales_for(chain)))

    def raw(self, line: reading.Line) -> str:
        """The text of this line as memory holds it, with its links, or '' where its widget shows
        no text of its own."""
        address = line.get('address')
        if not address or self.ground is None:
            return ''
        if self.ground[2].get(int(address, 16)) not in widgettree.TEXT_CLASSES:
            return ''       # on any other widget the text field is the neighbour's
        return widgettree.strings([int(address, 16)], self.game.fields['text']).get(int(address, 16), '')

    def toggle(self) -> None:
        self.on = not self.on
        self.claim()
        speech.output(wording.say('reader_on' if self.on else 'reader_off'))
        if self.on:
            self.refresh(asked=True)
