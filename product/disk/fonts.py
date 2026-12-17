"""What the game draws a text with, as its files give it: the font of a style, the size and slant a
style sets, and how large an icon in a text is.
"""
import functools
import glob
import os
import pathlib
from typing import NamedTuple

from PIL import ImageFont

from product import paths
from product.disk import gamewords, guifiles, guiparse

# The layers that hold fonts; a font names its files by a path inside one of them.
LAYERS = ('clausewitz', 'game')
STYLES, ICONS = 'textformatting', 'texticon'
MEASURE = 100       # the size the height of a line is measured at, so that rounding costs nothing


class Style(NamedTuple):
    """What a style changes in the width of a text; its colour changes nothing."""
    bold: bool = False
    italic: bool = False
    size: float | None = None


class Icon(NamedTuple):
    """How large an icon is drawn in a text with letters of this size."""
    width: float
    height: float
    size: float


def _values(entry: guiparse.Entry, key: str) -> list[str]:
    """The bare values of the block `key` in this entry, or its one value."""
    found = next((one for one in entry['body'] or [] if one['key'] == key), None)
    if found is None:
        return []
    return [one['value'] or '' for one in found['body']] if found['body'] is not None else [found['value'] or '']


@functools.cache
def _blocks() -> dict[str | None, list[guiparse.Entry]]:
    """The blocks of styles and of icons in the gui files, only the files that hold one of them parsed.

    Parsing them all, once for each, took ten seconds (17 December 2026)."""
    out: dict[str | None, list[guiparse.Entry]] = {STYLES: [], ICONS: []}
    for _, _, full in guifiles.files():
        text = pathlib.Path(full).read_text(encoding='utf-8-sig', errors='replace')
        if STYLES in text or ICONS in text:
            for entry in guiparse.parse(text):
                if entry['key'] in out:
                    out[entry['key']].append(entry)
    return out


@functools.cache
def files() -> dict[tuple[str, frozenset[str]], str]:
    """(font, its style) -> the font file the game's language is drawn with, the first of its group."""
    game, language = paths.require('GAME'), f'l_{gamewords.game_language()}'
    groups: dict[str, str] = {}
    out: dict[tuple[str, frozenset[str]], str] = {}
    for layer in LAYERS:
        for path in sorted(glob.glob(os.path.join(game, layer, 'fonts', '*.font'))):
            for entry in guiparse.read(path):
                name = ''.join(_values(entry, 'name'))
                for inner in entry['body'] or []:
                    if inner['key'] == 'group' and language in _values(inner, 'languages'):
                        groups[name] = os.path.join(game, layer, _values(inner, 'files')[0])
                    elif inner['key'] == 'fontstyle':
                        style = frozenset(''.join(_values(inner, 'style')).split('|')) - {'regular'}
                        out[name, style] = groups[''.join(_values(inner, 'fontfiles'))]
    return out


@functools.cache
def _face(font: str, bold: bool, italic: bool, size: float) -> ImageFont.FreeTypeFont:
    style = frozenset(name for name, on in (('bold', bold), ('italic', italic)) if on)
    # A title font has no bold or slanted file, and is drawn with its one file.
    return ImageFont.truetype(files().get((font, style)) or files()[font, frozenset()], size)


def width(text: str, font: str, style: Style, size: float) -> float:
    """How wide this text is drawn, in points, each letter a whole number of them as the font gives it
    at this size.

    Of 243 texts of size 15 in a box the game closed around them 98 percent lay within one point (17
    December 2026); the widths at another size, scaled, came out 0.6 wider."""
    return _face(font, style.bold, style.italic, size).getlength(text)


def line_height(font: str, size: float) -> int:
    """The height of a line: 21 for the standard font at size 15 (11 December 2026)."""
    return round(sum(_face(font, False, False, MEASURE).getmetrics()) * size / MEASURE)


@functools.cache
def formats() -> dict[str, str]:
    """The name of a style, in small letters as a text writes it either way, -> what the files say it is."""
    out: dict[str, str] = {}
    for block in _blocks()[STYLES]:
        for entry in block['body'] or []:
            name = ''.join(_values(entry, 'name')).lower()
            if name not in out or _values(entry, 'override') != ['no']:
                out[name] = ''.join(_values(entry, 'format'))
    return out


def styled(code: str, under: Style) -> Style:
    """The style a code sets over the one it stands in: `weak` is `low;italic`, and `size:18` a size."""
    for part in code.split(';'):
        name, _, value = part.strip().lower().partition(':')
        if name == 'bold':
            under = under._replace(bold=True)
        elif name == 'italic':
            under = under._replace(italic=True)
        elif name == 'size':
            under = under._replace(size=float(value))
        elif formats().get(name):
            under = styled(formats()[name], under)
    return under


@functools.cache
def icons() -> dict[str, Icon]:
    """Every icon a text can hold, by its name."""
    out: dict[str, Icon] = {}
    for entry in _blocks()[ICONS]:
        size = next(one for one in entry['body'] or [] if one['key'] == 'iconsize')
        width, height = map(float, _values(size, 'size'))
        out[''.join(_values(entry, 'icon'))] = Icon(width, height, float(_values(size, 'fontsize')[0]))
    return out


def icon_size(name: str, size: float) -> tuple[float, int]:
    """How wide and high an icon is drawn in a text of this size, nothing for one the files do not know;
    the coin of gold makes a line of 21 points 23 high."""
    icon = icons().get(name)
    return (icon.width * size / icon.size, int(icon.height * size / icon.size)) if icon else (0.0, 0)
