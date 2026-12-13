"""The key loop: one unit per keystroke.

`reading.py` says what a window says; this says when. The DLL hooks the game's own window
procedure, so a key the reader claims is taken before the game acts on it and every key it does
not claim still reaches the game untouched. That is what makes the arrows claimable at all: in
vanilla they are bound to the interface, so without swallowing them the game would move with
every step.

Three keys, and deliberately no more until these have been listened to:

  up, down   one unit back or forward, spoken and brailled in the same breath;
  F12        the reader off and on again. A tool that owns your arrow keys has to be able to hand
             them back, and F12 is the one key in the F row that `shortcuts.shortcuts` binds to
             nothing - F10 is the encyclopedia and F11 the screenshot.

A fourth came on 20 September 2026 once there was something for it to say, and three to act with
on 11 December 2026 (her decisions of that day; why each is free: `brief\\invoer.md`):

  ctrl+right the tooltip of the line you are standing on, as the gui files predict it. It was
             Delete until that day; in the game Ctrl with an arrow does nothing.
  ctrl+left  back to the line: it is said again.
  ctrl+down, ctrl+up   the first line of the next group, or of this one and then the one before:
             a councillor, a heading of the settings with its options (`reading.stops`).
  enter      a click on the widget of the line: a check box turns, a button is pressed, a dropdown
             opens. The line is read again and said, so the new state is heard. With Ctrl or
             Shift held it is a click with that key.
  left, right   one step down or up on a slider, one entry back or on in a dropdown, as in
             Windows. Claimed only on a line that carries such a value: elsewhere they are the
             game's, which moves the map with them and the cursor in a text field.

Two silences, both of them decided rather than forgotten. Nothing is said at the ends of the list:
an arrow that cannot go anywhere produces nothing, because a sentence at every end of a list is
noise heard on every list. And nothing is announced on arrival beyond the first line of what is
there - the game is shown as bare as it is.

The one thing this may never do is fall over quietly. It owns the arrows, so a reader that dies
without a word leaves a keyboard that half works in a game that will not say why. So the keys go
back to the game first and the failure is spoken second, and that order is the point of it.

The game ending is not a failure. Its keys go with it, and the player closed it or saw it crash
(her decision, 21 October 2026), so the reader ends with it and says nothing.

An event arrives without a keystroke, so it gets the one piece of machinery here: the layers under
the root count their own children, and an event is a new window object added to one of them.
Reading those counts is a single question; most events land in the layer called `events`, which
stands empty until one comes in, and the big full-screen event in `top` (measured 4 November 2026).
Nothing is polled that the engine does not already keep.

A toast is the other one, and it is cheaper still. The game shows one at a time in one widget that is
always in the tree, `toast_container_widget` in `hud_notification_templates.gui`, whose `visible` is
"the toast handler has a message" - so a toast arrives as 0x08 leaving that widget's state byte, one
question a round. Its text is read from that small subtree only, and said between the lines: a toast
is not a window, so the place you stand on does not move. Decided with the player on 21 September
2026, in place of first finding out whether the message log keeps toasts. It does, with their date:
two toasts called up through the console stood in its log tab afterwards (measured 6 October 2026),
so a toast missed is not a toast lost.

Everything else that arrives without a keystroke grows no layer: a message or a request in a
window the game built beforehand, a request as an icon in the top bar, a court event, a line in
the feed, an event inside a window that stood open. `notices.Watch` asks those places every round
and the reader says what came (`Reader.notice`); a request also stops the clock (her decision,
5 November 2026). With no window open the reader stands in the top bar, where a request waits.
"""
import sys
import time
from typing import TypedDict

from product import (
    buttons,
    channel,
    click,
    concepts,
    controls,
    counties,
    grid,
    guimap,
    hotkeys,
    icons,
    labels,
    livewindow,
    memory,
    notices,
    onscreen,
    pairing,
    places,
    reading,
    speech,
    tallies,
    tooltip,
    topwindow,
    widgettree,
    wording,
)


class Key(TypedDict, total=False):
    """One key of the reader as `keys.json` writes it."""
    key: str            # as a player reads it: Ctrl+Down
    action: str         # the method of the reader it calls
    step: int | list[int]   # the argument of that method, where it takes one: for walk, cells east and north
    always: bool        # claimed while the reader is off
    value: bool         # claimed only on a line that carries a value to step
    grid: bool          # claimed only while the map grid is open


# **Every key of the reader stands in `keys.json`**: the reader claims from it and Ctrl+F1 reads
# it out, with what it does from the language file (`does`), so no key is written down twice (her
# demand of 11 December 2026). Why each of them is free: `brief\invoer.md`, wat er gebonden is.
KEYS: list[Key] = hotkeys.WRITTEN['keys']
# A key as the DLL reports and swallows it is its code plus what is held (`hotkeys.code`), so a
# claimed key is claimed bare: ctrl+up is another key than up and stays with the game.
BOUND: dict[int, Key] = {hotkeys.code(key['key']): key for key in KEYS}


def codes_of(action: str, step: int | None = None) -> tuple[int, ...]:
    """The key codes bound to one action of the reader, in the order of the file."""
    return tuple(code for code, key in BOUND.items()
                 if key['action'] == action and key.get('step') == step)


UP, DOWN = codes_of('move', -1)[0], codes_of('move', 1)[0]
JUMP_UP, JUMP_DOWN = codes_of('jump', -1)[0], codes_of('jump', 1)[0]
LEFT, RIGHT = codes_of('adjust', -1)[0], codes_of('adjust', 1)[0]
EXPLAIN, BACK, TOGGLE, HELP, WHERE = (codes_of(action)[0] for action in ('explain', 'back', 'toggle', 'help', 'where'))
# Enter with a modifier is a click with that modifier: the player holds the key for real, and a
# click posted meanwhile counts as one with it (measured 10 December 2026, `brief\invoer.md`).
PRESS = codes_of('press')
ENTER = PRESS[0]
CONTEXT = codes_of('context')       # Shift+F10 and the Applications key, the right click of Windows
OPENS = 0.6         # seconds a dropdown takes to draw its entries after the click on its button
# Shift, ctrl and alt themselves, either side. None of the 927 bindings of the game is a modifier
# alone (read in its shortcut file, 11 December 2026), and ctrl is what silences NVDA.
MODIFIER_KEYS = (16, 17, 18)
POLL = 400          # milliseconds the DLL waits for a key before answering with nothing
MAP = 'layer_window'        # the labels on the map: the window that is drawn when no other is


def does(key: Key) -> str:
    """What a key of the reader does, in a sentence of the language file: its key there is the
    key as `keys.json` writes it, in small letters with _ for +, `does_ctrl_f1`."""
    return wording.say('does_' + key['key'].lower().replace('+', '_'))


def screen_buttons(game: livewindow.Game, nodes: widgettree.Nodes) -> dict[int, str]:
    """Button -> its shortcut, for the buttons of the main screen: those that hang in no named
    window. The top bar, the map modes and the clock are plain widgets under the root, and no
    window of the gui files describes them (measured 12 December 2026 on Harold: 79 of them
    drawn on the bare screen, of the 2977 buttons with a shortcut in the tree)."""
    named = hotkeys.names_for(nodes, widgettree.class_map(game.pid, {a: n[0] for a, n in nodes.items()}))
    found: dict[int, str] = {}
    for address, name in named.items():
        above = nodes[address][5]
        while above in nodes and not (nodes[above][0] in game.window_classes and nodes[above][6]):
            above = nodes[above][5]
        if above not in nodes:
            found[address] = name
    return found


# The keys of the main screen as they were last worked out, with the buttons that were drawn then.
_SCREEN_KEYS: list[tuple[frozenset[int], list[buttons.Keyed], topwindow.Ground]] = []


def main_screen_keys(game: livewindow.Game, tables: guimap.Tables) -> tuple[list[buttons.Keyed], topwindow.Ground]:
    """The keys of the game on the bare screen: every drawn button of the main screen that carries
    a shortcut, in the order of the tree, and the tree a hover or a click on one of them asks.

    **The parts of the main screen are read as a window is**: each is laid beside the block of
    the gui files that describes it (`guimap.parts`), so a button says every key its file
    declares and is named by its text or its tooltip (`buttons.keyed_buttons`). A button that
    hangs in no such part says the key the game holds for it, by the words for the name of its
    shortcut (`hotkeys.words`)."""
    nodes = game.tree()
    named = screen_buttons(game, nodes)
    drawn = [address for address in named if address in onscreen.shown(nodes, list(named))]
    # Laying the parts beside their files took 4.4 seconds on Harold, the first time 11.7
    # (12 December 2026), so the answer is kept for as long as the same buttons are drawn.
    if _SCREEN_KEYS and _SCREEN_KEYS[0][0] == frozenset(drawn):
        return _SCREEN_KEYS[0][1], _SCREEN_KEYS[0][2]
    table, local, known, root = tables
    described = guimap.parts(known)
    within: dict[int, list[int]] = {}       # a part of the main screen -> its drawn buttons with a key
    for address in drawn:
        part, above = None, nodes[address][5]
        while above in nodes:
            if nodes[above][6] in described:
                part = above        # the highest one: a name further down may be another block's by chance
            above = nodes[above][5]
        if part is not None:
            within.setdefault(part, []).append(address)
    said: dict[str, buttons.Keyed] = {}
    for part in within:
        record, nodes, _, _ = livewindow.record(game, nodes[part][6], part, nodes)
        for entry in buttons.keyed_buttons(nodes[part][6], (table, local, described, root), record,
                                           onscreen.drawing_area()):
            held = named.get(int(entry['address'], 16), entry['address'])
            before = said.get(held)
            if before is None or (entry['count'], entry['named']) > (before['count'], before['named']):
                said[held] = entry
    loose = set(drawn) - {address for found in within.values() for address in found}
    for address in drawn:
        key = hotkeys.said([named[address]])
        if address in loose and key:
            said.setdefault(named[address], {'keys': key, 'count': 1, 'what': hotkeys.words(named[address]),
                                             'address': f'{address:x}', 'named': False})
    needed: set[int] = set()
    for entry in said.values():
        above = int(entry['address'], 16)
        while above in nodes:
            needed.add(above)
            above = nodes[above][5]
    ground = (nodes, onscreen.scales_for(needed), widgettree.class_map(game.pid, {a: nodes[a][0] for a in needed}))
    _SCREEN_KEYS[:] = [(frozenset(drawn), list(said.values()), ground)]
    return list(said.values()), ground


def shared_keys(mine: dict[str, str], screen: set[str]) -> dict[int, str]:
    """The keys a button of the window on top shares with a drawn button of the main screen, as
    the hook reports them, each with the button of the window.

    **The game can give such a key to the main screen**: in the activity planner Alt+T, the
    travel option, opened the culture window with both buttons drawn and switched on (measured
    12 December 2026 on Saru). It does not always: in the realm window Alt+D went to the mass
    directives, the window's own button, and opened the domicile only on the tab where that
    button is not drawn (`brief\\invoer.md`). Which of two drawn buttons the game picks does not
    follow from what lies on top, so the window on top goes first here, so the reader keeps the key from the game and presses the
    button of the window. `mine` is shortcut -> button (`buttons.own_keys`), `screen` the
    shortcuts of the main screen that are drawn. A key of the reader's own stays the reader's."""
    theirs = {hotkeys.pressed(name) for name in screen}
    found: dict[int, str] = {}
    for name, address in mine.items():
        key = hotkeys.pressed(name)
        if key is not None and key in theirs and key not in BOUND:
            found.setdefault(key, address)
    return found


def gui_tables() -> guimap.Tables:
    """The templates of every gui file, once. Three seconds, and they do not change while it runs.

    The localisation is warmed here for the same reason: it is over a thousand files, and paid at the first
    keystroke it would be five seconds of silence on the first window rather than on the start.
    The widget classes come out of the executable and cost three seconds the first time, so they
    are warmed here too.
    """
    tables = guimap.tables()
    labels.words_table()
    memory.widget_vtables()
    return tables


def toast_text(pid: int, containers: list[int], above: widgettree.Nodes) -> str | None:
    """The text of the toast that is showing now, or None when none is.

    **Drawn is what `onscreen.shown` says, here as everywhere:** no 0x08 on the widget or on any
    ancestor up to the root, and a byte that cannot be read is an object that went away, so not
    drawn. `above` holds the containers and every ancestor of theirs, taken from the tree at the
    start; the subtree below a container is walked only while it shows. The same container holds a
    default, a contest and a contract variant, and only one of them is visible at a time.

    **A text counts only on a text class** (`widgettree.TEXT_CLASSES`): on any other widget the text
    field is the neighbour's.
    """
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


class Reader:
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
    marks: list[list[places.Named]]         # per line of the map grid, the places it names
    helping = False     # the lines are the help of Ctrl+F1 and not a window
    # The window the help or the map grid was opened over, by its first line, and the line it stood on.
    returning: tuple[str | None, str | None, int] = (None, None, 0)
    record: pairing.Record | None = None    # the window the lines were read from, for the keys in it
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
        self.toasts = [a for a, n in tree.items() if n[6] == 'toast_container_widget']
        # Every toast container with its chain up to the root, so `onscreen.shown` can walk it.
        self.above: widgettree.Nodes = {}
        for container in self.toasts:
            walk = container
            while walk in tree:
                self.above[walk] = tree[walk]
                walk = tree[walk][5]
        self.toast_said: str | None = None
        self.watch = notices.Watch(self.game)

    def counts(self) -> dict[int, int]:
        """How many children each layer holds. One question, so it may be asked every round.

        This is what notices an event. An event does not flip a window that is already there, it
        builds a new object, so no list of windows we hold can contain it -
        but whatever it is added to counts its own children, in the very field the tree walk runs
        on. One of these layers is called `events` and stands empty until one arrives.
        """
        return channel.field_for(self.layers, self.game.fields['count'], 4)

    def toast(self) -> str | None:
        """The text of the toast that is showing now, or None when none is."""
        return toast_text(self.pid, self.toasts, self.above)

    def claim(self) -> None:
        """Tell the DLL which keys to keep from the game. The list is replaced, not added to.

        F12 is claimed even when the reader is off, because otherwise there is nothing left to
        switch it back on with. It costs the game nothing: it binds F12 to nothing.

        **Left and right are claimed only on a line that carries a value to step**, a slider or a
        dropdown (her decision, 11 December 2026): everywhere else they are the game's, which
        moves the map with them and the cursor in a text field. So this is asked again whenever
        the line changes, and sent only when the list did. **The keys that walk the map grid are
        claimed only while it is open** (`explore`).
        """
        codes = [code for code, key in BOUND.items() if key.get('always')]
        if self.on:
            line = self.lines[self.at] if self.lines else None
            act = line.get('act') if line else None
            # A value to step, or a row whose items open under it and their items, which fold
            # back with Left (`fold`).
            stepping = bool(act and ('lower' in act or 'dropdown' in act)) or bool(
                line and ('inner' in line or 'within' in line))
            codes += [code for code, key in BOUND.items()
                      if not key.get('always') and (stepping or not key.get('value'))
                      and (self.cursor is not None or not key.get('grid'))]
            if not self.helping:
                codes += list(self.own)
        if codes != self.claimed:
            channel.ask('swallow ' + ' '.join(str(code) for code in codes))
            self.claimed = codes

    def refresh(self, asked: bool, stay: int | None = None, quiet: bool = False) -> str | None:
        """Read whatever is on top, and stand at the top of it - or, after a click of the reader's
        own and on leaving the help or the map grid with its own key, on the line `stay` it stood
        on, when the same window is still on top; `quiet` then reads without saying the line, for
        a step that changed nothing.

        **No window is said only when the player asked**, with a key. When the game takes its last
        window away by itself the reader says nothing: shutting down, the game clears every window
        seconds before it ends, and the player who chose Exit to Desktop heard "no window open"
        twice (measured 21 October 2026; her decision the same day).

        Starting at the top rather than where you were is deliberate: a remembered place points
        into a list that may since be sorted differently or a row shorter, and then it points at
        the wrong thing without saying so.

        **A window the files do not describe is spoken, not raised.** The game is external input
        here: it can draw something the gui reader has no expansion for, and on 20 September 2026
        it did - the character filter, which the window map had never counted. A traceback is
        nothing to a player, and falling silent is worse, because the arrows are ours and the game
        will not answer them either.
        """
        # Counted first: a window the reader cannot read is said once, not again every round.
        self.counted = self.counts()
        # Over the help or the map grid, what was read before is the window under it.
        before = (self.returning[:2] if self.helping or self.cursor is not None
                  else (self.window, self.lines[0]['say'] if self.lines else None))
        self.helping, self.cursor = False, None
        nodes, stacked = self.windows()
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
        except guimap.GuiError as trouble:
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
        self.own = self.shared() if window not in (None, MAP) else {}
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
        """The tree of now and the windows a player sees in it, the top first (`topwindow.stack`)."""
        nodes = self.game.tree()
        return nodes, topwindow.stack(self.pid, self.game, nodes)

    def tell_arrived(self) -> None:
        """Say each window that came in under the one read since the read before, the highest
        first, by its first line: "behind this window: Constructions". With the domicile open the
        comma opens the build queue under it, and the window on top stays the domicile: the
        domicile lies in the layer `middle` and the queue in `windows_layer`, which the tree draws
        first, and the screen shows the domicile over the queue (measured 13 December 2026 on
        Andronikos), so the key that opened the queue said nothing new until this. A message that
        comes in behind an activity is said so too. Ctrl+Tab goes there (`switch`)."""
        for address, name in self.arrived:
            _, lines, _, _ = topwindow.live(self.pid, name, game=self.game, tables=self.tables, here=address)
            if lines:
                speech.output(wording.say('notice_behind', line=lines[0]['say']), speech.QUEUE)
        self.arrived = ()

    def switch(self, step: int) -> None:
        """Ctrl+Tab: the next window down the stack of windows a player sees, and from the lowest
        back to the top; Ctrl+Shift+Tab the other way, as Ctrl+Tab goes through the windows or tabs
        of a program in Windows. The window is read from its top and said with where it stands:
        "Constructions, window 2 of 2". A click in a window that lies under another lands only
        where nothing covers it (`click.on_screen`). Nothing with one window open."""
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

    def shared(self) -> dict[int, str]:
        """The keys the window that was just read shares with the main screen (`shared_keys`).
        The buttons of the main screen are looked up once and again when one of them is gone,
        as after another save was loaded; which of them are drawn is asked every time."""
        if self.record is None or self.ground is None:
            return {}
        mine = buttons.own_keys(self.record, onscreen.drawing_area())
        nodes = self.ground[0]
        if not mine:
            return {}
        if not self.screen or any(address not in nodes for address in self.screen):
            self.screen = screen_buttons(self.game, nodes)
        return shared_keys(mine, {self.screen[address] for address in onscreen.shown(nodes, list(self.screen))})

    def own_key(self, code: int) -> None:
        """A key the window on top shares with the main screen was pressed: the button of the
        window is clicked, and the window read again, as after Enter on its line."""
        if self.ground is not None and self.click(self.own[code], self.ground):
            self.refresh(asked=False, stay=self.at)

    def game_key(self) -> None:
        """Keys of the game went by: what the reader holds may be stale, so it reads again and
        says where it stands. One read for all the keys of a round, since only the last state is
        there to read.

        **Unless the watch has said this very window since those keys were pressed.** A window is
        drawn before its key is reported, so the watch says it first, and the key that opened it
        comes with the next round of keys: it finds nothing changed and stays silent. By the
        order of things and not by a clock: one read took 2.5 seconds on the council window, and
        after F4 Council was said twice (measured 12 December 2026 on Harold)."""
        before, told = (self.window, [line['say'] for line in self.lines]), self.told
        self.refresh(asked=True, quiet=True)
        same = (self.window, [line['say'] for line in self.lines]) == before
        if self.lines and not (same and told):
            speech.output(self.said())
        self.tell_arrived()
    def top_bar(self) -> tuple[list[reading.Line], topwindow.Ground]:
        """With no window open the reader stands in the top bar: every warning and request a
        click reaches, one line each, and Enter opens it (`notices.Watch.bar`). That is where a
        request waits that was announced and left for later."""
        found, nodes = self.watch.bar()
        if not found:
            return [], (nodes, {}, {})
        needed: list[int] = []
        for _, icon in found:
            while icon in nodes:
                needed.append(icon)
                icon = nodes[icon][5]
        ground = (nodes, onscreen.scales_for(needed),
                  widgettree.class_map(self.pid, {a: nodes[a][0] for a in needed}))
        lines: list[reading.Line] = []
        for say, icon in found:
            line: reading.Line = {'say': say, 'explain': None}
            if icon:
                line['address'], line['tip'] = f'{icon:x}', True
            lines.append(line)
        return lines, ground

    def notice(self, notice: notices.Notice) -> None:
        """Something came by itself. A window the game shows is read from its top, as on a key;
        a request stops the clock and is said between the lines, like a toast, so the place you
        stand on does not move; a court event and a line in the feed are said the same way."""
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

    def move(self, step: int) -> None:
        """One unit further, or nothing at all at the ends."""
        goal = self.at + step
        if not self.lines or goal < 0 or goal >= len(self.lines):
            return
        self.at = goal
        self.claim()
        speech.output(self.said())

    def jump(self, step: int) -> None:
        """Ctrl+down: the first line of the next group. Ctrl+up: the first line of this group, and
        from there of the one before, as Ctrl with an arrow goes by paragraph elsewhere. Nothing
        at the ends, and nothing is hidden: every line stays reachable with the plain arrows."""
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

    def click(self, address: str, ground: topwindow.Ground, right: bool = False) -> bool:
        """Click a widget of the window that was read, with the right button when `right`, with
        the questions a click asks first; a click that cannot land says why and is not made.

        **The hover point is left where the click put it.** Measured 11 December 2026 on Ghur
        played with the game in front, as a player has it: two seconds after a posted click on a
        check box of the settings the tooltip root was empty, where a move without a click to the
        same row showed its tooltip, and a tab clicked and then left by a key drew frame 1, where
        a move onto it drew 2. On those two a click needed no move away after it. With the game
        behind another window a posted click has left the tooltip of the clicked point standing
        over the next button (`brief\\invoer.md`), so this is not settled for every widget.
        """
        why = click.press(int(address, 16), *ground, right=right)
        if why:
            speech.failure(wording.say('where_click'), wording.say('not_clickable', why=why),
                           wording.say('not_clickable_remedy'))
            return False
        time.sleep(OPENS)       # the game acts on a posted click a frame later, and then lays out
        return True

    def press(self) -> None:
        """Enter: a click on the control of the line, or on its own widget; then the line again.

        The line is read again from the game and said, so what is heard is what the click did: a
        check box says its new state. When the click opened another window, that window is read
        from its top, as on any key.
        """
        if not self.lines or self.ground is None:
            return
        line = self.lines[self.at]
        address = (line.get('act') or {}).get('press') or line.get('address')
        # An item opened under its row is not there after the window is read again: the row is.
        if address and self.click(address, self.ground):
            self.refresh(asked=False, stay=line.get('within', self.at))

    def context(self) -> None:
        """Shift+F10 or the Applications key: a right click, as in Windows, on what the gui files
        give a right click nearest to the line (`reading.right_target`) - the portrait beside a
        name, whose right click opens the interactions of that character, or a coat of arms. The
        window it opens is read from its top, as after Enter."""
        if not self.lines or self.ground is None:
            return
        address = self.lines[self.at].get('right')
        if not address:
            speech.output(wording.say('no_right_click'))
            return
        if self.click(address, self.ground, right=True):
            self.refresh(asked=False, stay=self.at)

    def adjust(self, step: int) -> None:
        """Left or right: a slider one step down or up, a dropdown one entry back or on.

        A slider is stepped with the game's own button at that end. A dropdown has to be opened to
        know its entries, so its button is clicked, the entries are read, and the one before or
        after the choice is clicked, which sets it and shuts the list; at either end the choice
        itself is clicked, which only shuts it, and nothing is said.
        """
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
        """Right on a row that holds a list - a category of the menu of interactions, "Diplomacy, 4
        interactions" - puts its items under it as lines and says the first; Left on such a row or
        one of its items takes them away again and says the row. As a tree view in Windows; one
        row is open at a time, so opening another closes the one before."""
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

    def tip(self, line: reading.Line) -> tooltip.Tip:
        """The tooltip the game itself shows for the widget of this line (`tip_on`)."""
        return self.tip_on(line.get('address'), line.get('hover', False))

    def tip_on(self, address: str | None, hover: bool = False) -> tooltip.Tip:
        """The tooltip the game itself shows for this widget of the window, or nothing: no widget,
        a click would not reach it, so neither does the hover point, or the game is not in front
        (`tooltip.at`). `hover`: the widget appears when the mouse enters it (`widgets.appears`)."""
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
        return tooltip.at(self.game, *click.middle(address, nodes, onscreen.scales_for(chain)))

    def place(self) -> tuple[str | None, str | None, int]:
        """Where the reader stands: the window, by its first line, and the line in it. Leaving
        the help or the map grid comes back to it, when the same window is still on top."""
        return self.window, self.lines[0]['say'] if self.lines else None, self.at

    def said(self) -> str:
        """What the line the reader stands on says. A line whose widget shows no text, an icon
        of the top bar, says its tooltip, which is all the game tells about it; while that
        cannot be read it says what kind of thing it is."""
        self.explaining = None      # the line is said again: the explain key starts over on it
        self.locating = None        # and so does the place key
        line = self.lines[self.at]
        if line.get('tip'):
            named = tooltip.title(self.tip(line))
            if named:
                # its title in the place of the words that stood in for it; the rest waits for the
                # explain key
                return line['say'].replace(line.get('shown', line['say']), named, 1)
        return line['say']

    def raw(self, line: reading.Line) -> str:
        """The text of this line as memory holds it, with its links, or '' where its widget shows
        no text of its own."""
        address = line.get('address')
        if not address or self.ground is None:
            return ''
        if self.ground[2].get(int(address, 16)) not in widgettree.TEXT_CLASSES:
            return ''       # on any other widget the text field is the neighbour's
        return widgettree.strings([int(address, 16)], self.game.fields['text']).get(int(address, 16), '')

    def links(self, line: reading.Line) -> list[str]:
        """The concepts the text of this line links to, read from memory, where the links are."""
        return concepts.named(self.raw(line))

    def where(self) -> None:
        """Ctrl+M: where the place the line names lies, from the player's capital (`places`):
        its direction, how far and how many days. **Ctrl+M again, on the same line, goes on
        through what else the map says of it**, one sentence a press - its de jure titles, its
        land neighbours, the water it borders - and through the next place the line names.
        Nothing after the last, as with the concepts of the explain key. The map is built at the
        first press, which takes seconds.

        **Where the line names no place itself, the game's tooltip may:** on a character it says
        where the character is, "Located in Middle Seaxe", for a courtier in a list as much as for a
        lord. So the tooltip of the line is asked, and then that of what takes a right click beside
        it, the portrait of a name whose own text lets the mouse through (`Places.in_tooltip`).

        **A faith, a rite or a culture the line links to** is told by its counties (`tallies`).
        **On the map grid** a line names the places of its cell (`grid.Grid.told`)."""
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

    def tooltip_places(self, line: reading.Line) -> list[places.Named]:
        """The places the game's tooltip names, on the widget of the line and then on what takes
        a right click beside it, the portrait of a name: "Located in Middle Seaxe"."""
        for address in (line.get('address'), line.get('right')):
            found = self.map_atlas().in_tooltip(self.tip_on(address).raw) if address else []
            if found:
                return found
        return []

    def explore(self) -> None:
        """Ctrl+Shift+M: the map as a grid, a cell a step (`grid`), opened at the first place the
        line names, as the place key finds it, or else at the player's capital, or else at the
        middle of the map. Shift with an arrow walks one cell, Ctrl+Shift with an arrow five; a
        cell says where it lies from the cell of the capital, or for a player who holds none from
        where it opened (`grid.position`), and what lies in it, and its lines are its landmarks,
        each told by the place key. Pressed again, or any key of the game, leaves it for what was
        read before, as the help does."""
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
        """What the place key says of the faiths, rites and cultures this line names; where the
        counties are not derived for this build of the game it says so once and goes on."""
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

    def explain(self) -> None:
        """Ctrl+right: the tooltip the game itself shows for this line; where it shows none, the
        one the gui files predict, when that is a sentence and not a sum. **Ctrl+right again, on
        the same line, goes on through the concepts** that the line and its tooltip link to,
        one a press, each with its name and what the files say it means - the tooltip a sighted
        player gets by resting the pointer on the word (her demand of 17 November 2026). Nothing
        after the last one.

        **The game's own tooltip goes first** (measured 12 December 2026 on Harold: an icon of
        the top bar gave its tooltip 0.13 second after the move, nine of nine). It is what a
        sighted player reads, with the numbers filled in.

        **A tooltip hangs on the button and not on the text inside it**, so the prediction looks
        up the chain; measured over the harvest on 20 September 2026, one unit in five has one
        that way and two hundred of those sit one single level up. Where the sentence has gaps
        in it the game is adding something up, so that is not read out as a skeleton full of
        holes.
        """
        if not self.lines:
            return
        place = (self.window, self.at)
        if self.explaining == place:
            while self.heard < len(self.terms):
                found = concepts.explained(self.terms[self.heard], labels.words_table())
                self.heard += 1
                if found:
                    speech.output(wording.say('concept', name=found[0],
                                              explanation=found[1] or wording.say('concept_only_in_game')))
                    return
            return
        line = self.lines[self.at]
        shown = self.tip(line)
        self.explaining, self.heard = place, 0
        self.terms = tuple(dict.fromkeys([*self.links(line), *shown.named]))
        if shown.lines:
            speech.output(', '.join(shown.lines))
        elif line['explain']:
            speech.output(line['explain'])
        else:
            speech.output(wording.say('no_tooltip'))
    def help(self) -> None:
        """Ctrl+F1: help for the window on top, as lines to step through like any window - what
        it is, the keys of the game that work in it, and the keys of the reader (her decisions of
        8 November and 11 December 2026). Ctrl+F1 again leaves it, and so does any key of the
        game, which acts on the window underneath as always. **Escape among them:** it stays the
        game's everywhere, also in the help, because the game needs it for its pause menu (her
        decision, 13 December 2026); from 12 December it was the reader's while the help stood.

        **The keys of the game are those of the buttons that are drawn now**, each by the name
        of its button (`buttons.keyed_buttons`): the game holds the shortcut in the button, and a
        key works only where its widget is drawn. So a window a patch brings has its help too,
        and nothing is looked up in a report of a key round. On the bare screen they are the keys
        of the main screen (`main_screen_keys`). **The keys of the reader come from
        `keys.json`**, the file it claims them from."""
        if self.helping:
            self.refresh(asked=True, stay=self.returning[2])
            return
        if self.cursor is None:
            self.returning = self.place()
        if self.window is None or self.window == MAP or self.record is None:
            title = wording.say('help_bare_screen')
            game, self.ground = main_screen_keys(self.game, self.tables)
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
        lines += [{'say': wording.say('help_key', keys=hotkeys.spelled(key['key']), does=does(key)), 'explain': None}
                  for key in KEYS]
        self.helping = True
        self.lines, self.at, self.stops = lines, 0, stops
        self.claim()
        speech.output(self.said())

    def toggle(self) -> None:
        self.on = not self.on
        self.claim()
        speech.output(wording.say('reader_on' if self.on else 'reader_off'))
        if self.on:
            self.refresh(asked=True)


def keys_waiting(answer: str) -> list[int]:
    return [int(line.split('\t')[1]) for line in answer.split('\n') if line.startswith('key\t')]


def loop(reader: Reader) -> None:
    """Every key the game receives comes past here, swallowed or not, because the hook sits in the
    game's own window procedure and reports before it decides.

    That is what makes a watcher over the windows unnecessary: the screen does not change by itself
    because somebody pressed something, so a key that is not ours means what we are holding may be
    stale, and the answer is to read again. A modifier going down is no such key: nothing in the
    game is bound to one alone, so it is passed over and the place in the window stays.

    An event is the exception, because it arrives while nobody touches anything. That is what the
    layer counts are for, and they cost one question a round.

    **The key arrives before the game has acted on it**, so what is read right away is a window
    in the middle of its layout: `topwindow.live` waits until the window on top stands still
    (`livewindow.record`). Two things that wait does not cover, both measured 9 December 2026 on
    Ghur played: a window can take a quarter of a second to be drawn at all (`trade_window`, its
    first opening), which the walk of the whole tree before the flag read outlasts today; and
    the character finder fills its list up to two and a half seconds after it opened, with over
    a second of rest in between, so its first read holds the filters without the characters.
    """
    while True:
        pressed = keys_waiting(channel.ask(f'waitkey {int(POLL)}', timeout=POLL / 1000.0 + 30))
        stale = False       # a key of the game went by and the window is not read again yet
        for code in pressed:
            if code & 0xFF in MODIFIER_KEYS:
                continue
            if speech.ECHO is not None:
                print(f'{time.strftime("%H:%M:%S")} key: {code}', file=speech.ECHO, flush=True)
            key = BOUND.get(code)
            if key and key['action'] == 'toggle':
                reader.toggle()
                stale = False
            elif not reader.on:
                continue
            elif key is None and code in reader.own and not reader.helping:
                reader.own_key(code)
                stale = False
            elif key is None:
                stale = True
            else:
                if stale:
                    reader.game_key()
                    stale = False
                if 'step' in key:
                    getattr(reader, key['action'])(key['step'])
                else:
                    getattr(reader, key['action'])()
        if stale:
            reader.game_key()
        reader.told = False
        if not reader.on:
            continue
        said = reader.toast()
        if said and said != reader.toast_said:
            speech.output(said)
        reader.toast_said = said
        now = reader.counts()
        if now != reader.counted:
            moved = sorted(reader.layers[a] for a in now if now[a] != reader.counted.get(a))
            print('layer changed: {}'.format(', '.join(moved)), flush=True)
            # Read again, and say it only when it is another window or other lines: with debug
            # mode a second layer grows for the same event, which was said twice.
            reader.notice(notices.Notice('window', ''))
        for notice in reader.watch.poll():
            print(f'notice: {notice.kind} {notice.text}', flush=True)
            reader.notice(notice)


def give_back() -> None:
    """The game gets every key back. This runs before anything is said about why."""
    channel.ask('swallow')
    channel.ask('keys off')


def main() -> None:
    """python -m product.reader <pid> [--echo] [--mute]

    `--echo` also writes every line the reader says, and every key it is handed, to this
    process's output, each with its clock: a session reads there what a player hears, while real
    keys go to the game (`speech.ECHO`). `--mute` keeps NVDA silent meanwhile. Both are the
    research side's; a player's version has neither."""
    pid = int(sys.argv[1])
    if '--echo' in sys.argv:
        speech.ECHO = sys.stdout
    if '--mute' not in sys.argv:
        speech.aloud()
    # The start is inside the watch too: a derivation that stopped ended the reader without a word,
    # while the player waited for its question (measured 21 November 2026 on 1.21.0.3).
    try:
        reader = Reader(pid)
        channel.ask('keys on')
        reader.claim()
        print(f'reader ready on pid {int(pid)}: F12 switches it on, up and down step through the window', flush=True)
        print(f'watching {len(reader.toasts)} toast container(s)', flush=True)
        print(f"watching {len(reader.layers)} layers: {', '.join(f'{reader.layers[a]} {count}' for a, count in sorted(reader.counted.items(), key=lambda pair: reader.layers[pair[0]]))}", flush=True)
        loop(reader)
    except channel.Gone:
        print('the game has ended, and so has the reader', flush=True)
    except BaseException as trouble:
        give_back()
        speech.failure(wording.say('where_reader'), wording.say('reader_stopped', trouble=type(trouble).__name__),
                       wording.say('reader_stopped_remedy'))
        raise


if __name__ == '__main__':
    main()
