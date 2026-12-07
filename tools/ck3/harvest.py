r"""Phase 1 of the sweep: harvest one window at a time, raw.

Phase 0 said which window can be opened by which route; this one records what is inside. Per
window: open it, wait until the flag says it is drawn, write down every widget with every field -
including the ones nothing uses today - take a capture and run the recogniser over it, close it,
and check that the state before it returns.

**Raw material, not conclusions.** Whatever gets interpreted here is interpreted once, by today's
understanding, and a second pass would need the game running again. Numbers are cheap to store and
expensive to re-measure.

**Four stop conditions, all measurable**, because a round of two hundred windows that goes wrong in
the middle is worse than one that stops: too little free memory, a channel that stops answering, a
state that does not come back, and the player being moved to another character. A window that will
not open is recorded with its reason, and the round goes on. The state one matters most - if something stays open, every later
measurement is contaminated. The player one is the quiet one: a mod event can move the player
mid-round, and nothing about the tree says so - the date is right, the windows are there, and
every window after it is harvested from somebody else's game.

Resumable: what is already on disk is skipped, so a stopped round continues where it left off.

**The console is shut for the length of every capture.** It is the route most of these windows are
opened by, and while it stands open it is drawn over the left third of the screen. The tree does
not notice; the recogniser does, and it says nothing about it. Every record therefore also carries
how many of its own text boxes the recogniser read back, so a blind capture shows up in the first
ten windows of a round instead of in the analysis a day later.

**Three routes, and they do not yield the same thing.** A shortcut and a click open a window the
way a player does, with its data context; `GUI.CreateWidget` builds the shape and the captions and
no data. With `--click` the round takes its openers from `reports\openers.json` instead of the
phase 0 map and clicks each button where the live tree puts it now. Neither the shortcut nor the
click route needs the console, and neither does the chain below, so a round along any of them runs
without `-debug_mode`.

Usage:  python -m tools.ck3.harvest <pid> [--click | --chain] [<window or view> ...]

With `--chain` the round takes its routes from `openers.chain_routes`: a window, or a view whose
window is not on disk, reached by pressing a button inside a window this round can open itself.
"""
import ctypes
import json
import os
import pathlib
import re
import sys
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Literal, TypedDict

from tools import ocr, paths, terminal, windowgrab
from tools.ck3 import channel, derive, guimap, model, onscreen, pairing, widgettree, windowmap

if TYPE_CHECKING:
    # openers imports this module, so only the checker may see it.
    from tools.ck3 import openers

OUT = paths.HARVEST
MAP = os.path.join(paths.REPORTS, 'windows.json')
OPENERS = os.path.join(paths.REPORTS, 'openers.json')
FREE_MEMORY_FLOOR = 2.0          # gigabytes of physical memory left free; a round stops below it
OPEN_TRIES = 3
# The window of a message shown as a popup: it pauses, with the icon of a stop by hand (`unpaused`).
MESSAGE = 'window_message_popup'


class Header(TypedDict):
    """What every record of one round shares: when, which build, which game, which derivation."""
    measured: str
    exe: str
    game_date: str | None
    baseline: list[str]
    player: int
    player_name: str | None
    fields: dict[str, int]


class Recognised(TypedDict):
    """One line the recogniser read: its rectangle in the capture, and the text."""
    rect: list[int]
    text: str


class Capture(TypedDict):
    """The window as pixels, and what the recogniser read in it."""
    capture: str
    size: list[int]
    recognised: list[Recognised]


class Record(Header, Capture):
    """One harvested window, as `harvest\\<window>.json` keeps it. `views` holds every view whose
    name is no window name that a press was seen to bring this window up along (`reached_views`)."""
    window: str
    opened: Literal[True]
    attempts: int
    file: str | None
    route: str
    views: list[str]
    address: str
    widgets: int
    tree_size: int
    seconds: float
    tree: list[pairing.Harvested]
    boxes: int
    confirmed: int
    offscreen: int


class ChainRecord(Record):
    """A window a chain route reached, and what came up with it."""
    opened_with: list[str]


class Refused(TypedDict):
    """A window that did not open, and whether the state came back after it."""
    window: str
    opened: Literal[False]
    state_returned: bool
    reason: str


class _Memory(ctypes.Structure):
    _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong),
                ('total', ctypes.c_ulonglong), ('free', ctypes.c_ulonglong),
                ('total_page', ctypes.c_ulonglong), ('free_page', ctypes.c_ulonglong),
                ('total_virtual', ctypes.c_ulonglong), ('free_virtual', ctypes.c_ulonglong),
                ('extended', ctypes.c_ulonglong)]


def free_memory() -> float:
    """Free physical memory in gigabytes, straight from Windows."""
    status = _Memory()
    status.length = ctypes.sizeof(_Memory)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return float(status.free / (1024.0 ** 3))


def game_date(nodes: widgettree.Nodes) -> str | None:
    """The date the game is showing, from the widget that carries it.

    The widget is called `date_text_sp`, measured 24 August 2026 by looking for the one text in the
    tree carrying a month name - exactly one widget does. Guessing at `date` finds nothing, and
    then the pause check silently has nothing to compare.
    """
    for k in nodes.values():
        if k[6] == 'date_text_sp' and k[7]:
            return widgettree.strip_markup(k[7])
    return None


def running(nodes: widgettree.Nodes) -> bool:
    """Is the clock running? The first child of `pause_play_icons` is the pause icon, drawn only
    while it runs."""
    bar = next(a for a, k in nodes.items() if k[6] == 'pause_play_icons')
    return bool(onscreen.shown(nodes, [next(a for a, k in nodes.items() if k[5] == bar)]))


def stopped_by_hand(nodes: widgettree.Nodes) -> bool:
    """Is the clock stopped the way a space stops it? An event stops it as well, but only until it
    is answered: with this tool gone and an event standing, answering it let the clock run eight
    months (measured 5 November 2026 on Harold). The icon drawn while it stands by hand is the second
    child of the widget two levels above `tutorial_highlight_bottom_right_bar`: a space turned it on
    and off, also with an event standing, which kept the clock stopped (measured the same day).

    **A message that pauses shows the same icon**, with nothing pressed, and that pause is not by
    hand: shutting the message starts the clock, and so does a space while it stands. A message that
    comes while the clock already stands by hand leaves it standing when it shuts (measured
    7 November 2026 on Harold)."""
    named = next(a for a, k in nodes.items() if k[6] == 'tutorial_highlight_bottom_right_bar')
    bar = nodes[nodes[named][5]][5]
    return bool(onscreen.shown(nodes, [[a for a, k in nodes.items() if k[5] == bar][1]]))


def unpaused(game: windowmap.Game) -> str | None:
    """Why the clock cannot be trusted to stand through a round, or None when it can. Measured, not
    assumed - a running clock makes the round unrepeatable and can kill the character halfway through.

    A date that stands is not enough: a message that pauses holds it with the icon of a stop by
    hand, and the Escape that brings a round to its bare screen shuts the message and starts the
    clock; an event holds it until it is answered (`stopped_by_hand`). So no message may stand, the
    clock has to be stopped by hand, and then the date has to stand. Five hand routes on Vitale
    Faliero each began on a date a message held, and ran through two and a half game years between
    them (measured 3 December 2026)."""
    seconds: float = 6.0
    nodes, _, drawn = game.state()
    first = game_date(nodes)
    if first is None:
        raise SystemExit('no date widget in the tree: this needs a loaded game, and without it '
                         'there is no way to tell whether the clock is running')
    if MESSAGE in drawn:
        return 'a message stands, which holds the clock only until it is shut: shut it, then pause the game'
    if not stopped_by_hand(nodes):
        return 'the clock is not stopped by hand: pause the game first'
    time.sleep(seconds)
    if first != game_date(game.tree()):
        return 'the date moves: pause the game first'
    return None


def paused(game: windowmap.Game) -> bool:
    return unpaused(game) is None


def require_pause(game: windowmap.Game, where: str = '') -> None:
    """Stop with a sentence unless the clock stands for a round (`unpaused`); `where` says after
    what, in a round that asks between its windows."""
    why = unpaused(game)
    if why:
        raise SystemExit(f"{where + ': ' if where else ''}{why}")


def header(game: windowmap.Game, baseline: set[str]) -> Header:
    """What every record of one round shares, read now: when, the build, the date, the bare
    screen, the player and the derivation."""
    player, player_name = model.player(game.pid)
    return {'measured': time.strftime('%Y-%m-%d %H:%M'), 'exe': derive.build_key(),
            'game_date': game_date(game.tree()), 'baseline': sorted(baseline),
            'player': player, 'player_name': player_name,
            'fields': {k: v for k, v in game.fields.items() if isinstance(v, int)}}


def subtree(nodes: widgettree.Nodes, root: int) -> list[tuple[int, int, int]]:
    """Every widget below this window, breadth first, with the depth and the sibling index kept.

    **Do not sort the children.** The order the engine keeps them in is the draw order, and it is
    the only thing that says which of two drawn widgets lies on top - the rule that decides which
    of a stack of event windows is the one to read. It arrives here for free: the channel walks the
    child list in the engine's own order and `widgettree.widgets` keeps the lines in that order, so
    the children of a parent come out of `nodes` already sorted the way the game holds them.

    This used to sort by address, which throws that away and replaces it with the order the objects
    happen to sit in memory. Measured 26 August 2026: two instances of the same header template came
    out with their buttons in a different order, and a comparison against the gui files scored 69
    per cent where the truth is either near zero or near one hundred. Address order correlates with
    build order without being it, which is the worst kind of wrong - it looks like a result.

    No depth limit: every widget has one parent and the walk starts at the window, so it ends by
    itself, and a limit of 40 left anything deeper out without a word.
    """
    children: dict[int, list[int]] = {}
    for address, k in nodes.items():
        children.setdefault(k[5], []).append(address)
    out: list[tuple[int, int, int]] = []
    todo = [(root, 0, 0)]
    while todo:
        address, depth, index = todo.pop(0)
        out.append((address, depth, index))
        todo.extend((child, depth + 1, position)
                    for position, child in enumerate(children.get(address, [])))
    return out


def widget_record(nodes: widgettree.Nodes, address: int, depth: int, index: int, scales: onscreen.Scales,
                  classes: dict[int, str | None], flags: dict[int, int],
                  alphas: dict[int, float]) -> pairing.Harvested:
    """One widget, with every field this project can read - also the ones nothing uses yet.

    **Text from a text box or an input field.** The offset that holds the shown string belongs to
    `Textbox`; on most other classes it lands on something else and comes back as unreadable bytes
    that look like a reading error. Measured 24 August 2026 with a search per widget class for a text
    offset, which found one for `Textbox` and for no other class.
    **`Editbox` was a false negative, and the reason is worth keeping.** That search looked for
    where text *sits*, and an input field nobody has typed into holds nothing, so there was nothing
    to find - an instrument that cannot see a positive result. Measured again on 20 September 2026
    by posting `Zqx` into the character finder's search field and looking for it in the widget's
    own bytes: it sits at the same offset as ordinary widget text, with its length sixteen bytes
    on. So what a player typed is readable, and it reads like any other text.
    Other classes still get null here, with their class recorded, rather than
    noise that a later pass would have to learn to distrust.

    `index` is the widget's place among its parent's children, written down rather than left to the
    order of the records, so that a reader of this file cannot lose it by sorting.
    """
    _vtable, x, y, width, height, parent, name, text = nodes[address]
    screen_x, screen_y = onscreen.screen_pos(nodes, address, scales)
    drawn_width, drawn_height = onscreen.screen_size(nodes, address, scales)
    own, above = scales[address]
    kind = classes[address]
    return {'address': f'{address:x}', 'parent': f'{parent:x}', 'depth': depth, 'index': index,
            'class': kind, 'name': name, 'text': text if kind in widgettree.TEXT_CLASSES else None,
            'own_rect': [x, y, width, height],
            'screen_rect': [screen_x, screen_y, drawn_width, drawn_height],
            'scale': [own, above], 'alpha': alphas.get(address),
            'state': flags.get(address),
            'clipped': onscreen.is_clipped(nodes, address, scales, classes)}


def capture(pid: int, name: str) -> Capture:
    """The window as pixels, plus everything the recogniser reads in it, with positions.

    A capture smaller than the drawing area of this run is refused: on 7 December 2026 six of 26
    came back at 1280x800, the top left of the game with a strip of its title bar, while the tree
    stood at 1920x1200 - so everything right of 1280 or below 800 counted as off screen."""
    image, width, height = windowgrab.grab(pid)
    if (width, height) != onscreen.drawing_area():
        raise SystemExit(f'the capture of {name} is {width}x{height} where the drawing area is '
                         f"{'x'.join(map(str, onscreen.drawing_area()))}, so it is not kept")
    path = os.path.join(OUT, name + '.jpg')
    image.convert('RGB').save(path, 'JPEG', quality=70)
    lines = ocr.read_image(image)
    return {'capture': os.path.basename(path), 'size': [width, height],
            'recognised': [{'rect': [line[0], line[1], line[2], line[3]], 'text': line[4]}
                           for line in lines]}


def _flat(text: str) -> str:
    return re.sub(r'[^a-z0-9]', '', text.lower())


def confirmed(tree: list[pairing.Harvested], lines: list[Recognised],
              size: list[int]) -> tuple[int, int, int]:
    """(text boxes that should be on screen, how many the recogniser reads back, how many lie
    outside the drawing area).

    The second witness, measured while the round runs rather than a day afterwards. That is not
    tidiness: the round of 24 August 2026 was harvested with the debug console standing open over
    x 0 to 424, so every capture was blind on the left third of the screen. Nothing said so, and
    `character_window` - which sits exactly there - came out of it with 0 of its 33 text boxes
    confirmed while windows on the right side sat above 80 percent. A number in every record makes
    that visible in the first ten windows instead of in the analysis afterwards.

    **A box outside the drawing area is not a miss and is counted apart.** A window built by
    `GUI.CreateWidget` is not laid out where a player would see it, and a good part of one hangs
    over the edge; the recogniser cannot read what is not on the picture, so counting those as
    failures measures the console route rather than the recogniser. Measured 26 August 2026 over
    178 windows: 152 of the 1413 boxes lay outside, and taking them out moves the score from
    1191 of 1413 to 1156 of 1261.

    Not a stop condition, because zero is a legitimate answer: a window built by `GUI.CreateWidget`
    can be drawn without its labels ever reaching the screen. What it is, is a number that can be
    compared - between windows, between rounds, and against the next patch.
    """
    width_limit, height_limit = size
    by_address = {w['address']: w for w in tree}
    boxes = seen = offscreen = 0
    for w in tree:
        if w['class'] not in widgettree.TEXT_CLASSES or not w['text'] or w['clipped']:
            continue
        want = _flat(widgettree.strip_markup(w['text']))
        x, y, width, height = w['screen_rect']
        if not want or width <= 0 or height <= 0:
            continue
        # A hidden box is no more a miss than one at alpha zero.
        if not onscreen.shown_in_record(w, by_address):
            continue
        if x < 0 or y < 0 or x + width > width_limit or y + height > height_limit:
            offscreen += 1
            continue
        boxes += 1
        for line in lines:
            lx, ly, lw, lh = line['rect']
            if lx < x + width and x < lx + lw and ly < y + height and y < ly + lh:
                got = _flat(line['text'])
                if got and (got in want or want in got):
                    seen += 1
                    break
    return boxes, seen, offscreen


def click_routes(windows: dict[str, windowmap.Route]) -> dict[str, windowmap.Route]:
    """Window -> the button that opens it, from `reports\\openers.json`.

    The third route, and the only one that gives a window its data. `GUI.CreateWidget` builds the
    shape and the captions but no data context, which is the whole of the difference measured on
    26 August 2026: 7.4 text boxes per window through the console against 23.7 through a key.

    Two things come out of the openers file rather than out of a rule. Which window a button really
    opens - `education_button` opens `inventory_view`, which no name would have told you. And where
    the button can be reached from: `found_in` says either the bare screen or the window it sits
    in, and that window is opened first, by its shortcut.
    """
    out: dict[str, windowmap.Route] = {}
    for row in measured_buttons():
        for name in row.get('opens') or ():
            if name in out:
                continue
            route: windowmap.Route = {'click': True, 'button': row['widget'],
                                      'file': windows.get(name, {}).get('file'), 'drawn': True}
            if row['via'] == 'onclick' and row['target'] not in windows:
                route['view'] = row['target']
            if row['found_in'].startswith('in '):
                inside = row['found_in'][3:]
                key = (windows.get(inside) or {}).get('shortcut')
                if not key:
                    continue
                route['first'] = (inside, key)
            out[name] = route
    return out


def open_window(game: windowmap.Game, name: str, row: windowmap.Route,
                baseline: set[str]) -> tuple[widgettree.Nodes | None, int]:
    """Open one window along the route phase 0 found for it, and prove it is drawn.

    Waits on the flag, never on the clock: a window fades in, so a fixed sleep either wastes time
    or measures a window that is not there yet.

    **Poll the one window, not the whole tree - but only where that is allowed.** The first version
    asked `state()` twelve times per attempt and each of those walks all 78,000 nodes, so a window
    that refuses cost a hundred seconds; over a full round that is half an hour of waiting for
    nothing. A shortcut toggles a window object that already exists, so its address can be looked
    up once and its flag read with a single channel question.
    **`GUI.CreateWidget` may not use that shortcut**, and that is measured, not reasoned: it builds
    a *new* object, so polling the address of the parked one that happens to carry the same name
    reports failure while the window is in fact open - `levy_view` harvested fine in the run of
    twenty and then "failed" the moment this optimisation was applied to it. Worse, a false failure
    leaves the created widget standing. So that route keeps polling the tree.
    """
    # Every window object carrying the name, because a parked copy of the same name never flips.
    # Measured 21 September 2026: C opens the character finder and its filter together, and
    # watching only the first object called `character_filter_window` saw nothing open.
    candidates: list[int] = []
    shortcut = row.get('shortcut')
    if shortcut:
        nodes = game.tree()
        candidates = [a for a, k in nodes.items() if k[6] == name and k[0] in game.window_classes]
    # Phase 0 already tried every window once. Where it saw nothing drawn, three attempts buy
    # nothing and cost a minute each, so those get one - which over a full round is the difference
    # between ten minutes and half an hour of proving the same negative.
    tries = OPEN_TRIES if row.get('drawn') else 1
    for attempt in range(1, tries + 1):
        if shortcut:
            windowmap.press(shortcut)
            for _ in range(14):
                time.sleep(0.6)
                if onscreen.shown(nodes, candidates):
                    return game.tree(), attempt
        elif row.get('click'):
            # The parent window first, and only if it is not already standing: its shortcut is a
            # toggle, so sending it a second time shuts the very window the button sits in.
            first = row.get('first')
            if first:
                parent, key = first
                for _ in range(10):
                    _, _, drawn = game.state()
                    if parent in drawn:
                        break
                    windowmap.press(key)
                    time.sleep(1.2)
                else:
                    continue
            # Clicked where the live tree puts the button now, never at the point stored in the
            # openers file: that point belongs to the resolution it was measured at (1600x900 until
            # 1 September 2026), and a posted click lands on whatever lies there today.
            # Imported here because openers imports this module, and quit_game imports openers.
            from tools.ck3 import quit_game
            nodes = game.tree()
            classes = widgettree.class_map(game.pid, {a: k[0] for a, k in nodes.items()})
            refused = quit_game.press(nodes, onscreen.scales_for(list(nodes)), classes, row['button'])
            if refused:
                print(f'   {name}: {refused}')
                continue
            for _ in range(6):
                time.sleep(1.0)
                nodes, _, drawn = game.state()
                if name in drawn - baseline:
                    return nodes, attempt
        elif row.get('event'):
            # The console only fires it; the game shows it in its own window, with its data.
            game.command(f"event {row['event']}")
            game.set_console(False)
            for _ in range(10):
                time.sleep(1.0)
                nodes, _, drawn = game.state()
                if name in drawn - baseline:
                    return nodes, attempt
        else:
            game.command('GUI.CreateWidget {} {}'.format(row['file'], name))
            for _ in range(5):
                time.sleep(1.0)
                nodes, _, drawn = game.state()
                if name in drawn - baseline:
                    return nodes, attempt
    return None, tries


def close_window(game: windowmap.Game, row: windowmap.Route, baseline: set[str]) -> bool:
    """Shut it again and wait until the state before it is back. Anything left open contaminates
    every window after this one, which is why this is a stop condition and not a warning.

    **A question of the game is answered yes**, as `quit_game.escape_to` does: the activity planner
    asks whether its plan may go, and Escape says no and keeps it standing (Rimbert's council,
    23 October 2026; her yes to answering while testing, the same day).

    An event shuts only on an answer (`answer_event`)."""
    from tools.ck3 import quit_game  # it imports openers, which imports this module
    limit: int = 12
    shortcut = row.get('shortcut')
    for attempt in range(limit):
        # The shortcut once, and Escape after that. Pressing a toggle in every round reopens what
        # Escape just shut - with a key that opens two windows at once the loop never ends.
        if shortcut:
            if attempt == 0:
                windowmap.press(shortcut)
        elif row.get('event'):
            if attempt == 0:
                answer_event(game, baseline)
        elif not row.get('click'):
            game.command('GUI.ClearWidgets')
        # The click route closes on Escape alone, at the foot of this loop, and that key is only
        # ever sent while something is still standing - with nothing open Escape opens the pause
        # menu, which is the state it was meant to clear.
        time.sleep(1.2)
        nodes, _, drawn = game.state()
        if drawn == baseline:
            return True
        if quit_game.QUESTION in drawn:
            classes = widgettree.class_map(game.pid, {a: k[0] for a, k in nodes.items()})
            if quit_game.press(nodes, onscreen.scales_for(list(nodes)), classes, 'accept_button') is None:
                continue
        channel.ask('sendkey 27')
    return False


def answer_event(game: windowmap.Game, baseline: set[str]) -> None:
    """Press the first option of every window standing that the baseline does not have.

    **An event shuts only on an answer**; Escape leaves it standing. Shift and a number does not
    reach every event window: the anonymous letter declares no shortcut on its option and stayed
    open (measured 27 October 2026 on Ghur played). So the option is pressed where it stands, as a
    click would. That answer changes the game, so fire an event whose first option does little,
    such as the game's own `debug.1000` to `debug.1006`, and reload the save after a round.
    """
    from tools.ck3 import openers  # openers imports this module
    tables = guimap.tables()
    for window in sorted(game.state()[2] - baseline):
        openers.press_toward(game, window, openers.Goal('call', 'EventOption.Select'), tables)


def drawn_one(nodes: widgettree.Nodes, candidates: list[int], name: str) -> int:
    """Of several window objects carrying the same name, the one that is actually drawn.

    `GUI.CreateWidget` builds a *new* object while the parked one keeps its name, so the tree holds
    two of them. Taking whichever comes first harvests the empty shell, and the whole window then
    looks like it contains nothing. Measured 24 August 2026 on `army_window`: two objects, both 292
    widgets; the parked one at flag 0x24 carried no text at all and the drawn one at flag 0x00
    carried Army, Always Raid and Commander. A whole round of 178 windows was taken from the wrong
    side of that fork before this was noticed. On 1.20.0.3 the parked one carries 0x18 with alpha
    zero and the new one 0x00, measured 3 October 2026. Drawn is `onscreen.shown`.
    """
    if len(candidates) == 1:
        return candidates[0]
    drawn = list(onscreen.shown(nodes, candidates))
    if len(drawn) == 1:
        return drawn[0]
    if not drawn:
        raise SystemExit(f'{name}: {len(candidates)} objects carry this name and none of them is drawn')
    raise SystemExit(f'{name}: {len(candidates)} objects carry this name and {len(drawn)} of them are drawn, so which one holds '
                     'the content cannot be decided here')


def settled(game: windowmap.Game, nodes: widgettree.Nodes, address: int) -> widgettree.Nodes:
    """The tree once the window below `address` has stopped moving: two reads half a second apart
    that give every widget of it the same place and size.

    **A window is drawn before its layout has run.** `rite_creation_window`, reached by its chain
    on Ghur played, was recorded with "Marriage Doctrines" at y 389 where the screen had it at 914,
    and the recogniser confirmed 2 of its 41 text boxes; a second later the tree put it at 911, and
    it stayed there (measured 22 October 2026, twice).

    **A widget that never stops is an animation, not a layout.** The icon of an empty building slot
    in a nomad's domicile bobs a few points up and down for as long as the window stands, and that
    stopped a chain round on Saru (measured 12 November 2026). So when every one of the last
    reads moved exactly the same widgets, the window is taken as it stands, and a line says so.
    """
    tries: int = 10
    animated: int = 4

    def places(tree: widgettree.Nodes) -> dict[int, tuple[float, float, float, float]]:
        return {a: tree[a][1:5] for a, _, _ in subtree(tree, address)}

    before = places(nodes)
    moving: list[set[int]] = []
    for _ in range(tries):
        time.sleep(0.5)
        nodes = game.tree()
        now = places(nodes)
        if now == before:
            return nodes
        moving.append({a for a in now.keys() | before.keys() if now.get(a) != before.get(a)})
        before = now
    if all(moved == moving[-1] for moved in moving[-animated:]):
        print(f'   {len(moving[-1])} widgets below {address:x} never stand still: an animation, recorded as it stands')
        return nodes
    raise SystemExit(f'{address:x} was still moving after {tries} reads')


def record_window(game: windowmap.Game, name: str, nodes: widgettree.Nodes, header: Header, route: str,
                  attempts: int, file: str | None, started: float, views: list[str]) -> Record:
    """Everything this project can read of one drawn window, plus a capture. It stays open."""
    windows = [a for a, k in nodes.items() if k[0] in game.window_classes]
    named = [a for a in windows if nodes[a][6] == name]
    address = drawn_one(nodes, named, name)
    nodes = settled(game, nodes, address)
    family = subtree(nodes, address)
    addresses = [a for a, _, _ in family]
    scales = onscreen.scales_for(list(nodes))
    classes = widgettree.class_map(game.pid, {a: k[0] for a, k in nodes.items()})
    # **The byte at that offset is asked of every widget and not only of the windows.**
    # Measured 20 September 2026: it is one state byte with more than one meaning - on a
    # window object zero means drawn, and on a button the low bits mean it cannot be used.
    # Over three windows and 6906 widgets no widget carried those bits without the gui file
    # putting an `enabled` condition on it or on an ancestor.
    flags = onscreen.flags_for(addresses)
    alphas = onscreen.alphas_for(addresses)
    seconds = round(time.time() - started, 1)
    tree = [widget_record(nodes, a, d, i, scales, classes, flags, alphas) for a, d, i in family]
    # The console is how most of these windows were opened, and it is drawn over the left third
    # of the screen while it stands open. Leaving it there costs nothing in the tree and everything
    # in the capture, so it goes away for the length of the picture and comes back exactly as it
    # was - the baseline was taken in one console state and `close_window` compares against it.
    console = game.console_open(nodes)
    if console:
        game.set_console(False, nodes)
    picture = capture(game.pid, name)
    if console:
        game.set_console(True)
    boxes, seen, offscreen = confirmed(tree, picture['recognised'], picture['size'])
    return {**header, 'window': name, 'opened': True, 'attempts': attempts, 'file': file,
            'route': route, 'views': views, 'address': f'{address:x}', 'widgets': len(family),
            'tree_size': len(nodes), 'seconds': seconds, 'tree': tree, **picture,
            'boxes': boxes, 'confirmed': seen, 'offscreen': offscreen}


def harvest(game: windowmap.Game, name: str, row: windowmap.Route, baseline: set[str],
            header: Header) -> tuple[Record | Refused, str | None]:
    """One window, from opening to the state coming back. Returns the record, or a reason."""
    started = time.time()
    nodes, attempts = open_window(game, name, row, baseline)
    if nodes is None:
        # A window that refuses can still have left something standing - a click lands on whatever
        # lies on top of that point, not on the widget it was aimed at, so a miss opens *something*
        # often enough. Putting the state back here is what keeps a miss from contaminating every
        # window after it, and if it cannot be put back that is the round's stop condition.
        came_back = close_window(game, row, baseline)
        return ({'window': name, 'opened': False, 'state_returned': came_back,
                 'reason': f"did not open in {int(attempts)} {'try' if attempts == 1 else 'tries'}"},
                'not opened' if came_back else 'state did not come back')
    route = ('shortcut ' + shortcut if (shortcut := row.get('shortcut'))
             else 'click ' + row['button'] if row.get('click') else 'GUI.CreateWidget')
    record = record_window(game, name, nodes, header, route, attempts, row.get('file'), started,
                           [view] if (view := row.get('view')) else [])
    if not close_window(game, row, baseline):
        return record, 'state did not come back'
    record['seconds'] = round(time.time() - started, 1)
    return record, None


def stop_checks(pid: int, player: int, player_name: str | None, before: str) -> None:
    """The three conditions asked before every window: memory, the channel, and the player."""
    if free_memory() < FREE_MEMORY_FLOOR:
        raise SystemExit(f'stopping: {free_memory():.1f} GB free, below the floor of {FREE_MEMORY_FLOOR:.1f}')
    channel.ask('hello')            # a channel that no longer answers stops the round here
    # The fifth stop condition. Cheap enough to ask every window - six four-byte reads in one
    # question - and it is the only thing that catches a state that has been moved to another
    # character. Measured 29 August 2026: a mod event did exactly that in the middle of a round
    # and nothing said so.
    now, now_name = model.player(pid)
    if now != player:
        raise SystemExit(f'stopping before {before}: the player is no longer {player_name} ({int(player)}) but {now_name} ({int(now)}). '
                         'Everything after this would be measured on somebody else\'s game; '
                         'reload the state and start the round again.')


def came_up(game: windowmap.Game, before: set[str], looks: int) -> tuple[widgettree.Nodes, set[str]]:
    """The tree and the windows drawn beyond `before`, asked once a second until one is there,
    `looks` times at most."""
    for _ in range(looks):
        time.sleep(1.0)
        nodes, _, drawn = game.state()
        if drawn - before:
            break
    return nodes, drawn - before


def chain_press(game: windowmap.Game, source: str, goal: 'openers.Goal', tables: guimap.Tables,
                showing: str | None = None) -> tuple[widgettree.Nodes, set[str], 'openers.Spot | None', str | None]:
    """In `source`, standing open, press what reaches `goal` and wait for what comes up: the tree
    then, the windows the press brought up, the widget pressed, and why nothing was pressed. The
    chain round and the key round both take a chain step here; the caller puts the state back.

    **When nothing that reaches the goal can be pressed, the states that hide it are shown in
    turn** (`openers.unhiding`): the button whose `down` is the hiding condition, or one term of
    it, which is what a
    tab is. The tab keys were tried until 22 October 2026, and the subordinates tab of the
    character window has none. A press that shuts the source ends the try.

    **A right click tries every widget that carries it, in turn, until a window comes up**, all
    from one alignment. In the character window of Ghur played the first seven are empty spouse
    slots and the dead parents and grandparents, where nothing opens, and the eighth, a button on
    the heir's portrait, opens the menu of interactions. That menu stood built before the click and
    was drawn 0.02 to 0.05 seconds after it, six times out of six (measured 29 October 2026), so
    one tree walk a second after the click says a try failed; six walks and a new alignment per
    try cost 21 seconds each. With `showing` a right click goes on past a window that does not show
    that text in a drawn widget (`window_shows`), shut again with Escape, so a name picks one
    character's menu out of a list.
    """
    from tools.ck3 import openers  # openers imports this module
    right = goal.kind == 'right'
    rows = None if right else showing       # a right click is told by what comes up, not by its row
    nodes, _, before = game.state()
    _, reachable, why = openers.reachable_spots(game, source, goal, tables, rows)
    for hidden in [] if reachable else openers.unhiding(source, goal, tables):
        if openers.press_toward(game, source, hidden, tables)[1] is None:
            continue
        # What a press shows can take seconds to become reachable: the rows of the expanded
        # diplomacy in the character window were not 1.4 seconds after its button, and were six
        # seconds after it (measured 7 November 2026 on Harold).
        for _ in range(5):
            time.sleep(1.4)
            nodes, _, before = game.state()
            if source not in before:
                return nodes, set(), None, f'{why}; showing {hidden.name} shut {source}'
            _, reachable, why = openers.reachable_spots(game, source, goal, tables, rows)
            if reachable:
                break
        if reachable:
            break
    if not reachable:
        return nodes, set(), None, why
    tries = reachable if right else reachable[:1]
    for spot, point in tries:
        refused = openers.press_spot(game, goal, spot, point)
        if refused is not None:
            return nodes, set(), None, refused
        nodes, opened = came_up(game, before, 1 if right else 6)
        if right and opened and showing is not None and not window_shows(game, nodes, opened, showing):
            # Somebody else's menu: Escape shuts it alone (measured 29 October 2026, six of six).
            channel.ask('sendkey 27')
            time.sleep(1.2)
            nodes, _, drawn = game.state()
            if drawn != before:
                return nodes, drawn - before, None, f'Escape did not shut {", ".join(sorted(opened))}'
            continue
        if opened or not right:
            return nodes, opened, spot, None
    return nodes, set(), None, 'a right click on each of the {} in {} that carry it brought up {}'.format(
        len(tries), source, 'nothing' if showing is None else f'nothing that shows {showing}')


def window_shows(game: windowmap.Game, nodes: widgettree.Nodes, names: set[str], text: str) -> bool:
    """Does one of the drawn windows called `names` show `text` anywhere in it, in a widget nothing
    hides? Case and markup do not count. How a right click is told apart: every portrait opens the
    same menu, and the menu names its character at the top (`character_name`, read in the harvested
    menu, 29 October 2026). Hidden texts do not count: every menu holds "This is you" in a hidden
    `character_name_me`, and the hidden `character_name` of the player's own menu keeps the name of
    the menu before it (measured 29 October 2026 on Saru)."""
    wanted = text.lower()
    for name in names:
        candidates = [a for a, k in nodes.items() if k[6] == name and k[0] in game.window_classes]
        if onscreen.shown(nodes, [a for a, _, _ in subtree(nodes, drawn_one(nodes, candidates, name))
                                  if wanted in widgettree.strip_markup(nodes[a][7] or '').lower()]):
            return True
    return False


def player_chains(names: list[str], direct: set[str],
                  tables: guimap.Tables) -> dict[str, 'openers.ChainRoute']:
    """Window -> the chain route that opens it, for each of `names` that no key or click opens, as
    many steps deep as the files go: a window a chain opens is a source for the next step. The
    filters of the tax collector and of the tax slot vassals sit in windows that open along a chain
    from the tax slots, which a click opens (measured on Ghur played, 21 October 2026). Each step
    only offers sources of an earlier one, so there is no loop.

    A view without a window name counts for the window the harvest measured behind it, one of the
    `views` of that window's record: which window the engine puts behind such a view is not on disk.
    """
    from tools.ck3 import openers  # openers imports this module
    found: dict[str, openers.ChainRoute] = {}
    while True:
        routes = openers.chain_routes(direct | set(found), tables)
        by_target = {r['target']: r for r in routes if r['target']}
        by_view = {r['view']: r for r in routes if r['view']}
        more: dict[str, openers.ChainRoute] = {}
        for name in names:
            if name in direct or name in found:
                continue
            if name in by_target:
                more[name] = by_target[name]
                continue
            path = os.path.join(OUT, name + '.json')
            if os.path.exists(path):
                record: Record | Refused = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
                seen = [view for view in record['views'] if view in by_view] if record['opened'] else []
                if seen:
                    more[name] = by_view[seen[0]]
        if not more:
            return found
        found.update(more)


def open_along(game: windowmap.Game, name: str, direct: dict[str, windowmap.Route],
               chained: dict[str, 'openers.ChainRoute'], baseline: set[str],
               tables: guimap.Tables) -> tuple[widgettree.Nodes | None, int]:
    """Open `name` along a player route: its key or click, or the chain from a window that opens
    along one itself. What stands open is left standing; a source that fails is shut again, and a
    state that does not come back stops the round."""
    if name in direct:
        return open_window(game, name, direct[name], baseline)
    route = chained[name]
    for source in route['sources']:
        nodes, attempts = open_along(game, source, direct, chained, baseline, tables)
        if nodes is not None:
            nodes, opened, _, _ = chain_press(game, source, route['goal'], tables)
            if name in opened:
                return nodes, attempts
        if not close_window(game, {'click': True}, baseline):
            raise SystemExit(f'opening {name} from {source}: the state did not come back')
    return None, 0


def chain_step(game: windowmap.Game, route: 'openers.ChainRoute', source: str,
               direct: dict[str, windowmap.Route], chained: dict[str, 'openers.ChainRoute'],
               windows: dict[str, windowmap.Route], baseline: set[str],
               header: Header, tables: guimap.Tables) -> tuple[list[ChainRecord] | None, str | None]:
    """One chain route from one of its sources: open the source along its own route, press what
    reaches the goal inside it, record the window that comes up, and put the state back. Returns
    (records or None, reason).

    For a view whose name is no window name the press is the measurement: whichever single window
    comes up is the window the engine puts behind that view, and the record says so under `view`.
    """
    from tools.ck3 import openers  # openers imports this module
    openers.game_classes = game.window_classes
    started = time.time()
    back: windowmap.Route = {'click': True}         # close on Escape until the baseline is back
    nodes, attempts = open_along(game, source, direct, chained, baseline, tables)
    if nodes is None:
        return None, (f'source {source} did not open'
                      if close_window(game, back, baseline) else 'state did not come back')
    nodes, opened, spot, why = chain_press(game, source, route['goal'], tables)
    if spot is None:
        return None, why if close_window(game, back, baseline) else 'state did not come back'
    # A view probe records every window the press brought up: `decision_detail` opens its detail
    # together with the decisions list, and which of the two is "the" window of that view is a
    # question neither the game nor the files answer. A window target has to be among them.
    if route['view']:
        names = sorted(opened)
    else:
        target = route['target']
        names = [target] if target in opened else []
    if not names:
        reason = 'pressing {} in {} brought up {}'.format(
            spot['name'] or spot['class'], source, ', '.join(sorted(opened)) or 'nothing')
        return None, reason if close_window(game, back, baseline) else 'state did not come back'
    route_text = 'chain {} in {}'.format(spot['name'] or spot['class'], source)
    records: list[ChainRecord] = []
    for name in names:
        record = record_window(game, name, nodes, header, route_text, attempts,
                               (windows.get(name) or {}).get('file'), started,
                               [route['view']] if route['view'] else [])
        records.append({**record, 'opened_with': [n for n in names if n != name]})
    if not close_window(game, back, baseline):
        return records, 'state did not come back'
    for record in records:
        record['seconds'] = round(time.time() - started, 1)
    return records, None


def player_route(record: Mapping[str, object]) -> bool:
    """Did this record open its window the way a player does - by a key, a click, a chain, by hand,
    or because the game showed it by itself? A record `GUI.CreateWidget` made did not, and neither
    did a refusal."""
    return bool(record['opened']) and not str(record['route']).startswith('GUI.CreateWidget')


def player_record(name: str) -> bool:
    """Has `name` a record from a player route, and not only one the console made, or a refusal?"""
    path = os.path.join(OUT, name + '.json')
    return os.path.exists(path) and player_route(json.loads(pathlib.Path(path).read_text(encoding='utf-8')))


def records_on_disk() -> dict[str, Record | Refused]:
    """Every record of the harvest, opened or refused, by its window."""
    records: dict[str, Record | Refused] = {}
    for path in pathlib.Path(OUT).glob('*.json'):
        record: Record | Refused = json.loads(path.read_text(encoding='utf-8'))
        records[record['window']] = record
    return records


def measured_buttons() -> list['openers.Button']:
    """The buttons of the click round, as `reports\\openers.json` keeps them."""
    buttons: list[openers.Button] = json.loads(pathlib.Path(OPENERS).read_text(encoding='utf-8'))['buttons']
    return buttons


def reached_views(records: dict[str, Record | Refused], buttons: list['openers.Button']) -> dict[str, list[str]]:
    """View -> the windows a press of it brought up, for every view a round pressed whose windows
    all have a record from a player route.

    Which window the engine puts behind a view whose name is no window name is not on disk
    (`openers.chain_routes`), so a press is the only measurement: the `views` of the harvest
    records, and every view the click round pressed. A view whose window has only a console
    record is not reached: a round still has to bring that window up along it, with its data.
    Until 3 November 2026 a chain round that brought up a window with a player record kept that
    record and dropped the view, and the report counted every view as unknown.
    """
    seen: dict[str, set[str]] = {}
    for window, record in records.items():
        if record['opened']:
            for view in record['views']:
                seen.setdefault(view, set()).add(window)
    for button in buttons:
        opens = button.get('opens')
        if button['via'] == 'onclick' and opens:
            seen.setdefault(button['target'], set()).update(opens)
    return {view: sorted(windows) for view, windows in seen.items()
            if all(window in records and player_route(records[window]) for window in windows)}


def note_view(window: str, view: str) -> None:
    """Write `view` into the record of `window`, which a press of it was seen to bring up; the record
    is otherwise kept as it was."""
    path = pathlib.Path(OUT, window + '.json')
    record: Record = json.loads(path.read_text(encoding='utf-8'))
    if view not in record['views']:
        record['views'].append(view)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')


def chain_round(game: windowmap.Game, pid: int, windows: dict[str, windowmap.Route], wanted: list[str],
                baseline: set[str], header: Header, player: int, player_name: str | None) -> None:
    """Every chain route the files offer from a window this round can open by itself: by a key, a
    click, or a chain from such a window, as many steps deep as the files go (`player_chains`).

    A window that already has a record from a player route is left alone. One that has only a
    console record gets a new one, and the console record goes aside into a dated folder rather
    than being written over, so the difference between the routes stays checkable.
    """
    from tools.ck3 import openers
    # A shortcut goes before a click: it needs no widget the game may hide. On 21 September 2026
    # the click route of the situation list had become a hidden button while its new key 0 opened it.
    direct = click_routes(windows)
    direct.update({n: r for n, r in windows.items() if r.get('shortcut')})
    tables = guimap.tables()
    chained = player_chains(sorted(set(windows) - set(direct)), set(direct), tables)
    # A window a chain opens is a source here and a target too: `chain_routes` leaves out the
    # targets among its sources, so those rows come from `player_chains` itself.
    rows = {r['target'] or r['view']: r for r in openers.chain_routes(set(direct) | set(chained), tables)}
    rows.update({r['target'] or r['view']: r for r in chained.values()})
    # A view a round already reached is left alone too: its windows have their player records.
    reached = reached_views(records_on_disk(), measured_buttons())
    routes = sorted((r for r in rows.values() if r['view'] not in reached),
                    key=lambda r: (r['view'] or '', r['target'] or ''))
    if wanted:
        routes = [r for r in routes if (r['target'] or r['view']) in wanted]
    aside = os.path.join(paths.PROJECT, 'harvest-{}-console-replaced'.format(time.strftime('%Y-%m-%d')))
    done = failed = confirmed_only = 0
    for number, route in enumerate(routes, 1):
        label = route['target'] or f"view {route['view']}"
        if route['target'] and player_record(route['target']):
            continue
        records: list[ChainRecord] | None = None
        reasons: list[str] = []
        reason: str | None = None
        for source in route['sources']:
            stop_checks(pid, player, player_name, label)
            records, reason = chain_step(game, route, source, direct, chained, windows,
                                         baseline, header, tables)
            if reason == 'state did not come back' or records is not None:
                break
            reasons.append(f'{source}: {reason}')
        if records is None and reason != 'state did not come back':
            reason = '; '.join(reasons)
        said = []
        for record in records or ():
            kept = player_record(record['window'])
            if kept and route['view']:
                note_view(record['window'], route['view'])
            if not kept:
                target = os.path.join(OUT, record['window'] + '.json')
                if os.path.exists(target):
                    os.makedirs(aside, exist_ok=True)
                    os.replace(target, os.path.join(aside, record['window'] + '.json'))
                pathlib.Path(target).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
            done += not kept
            confirmed_only += kept
            said.append('{}, which already has a player record; that one is kept{}'.format(
                            record['window'], ', with the view written into it' if route['view'] else '')
                        if kept else f"{record['window']}: {int(record['widgets'])} widgets, {int(record['confirmed'])}/{int(record['boxes'])} text boxes confirmed, {record['seconds']:.0f}s")
        if reason == 'state did not come back':
            raise SystemExit(f'stopping after {label}: {reason}')
        failed += records is None
        print(f"{int(number):3d}/{len(routes)} {label!s:<34} {reason if records is None else '; '.join(said)}")
    print(f'chain routes tried {int(done + confirmed_only + failed)}: recorded {int(done)}, confirmed a window that already had a record {int(confirmed_only)}, '
          f'not reached {int(failed)}')


def main() -> None:
    pid = int(sys.argv[1])
    arguments = sys.argv[2:]
    by_click = '--click' in arguments
    by_chain = '--chain' in arguments
    if by_click and by_chain:
        raise SystemExit('--click and --chain are two rounds; run them one after the other')
    wanted = [a for a in arguments if not a.startswith('--')]
    os.makedirs(OUT, exist_ok=True)
    windows: dict[str, windowmap.Route] = json.loads(pathlib.Path(MAP).read_text(encoding='utf-8'))['windows']
    if by_click:
        windows = click_routes(windows)
    names = [] if by_chain else (wanted or sorted(windows))
    unknown = [n for n in names if n not in windows]
    if unknown:
        raise SystemExit('no {} route for: {}'.format('click' if by_click else 'phase 0', ', '.join(unknown)))

    game = windowmap.Game(pid)
    from tools.ck3 import openers  # openers imports this module
    openers.game_classes = game.window_classes      # a click asks what lies over its button
    require_pause(game)
    # Only a round that builds windows through the console touches it, and only with -debug_mode
    # is there a console at all. A round along the player routes - shortcut, click and chain -
    # runs without it, and that is the round that gives windows their data; a click there would
    # land on the console, drawn over the left third of the screen where two buttons sit.
    console_round = any(not windows[n].get('shortcut') and not windows[n].get('click') for n in names)
    if console_round:
        game.command('GUI.ClearWidgets')
    # What the bare screen draws is drawn always, and is never seen to open: on 1.20 the achievement
    # popup and the layer window. `bare` shuts the console, and the console draws the developers'
    # toolbar, `toolbars_window`, for as long as it stands open (measured 21 October 2026 on
    # 1.20.1.2: shut, open, shut). A list here took that toolbar for the bar at the bottom of every
    # game; so a console round compares against the bare screen with the console open.
    baseline = game.bare()
    if console_round:
        game.set_console(True)
        baseline = game.state()[2]
    shared = header(game, baseline)
    player, player_name = shared['player'], shared['player_name']
    print(f"baseline {sorted(baseline) or 'nothing drawn'}, date {shared['game_date']}, player {player_name} ({int(player)}), free memory {free_memory():.1f} GB")
    if by_chain:
        chain_round(game, pid, windows, wanted, baseline, shared, player, player_name)
        return
    names = [n for n in names if n not in baseline]
    # A window with neither key nor button that the console cannot build either - one declared
    # inside a `types` block - has no route at all, and trying it costs a refusal of ten seconds:
    # on 21 October 2026 thirteen of the first nineteen refusals were such windows, of 78 in the map.
    routeless = [n for n in names if not (windows[n].get('shortcut') or windows[n].get('click')
                                          or windows[n].get('console'))]
    if routeless:
        print(f'{len(routeless)} windows have no route at all and are not tried')
    names = [n for n in names if n not in routeless]

    done = failed = 0
    for number, name in enumerate(names, 1):
        target = os.path.join(OUT, name + '.json')
        if os.path.exists(target):
            continue
        stop_checks(pid, player, player_name, name)
        record, reason = harvest(game, name, windows[name], baseline, shared)
        pathlib.Path(target).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
        if reason == 'state did not come back':
            raise SystemExit(f'stopping after {name}: {reason}')
        done += reason is None
        failed += reason is not None
        said = reason
        if reason is None and record['opened']:
            said = (f"{int(record['widgets'])} widgets, {len(record['recognised'])} recognised lines, "
                    f"{int(record['confirmed'])}/{int(record['boxes'])} text boxes confirmed, "
                    f"{int(record['offscreen'])} off screen, {record['seconds']:.0f}s")
        print(f'{int(number):3d}/{len(names)} {name!s:<34} {said}')
    print(f'harvested {int(done)}, failed to open {int(failed)}, written to {OUT}')


if __name__ == '__main__':
    terminal.utf8()
    main()
