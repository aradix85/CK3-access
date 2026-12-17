"""The tooltip the game itself shows, asked by moving the game's hover point and read from its root.

The game builds a tooltip only for what lies under its hover point, and with the game in front a
posted move sets that point without a click and without the real pointer (`hover`; measured
9 December 2026). The text then stands under `_tooltip_root_`, outside the tree,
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

WAIT = 1.0      # seconds a tooltip is given to stand still
# Seconds after which a widget that shows nothing has no tooltip: of 145 in eight windows the last stood
# after 0.2 (17 December 2026, Ghur).
NOTHING = 0.5
STEP = 0.05
# After the hover point went back to the pointer, what lies under the pointer shows its own tooltip
# within this many seconds. Asked sooner, the county under the mouse was taken for the tooltip of a
# button in a feast, "The Saffarid Grand Amirate" (measured 16 December 2026 on Ghur: 0.2).
REST = 0.25
_back = 0.0     # when the hover point last went back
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
    """What names a tooltip: its first line that is not a bare number, which names nothing.

    The tooltip of a portrait puts the opinion left of the name, "+42, Queen Ældgyth" (13 December
    2026, Harold)."""
    return next((line for line in tip.lines if not NUMBER.match(line)), None)


def naming(tip: Tip, value: str, named: bool = False) -> str | None:
    """What the game's tooltip on a bare number says it with: its title where that names the number,
    "Diplomacy: 9 (Average)", else the title before the number, "Vassals 3.8"; None where it has no
    name for it, or, `named` by a concept already, where its title does not name the number itself.

    A tooltip that shows the number itself before its title shows the row of the window, its title
    the word beside the number, so only a later line can name it: the soldiers of an army have "0,
    Low Quality, Total Soldiers: 0/0" and said "Low Quality 0" (15 December 2026, Andronikos)."""
    heading = title(tip)
    if heading is None or names(heading, value):
        return heading
    if named:
        return None
    if not any(names(line, value) for line in tip.lines[:tip.lines.index(heading)]):
        return f'{heading} {value}'
    return next((line for line in tip.lines if not NUMBER.match(line) and names(line, value)), None)


def names(heading: str, value: str) -> bool:
    """Does this title name the number itself, its digits standing in it as a number of their own:
    "Diplomacy: 9 (Average)" names 9 and not 19?"""
    digits = value.strip('+-−% ')
    return bool(digits) and re.search(rf'(?<![\d.,]){re.escape(digits)}(?![\d.,]*\d)', heading) is not None


def root(game: livewindow.Game) -> int:
    return tooltiproot.tooltip_root(game.pid, game.fields, game.root)


Box = tuple[float, float, float, float]      # x, y, width, height on the drawing area


def holds(box: Box, x: float, y: float) -> bool:
    left, top, width, height = box
    return left <= x < left + width and top <= y < top + height


def drawn_boxes(game: livewindow.Game) -> list[Box]:
    """Where every tooltip that is drawn now stands, one under another for a tooltip in a tooltip."""
    top = root(game)
    below = widgettree.widgets(top)
    drawn = onscreen.shown(below, [a for a, node in below.items() if node[5] == top])
    spots = geometry.scales_for([top, *drawn])
    return [(*geometry.screen_pos(below, a, spots), *geometry.screen_size(below, a, spots)) for a in drawn]


def spot_away(boxes: list[Box], x: float, y: float, area: tuple[int, int]) -> tuple[int, int]:
    """The point to take the hover point to so that these tooltips go: of the middles of the four
    quarters of the drawing area the one farthest from (x, y), outside every tooltip if one is."""
    width, height = area
    spots = [(width * across // 4, height * down // 4) for across in (1, 3) for down in (1, 3)]
    return max(spots, key=lambda spot: (not any(holds(box, *spot) for box in boxes),
                                        (spot[0] - x) ** 2 + (spot[1] - y) ** 2))


def cleared(game: livewindow.Game, x: float, y: float) -> bool:
    """Is (x, y) free of tooltips, the hover point taken away first where one lies over it, since a
    tooltip that has stood a while keeps the hover point inside it and catches a click?

    With the pointer resting on the head of the title window "Kingdom" lay over the row "Kingdom of
    England": a hover on the row kept it, one elsewhere took it away within half a second (16
    December 2026, Harold)."""
    boxes = drawn_boxes(game)
    if not any(holds(box, x, y) for box in boxes):
        return True
    away = spot_away(boxes, x, y, onscreen.drawing_area())
    channel.ask(f'hover {away[0]} {away[1]}')
    deadline = time.time() + WAIT
    while time.time() < deadline:
        time.sleep(STEP)
        if not any(holds(box, x, y) for box in drawn_boxes(game)):
            return True
    return False


def screen_order(rects: dict[int, tuple[float, float, float, float]]) -> list[int]:
    """Boxes, each as x, y, width, height, in the order the screen shows them: rows of boxes whose
    heights overlap from the top, and in a row from the left."""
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
    """Move the hover point to (x, y) of the drawing area, give back the tooltip once its texts
    differ from before and stand twice, or what stands after `WAIT`, and put the hover point back
    where the real pointer is; nothing while the game is not in front, where the move does not land.

    The tooltip of the number before once stayed a second and a half, so a caller that knows what
    it should name checks it (10 December 2026)."""
    global _back
    if not gamewindow.in_front(game.pid):
        return NONE
    time.sleep(max(0.0, _back + REST - time.time()))
    found = _at(game, x, y)
    back = gamewindow.pointer(game.pid)
    channel.ask(f'hover {back[0]} {back[1]}')
    _back = time.time()
    return found


def _at(game: livewindow.Game, x: int, y: int) -> Tip:
    if not cleared(game, x, y):
        return NONE
    top = root(game)
    before = texts(game, top)
    channel.ask(f'hover {int(x)} {int(y)}')
    last: Tip | None = None
    start = time.time()
    while time.time() < start + WAIT:
        time.sleep(STEP)
        now = texts(game, top)
        if not now.lines and time.time() > start + NOTHING:
            return NONE
        if now.lines and now != before and now == last:
            return now
        last = now
    return last or NONE
