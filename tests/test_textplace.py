"""Where a word with a tooltip of its own stands in its text box, with every letter ten points wide.

Measured 17 December 2026 on Ghur, 1.21.2: over 38 text boxes of seven windows the first hover on the
place worked out so brought the tooltip of 47 of 48 concepts. A code `indent_newline` ends no line: it
says where the lines that begin inside it start, as the effects of a decision show.
"""
import pytest

from product.disk import fonts, guibuild
from product.reading import textplace


@pytest.fixture(autouse=True)
def ten_a_letter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fonts, 'width', lambda text, _font, _style, _size: 10.0 * len(text))
    monkeypatch.setattr(fonts, 'line_height', lambda _font, _size: 20)
    monkeypatch.setattr(fonts, 'icon_size', lambda _name, _size: (30.0, 24))
    monkeypatch.setattr(fonts, 'styled', lambda _code, under: under)


def _box(margin: tuple[str, ...] = (), **attrs: str) -> textplace.Box:
    inner: list[guibuild.Node] = [{'type': 'margin', 'attrs': [(None, side) for side in margin], 'children': []}] if margin else []
    return textplace.box_of({'type': 'textbox', 'attrs': list(attrs.items()), 'children': inner})


def _aimed(text: str, box: textplace.Box, rect: textplace.Rect, scale: float = 1) -> dict[int, tuple[float, float]]:
    return {link: textplace.aim(pieces) for link, pieces in textplace.places(text, box, rect, scale).items()}


def _link(key: str, words: str) -> str:
    return f'\x15E; \x15TOOLTIP:GAME_CONCEPT,{key} {words}\x15!\x15!'


def test_a_word_on_one_line_by_the_alignment_of_its_box() -> None:
    text = f"No {_link('scheme', 'Scheme')} here"           # 14 letters, the word from 30 to 90
    assert _aimed(text, _box(align='left'), (100, 50, 200, 20)) == {0: (160, 60)}
    assert _aimed(text, _box(align='center'), (100, 50, 200, 40)) == {0: (190, 70)}
    assert _aimed(text, _box(align='right|nobaseline'), (100, 50, 200, 20)) == {0: (220, 60)}
    assert _aimed(text, _box(align='left'), (100, 50, 400, 40), 2) == {0: (220, 70)}


def test_a_long_text_is_broken_inside_its_margins_and_a_line_starts_at_its_indent() -> None:
    text = (f"\x15indent_newline:2 aaaa bbbb {_link('rite', 'Rite')}\x15!\x15indent_newline:0 \n\x15!"
            f"\x16gold_icon!{_link('gold', 'Gold')}")
    box = _box(margin=('5', '10'), align='top|left', multiline='yes')
    # 110 wide holds "aaaa bbbb"; the next line starts two spaces in, and the one after it, with the
    # icon 30 wide and 24 high, at the margin.
    assert _aimed(text, box, (0, 0, 120, 200)) == {0: (5 + 20 + 20, 10 + 20 + 10), 1: (5 + 30 + 20, 10 + 40 + 12)}


def test_the_height_of_a_box_closed_around_its_lines_says_how_many_there_are() -> None:
    text = f"aaaa {_link('rite', 'Rite')}"                    # 90 wide, a point more than the box
    box = _box(align='top|left', multiline='yes', autoresize='yes')
    assert _aimed(text, box, (0, 0, 89, 20)) == {0: (70, 10)}
    assert _aimed(text, box, (0, 0, 89, 40)) == {0: (20, 30)}


def test_a_link_around_another_is_pointed_at_where_it_is_itself() -> None:
    text = ('\x15TOOLTIP:FACTION,3 Install \x15ONCLICK:CHARACTER,9 \x15TOOLTIP:CHARACTER,9 \x15L Marzoban Zahhak\x15!\x15!\x15!'
            ' on it\x15!\nand so')
    assert _aimed(text, _box(align='left'), (0, 0, 400, 40)) == {0: (35, 10), 1: (155, 10)}
    assert textplace.links(text) == [textplace.Link('FACTION', '3', 'Install  on it'), textplace.Link('CHARACTER', '9', 'Marzoban Zahhak')]
    assert [link.paragraph for link in textplace.links(f"a\nb {_link('rite', 'Rite')}")] == [1]


def test_a_point_lies_on_a_word_or_beside_every_word() -> None:
    placed = textplace.places(f"No {_link('scheme', 'Scheme')} here", _box(align='left'), (100, 50, 200, 20), 1)
    assert [textplace.under(placed, x, 60) for x in (129, 130, 189, 190)] == [None, 0, 0, None]
    assert textplace.under(placed, 150, 71) is None
