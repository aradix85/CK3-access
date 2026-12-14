"""The tooltip the game itself shows, asked by moving the game's hover point and read from its root.

The game builds a tooltip only for what lies under its hover point, and with the game in front a
posted move sets that point without a click and without the real pointer (`hover`; measured
9 December 2026, `brief\\invoer.md`). The text then stands under `_tooltip_root_`, outside the tree,
and which of the texts there is the tooltip of now is what `onscreen.shown` says: the root keeps
the text of its last tooltip.

Product side: the explain key and the top bar ask this, so nothing here loads a measuring tool.
"""
import re
import time
from typing import NamedTuple

from product.derivation import tooltiproot
from product.disk import concepts, gamewords
from product.engine import channel, gamewindow, geometry, onscreen, widgettree
from product.reading import icons, livewindow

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
NUMBER = re.compile(r'^[\d+\-.,%/ ]+$')


def title(tip: Tip) -> str | None:
    """What names a tooltip: its first line that is not a bare number, which names nothing. The
    tooltip of a portrait has the opinion left of the name on its first row: "+42, Queen
    Ældgyth Ælfgarsdohtor of England" (13 December 2026, Harold)."""
    return next((line for line in tip.lines if not NUMBER.match(line)), None)


def root(game: livewindow.Game) -> int:
    return tooltiproot.tooltip_root(game.pid, game.fields, game.root)


def screen_order(rects: dict[int, tuple[float, float, float, float]]) -> list[int]:
    """Boxes as the screen shows them: rows from the top, a row being boxes whose heights
    overlap, and in a row from the left. Each rect is x, y, width, height."""
    rows: list[list[int]] = []
    bottom = -1.0
    for address in sorted(rects, key=lambda one: (rects[one][1], rects[one][0])):
        _, y, _, height = rects[address]
        if rows and y < bottom:
            rows[-1].append(address)
            bottom = max(bottom, y + height)
        else:
            rows.append([address])
            bottom = y + height
    return [address for row in rows for address in sorted(row, key=lambda one: rects[one][0])]


def texts(game: livewindow.Game, top: int) -> Tip:
    """The tooltip that is drawn now, line by line as the screen shows it; empty when none is.

    **A line is a line of the game's own text**, read from memory with its line ends
    (`widgettree.strings`): the first is the title, the rest the body, a bullet or the hint at
    the bottom. The walk of the tree gives the whole text as one run, and so an icon said its
    title and three sentences in one breath (measured 12 December 2026). An icon in a line says
    its word (`icons.spoken`): the red mark before a requirement not met says warning.
    **The texts come in the order of the screen, not of the tree** (`screen_order`): the tooltip
    of a trait keeps its name last in the tree and shows it on top, so the reader said "Martial:
    +6" for Skilled Tactician, and the name Arbitrary stood at y 444 over its effects at 505
    (measured 13 December 2026 on Harold)."""
    below = widgettree.widgets(top)
    kinds = widgettree.class_map(game.pid, {a: k[0] for a, k in below.items()})
    boxes = [a for a, k in below.items()
             if kinds[a] in widgettree.TEXT_CLASSES and widgettree.strip_markup(k[7])]
    drawn = onscreen.shown(below, boxes)
    raw = widgettree.strings([a for a in boxes if a in drawn], game.fields['text'])
    spots = geometry.scales_for(list(below))
    rects = {a: (*geometry.screen_pos(below, a, spots), *geometry.screen_size(below, a, spots)) for a in boxes if a in drawn}
    words = gamewords.localization()
    said: list[str] = []
    named: list[str] = []
    wholes: list[str] = []
    for address in screen_order(rects):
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
