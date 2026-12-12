"""The explain key says the game's own tooltip, and a line without text says its tooltip.

Measured 12 December 2026 on Harold (1.21.1.1) with the game in front: each of nine icons of the
top bar gave its tooltip 0.13 second after the hover point moved onto it, as one text - "Empty
Council Position One of your Council positions is missing" - and behind another window a posted
move does not land, so what stands under the tooltip root is then the tooltip of somewhere else.
"""
import pytest

from tools import gamewindow
from tools.ck3 import channel, reader, reading, tooltip, widgettree
from tools.nvda import speech


def standing(monkeypatch: pytest.MonkeyPatch, line: reading.Line, shown: list[str]) -> reader.Reader:
    """A reader on one line whose widget shows this tooltip in the game."""
    monkeypatch.setattr(reader.Reader, 'tip', lambda _self, _line: shown)
    found = reader.Reader.__new__(reader.Reader)
    found.lines, found.at = [line], 0
    return found


def test_the_tooltip_of_the_game_goes_before_the_one_the_files_predict(monkeypatch: pytest.MonkeyPatch,
                                                                      heard: speech.Recorder) -> None:
    line: reading.Line = {'say': 'Gold 92', 'explain': 'Your [gold|E] and what it grows by'}
    standing(monkeypatch, line, ['Gold: 92', '+7.5 a month']).explain()
    standing(monkeypatch, line, []).explain()
    standing(monkeypatch, {'say': 'Council', 'explain': None}, []).explain()
    assert heard.spoken == ['Gold: 92, +7.5 a month', 'Your [gold|E] and what it grows by', reader.NO_TOOLTIP]


def test_a_line_without_text_says_its_tooltip_or_else_what_kind_it_is(monkeypatch: pytest.MonkeyPatch) -> None:
    icon: reading.Line = {'say': 'warning in the top bar', 'explain': None, 'address': 'a1', 'tip': True}
    # The first line of a tooltip is its title, and that is what the line says.
    assert standing(monkeypatch, icon, ['Heir Unmarried', 'Your Player Heir has no spouse']).said() == 'Heir Unmarried'
    assert standing(monkeypatch, icon, []).said() == 'warning in the top bar'
    # A line with text of its own is not hovered at all: its tooltip waits for the explain key.
    assert standing(monkeypatch, {'say': 'Council', 'explain': None}, ['Opens the council']).said() == 'Council'


def test_behind_another_window_no_tooltip_is_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def ask(command: str, **_how: float) -> str:
        asked.append(command)
        return ''

    monkeypatch.setattr(channel, 'ask', ask)
    monkeypatch.setattr(gamewindow, 'in_front', lambda _pid: False)

    class Game:
        pid = 1

    assert tooltip.at(Game(), 600, 30) == []     # type: ignore[arg-type]
    assert asked == []


def test_a_text_is_read_from_memory_with_its_line_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    def string(text: bytes, pointer: int = 0) -> bytes:
        """An MSVC string header: the text itself when it fits in fifteen bytes, else a pointer."""
        inline = len(text) <= 15
        start = text.ljust(16, b'\0') if inline else pointer.to_bytes(8, 'little') + bytes(8)
        return start + len(text).to_bytes(8, 'little') + (15 if inline else len(text) + 17).to_bytes(8, 'little')

    long = b'Empty Council Position\nOne of your Council positions is missing a Councillor.'
    headers = {0x1000 + 0x40: string(b'Heir\nUnmarried'), 0x2000 + 0x40: string(long, 0x9000)}
    monkeypatch.setattr(channel, 'readmany', lambda addresses, _count: {a: headers[a] for a in addresses})
    monkeypatch.setattr(channel, 'read', lambda address, count: long[:count] if address == 0x9000 else None)
    assert widgettree.raw_texts([0x1000, 0x2000], 0x40) == {0x1000: 'Heir\nUnmarried', 0x2000: long.decode()}
