"""Where a link of a text stands on screen: the text laid out word by word as the game draws it.

The tree gives the rectangle of a text box and not the place of a word, and the game keeps the place
of a link nowhere beside the box (11 December 2026). The text as memory holds it, the font files of
the game and what the gui file writes into the box give it.
"""
import itertools
import math
import re
from typing import NamedTuple

from product.disk import fonts, guibuild

TOKEN = re.compile('\x15!|\x15([^ ]*) |\x16([^!]*)!|(\n)|( +)|([^\x15\x16\n ]+)')
LINK = 'TOOLTIP:'
CONCEPT = 'GAME_CONCEPT'
INDENT = 'indent_newline:'
# How many points wider or narrower than the box a line may be taken, the nearest first: the widths
# of a font are a point off here and there, and the height of the box says which lines the game made.
SLACK = (0, 1, -1, 2, -2, 3, -3, 4, -4)


Rect = tuple[float, float, float, float]      # x, y, width, height on the drawing area


class Link(NamedTuple):
    """A word of a text with a tooltip of its own: what it is about, its words, and the line of the text
    it stands in, as the line ends count them."""
    kind: str
    key: str
    shown: str = ''
    paragraph: int = 0


class Box(NamedTuple):
    """A text box as the gui file writes it: its font, its letters, its margins and how it is aligned."""
    font: str
    size: float
    left: float
    right: float
    top: float
    bottom: float
    align: frozenset[str]
    style: fonts.Style
    breaks: bool            # it may take more than one line
    closed: bool            # the game makes the box as high as its lines


class _Part(NamedTuple):
    """A piece of a line in one style: its width, the link it belongs to, the line it makes."""
    width: float
    link: int | None
    high: int


class _Word(NamedTuple):
    """Letters with no space between them, and where a line that begins with them starts."""
    parts: list[_Part]
    indent: float


class _Break(NamedTuple):
    """A line end, and where the line after it starts."""
    indent: float


class _Open(NamedTuple):
    """A code that is open: the style, the link and the indent of what stands in it."""
    style: fonts.Style
    link: int | None
    indent: float


def box_of(source: guibuild.Node) -> Box:
    """The text box a gui file describes, a margin of one side over the one for both."""
    def number(key: str) -> float | None:
        written = guibuild.attribute(source, key)
        try:
            return float(written) if written else None
        except ValueError:
            return None         # worked out by the game

    both = next((child for child in reversed(source['children']) if child['type'] == 'margin'), None)
    across, down = [float(value or 0) for _, value in both['attrs']] if both else (0.0, 0.0)
    left, right, top, bottom = (number(f'margin_{side}') for side in ('left', 'right', 'top', 'bottom'))
    style = fonts.styled((guibuild.attribute(source, 'default_format') or '').removeprefix('#'), fonts.Style())
    return Box(guibuild.attribute(source, 'font') or 'StandardGameFont', number('fontsize') or 15,
               across if left is None else left, across if right is None else right,
               down if top is None else top, down if bottom is None else bottom,
               frozenset((guibuild.attribute(source, 'align') or '').split('|')), style,
               guibuild.attribute(source, 'multiline') == 'yes', guibuild.attribute(source, 'autoresize') == 'yes')


def _words(text: str, box: Box) -> list[_Word | _Break | float]:
    """The text as words, line ends and spaces, these as their width."""
    out: list[_Word | _Break | float] = []
    count = 0
    opened = [_Open(box.style, None, 0.0)]
    for found in TOKEN.finditer(text):
        code, icon, end, space, word = found.groups()
        here = opened[-1]
        size = here.style.size or box.size
        if code is not None:
            if code.startswith(LINK):
                here = here._replace(link=count)
                count += 1
            elif code.startswith(INDENT):
                here = here._replace(indent=int(code[len(INDENT):]) * fonts.width(' ', box.font, box.style, box.size))
            else:
                here = here._replace(style=fonts.styled(code, here.style))
            opened.append(here)
        elif end:
            out.append(_Break(here.indent))
        elif space or word or icon:
            if space:
                out.append(fonts.width(space, box.font, here.style, size))
                continue
            wide, high = fonts.icon_size(icon.split(':')[0], size) if icon else (fonts.width(word, box.font, here.style, size), 0)
            if not out or not isinstance(out[-1], _Word):
                out.append(_Word([], here.indent))
            last = out[-1]
            assert isinstance(last, _Word)
            last.parts.append(_Part(wide, here.link, max(high, fonts.line_height(box.font, size))))
        elif len(opened) > 1:
            opened.pop()
    return out


def _rows(words: list[_Word | _Break | float], width: float) -> list[list[tuple[float, _Part]]]:
    """The words broken into lines of at most this width, every part with where it starts."""
    rows: list[list[tuple[float, _Part]]] = [[]]
    at = 0.0
    for word in words:
        if isinstance(word, float):
            at += word
            continue
        if isinstance(word, _Break) or (rows[-1] and at + sum(part.width for part in word.parts) > width):
            rows.append([])
            at = word.indent
        if isinstance(word, _Word):
            for part in word.parts:
                rows[-1].append((at, part))
                at += part.width
    return rows


def links(text: str) -> list[Link]:
    """Every link of a text as memory holds it, in the order it names them."""
    out: list[Link] = []
    opened: list[int | None] = [None]
    paragraph = 0
    for found in TOKEN.finditer(text):
        code, icon, end, space, word = found.groups()
        here = opened[-1]
        if code is not None:
            if code.startswith(LINK):
                kind, _, key = code[len(LINK):].partition(',')
                out.append(Link(kind, key, '', paragraph))
                here = len(out) - 1
            opened.append(here)
        elif end:
            paragraph += 1
        elif (space or word) and here is not None:
            out[here] = out[here]._replace(shown=out[here].shown + (space or word))
        elif not (space or word or icon) and len(opened) > 1:
            opened.pop()
    return out


def places(text: str, box: Box, rect: Rect, scale: float) -> dict[int, list[Rect]]:
    """Per link of a text (`links`), by its number, where its pieces stand that hold no link inside
    them, the box drawn at `rect` and everything in it `scale` times as large.

    On Ghur the first hover on that place brought the tooltip of 47 of 48 concepts and of a
    government, a character and two titles, in seven windows (17 December 2026)."""
    x, y, width, height = rect
    words = _words(text, box)
    inner = width / scale - box.left - box.right
    room = height / scale - box.top - box.bottom
    plain = fonts.line_height(box.font, box.size)
    for slack in SLACK:
        rows = _rows(words, inner + slack if box.breaks else math.inf)
        highs = [max((part.high for _, part in row), default=plain) for row in rows]
        if not box.closed or abs(sum(highs) - room) < plain / 2:
            break
    else:
        rows = _rows(words, inner)
        highs = [max((part.high for _, part in row), default=plain) for row in rows]
    down = (box.top if 'top' in box.align else height / scale - box.bottom - sum(highs) if 'bottom' in box.align
            else box.top + (room - sum(highs)) / 2)
    out: dict[int, list[Rect]] = {}
    for row, high in zip(rows, highs, strict=True):
        end = max((at + part.width for at, part in row), default=0.0)
        start = box.left + (inner - end if 'right' in box.align else
                            (inner - end) / 2 if box.align & {'center', 'hcenter'} else 0.0)
        for link, run in itertools.groupby(row, key=lambda piece: piece[1].link):
            pieces = list(run)
            first, last = pieces[0][0], pieces[-1][0] + pieces[-1][1].width
            if link is not None:
                out.setdefault(link, []).append((x + (start + first) * scale, y + down * scale,
                                                 (last - first) * scale, high * scale))
        down += high
    return out


def aim(pieces: list[Rect]) -> tuple[float, float]:
    """The point to rest on for a link: the middle of its widest piece."""
    x, y, width, height = max(pieces, key=lambda piece: piece[2])
    return x + width / 2, y + height / 2


def under(placed: dict[int, list[Rect]], x: float, y: float) -> int | None:
    """The link this point lies on, or None."""
    return next((link for link, pieces in placed.items() for left, top, width, height in pieces
                 if left <= x < left + width and top <= y < top + height), None)
