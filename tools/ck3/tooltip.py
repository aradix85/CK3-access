"""The tooltip the game itself shows, asked by moving the game's hover point and read from its root.

The game builds a tooltip only for what lies under its hover point, and with the game in front a
posted move sets that point without a click and without the real pointer (`hover`; measured
9 December 2026, `brief\\invoer.md`). The text then stands under `_tooltip_root_`, outside the tree,
and which of the texts there is the tooltip of now is what `onscreen.shown` says: the root keeps
the text of its last tooltip.

Product side: the explain key and the top bar ask this, so nothing here loads a measuring tool.
"""
import time
from typing import NamedTuple

from tools import gamewindow
from tools.ck3 import channel, concepts, derive, guimap, icons, livewindow, onscreen, widgettree

WAIT = 1.0      # seconds a tooltip is given to stand; an icon's stood after 0.13 (12 December 2026)
STEP = 0.05
# Afterwards the hover point goes back to where the real pointer stands, which is where the game
# keeps it by itself. **Not to a corner:** a hover point at an edge of the screen scrolls the map,
# and after resting at (1, 1) and three other edges the camera stood over the clouds (measured
# 12 December 2026 on Harold).


class Tip(NamedTuple):
    lines: list[str]        # the tooltip as the game breaks it: its title first
    named: list[str]        # the concepts its text links to, by key, in the order it names them
    raw: tuple[str, ...] = ()   # its texts as memory holds them, links and line ends in them


NONE = Tip([], [])


def root(game: livewindow.Game) -> int:
    return derive.tooltip_root(game.pid, game.fields, game.root)


def texts(game: livewindow.Game, top: int) -> Tip:
    """The tooltip that is drawn now, line by line in the order of its tree; empty when none is.

    **A line is a line of the game's own text**, read from memory with its line ends
    (`widgettree.strings`): the first is the title, the rest the body, a bullet or the hint at
    the bottom. The walk of the tree gives the whole text as one run, and so an icon said its
    title and three sentences in one breath (measured 12 December 2026). An icon in a line says
    its word (`icons.spoken`): the red mark before a requirement not met says warning."""
    below = widgettree.widgets(top)
    kinds = widgettree.class_map(game.pid, {a: k[0] for a, k in below.items()})
    boxes = [a for a, k in below.items()
             if kinds[a] in widgettree.TEXT_CLASSES and widgettree.strip_markup(k[7])]
    drawn = onscreen.shown(below, boxes)
    raw = widgettree.strings([a for a in boxes if a in drawn], game.fields['text'])
    words = guimap.localization()
    said: list[str] = []
    named: list[str] = []
    wholes: list[str] = []
    for address in boxes:
        if address not in drawn:
            continue
        whole = raw.get(address, below[address][7])
        wholes.append(whole)
        named += [key for key in concepts.named(whole) if key not in named]
        for line in whole.split('\n'):
            line = icons.spoken(line, words)
            if line and line not in said:
                said.append(line)
    return Tip(said, named, tuple(wholes))


def at(game: livewindow.Game, x: int, y: int) -> Tip:
    """Move the hover point to (x, y) of the drawing area and give back the tooltip that comes,
    then put the hover point back where the real pointer stands, so the tooltip does not stay
    over what a click or a reading wants next. Nothing when the game is not in front: the move would not land, and what
    stands under the root is then the tooltip of wherever the real pointer is.

    Done when the texts are other than before the move and the same twice in a row; a tooltip
    that was already this one never changes, so after `WAIT` what stands is given back. Once the
    tooltip of the number before stayed for a second and a half (measured 10 December 2026), so a
    caller that knows what the tooltip should name checks it."""
    if not gamewindow.in_front(game.pid):
        return NONE
    found = _at(game, x, y)
    back = gamewindow.pointer(game.pid)
    channel.ask(f'hover {back[0]} {back[1]}')
    return found


def _at(game: livewindow.Game, x: int, y: int) -> Tip:
    top = root(game)
    before = texts(game, top)
    channel.ask(f'hover {int(x)} {int(y)}')
    last: Tip | None = None
    deadline = time.time() + WAIT
    while time.time() < deadline:
        time.sleep(STEP)
        now = texts(game, top)
        if now.lines and now != before and now == last:
            return now
        last = now
    return last or NONE
