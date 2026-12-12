"""Which key does what in the key loop, with the modifiers the hook reports.

The hook names a key with what is held: ctrl+up is another key than up, so it stays with the game
and counts as a key of the game. A modifier going down on its own is passed over: read again on
every ctrl, the reader started the window anew each time NVDA was silenced.
"""
import pytest

from tools.ck3 import channel, reader, reading
from tools.nvda import speech


class Quiet:
    """A watch over what arrives by itself, on a game where nothing does."""

    def poll(self) -> list[object]:
        return []


def after(monkeypatch: pytest.MonkeyPatch, *keys: int) -> list[str]:
    """What the loop did with these keys, on a reader that is on and stands on nothing."""
    done: list[str] = []
    answers = iter(['\n'.join(f'key\t{key}' for key in keys)])

    def ask(_command: str, **_how: float) -> str:
        answer = next(answers, None)
        if answer is None:
            raise channel.Gone    # the keys are handed out: the loop ends as it does with the game
        return answer

    monkeypatch.setattr(channel, 'ask', ask)
    monkeypatch.setattr(reader.Reader, 'toast', lambda _self: None)
    monkeypatch.setattr(reader.Reader, 'counts', lambda _self: {})
    monkeypatch.setattr(reader.Reader, 'move', lambda _self, step: done.append(f'move {step}'))
    monkeypatch.setattr(reader.Reader, 'refresh', lambda _self, asked: done.append(f'read again, asked {asked}'))
    monkeypatch.setattr(reader.Reader, 'press', lambda _self: done.append('press'))
    monkeypatch.setattr(reader.Reader, 'adjust', lambda _self, step: done.append(f'adjust {step}'))
    monkeypatch.setattr(reader.Reader, 'explain', lambda _self: done.append('explain'))
    monkeypatch.setattr(reader.Reader, 'jump', lambda _self, step: done.append(f'jump {step}'))
    monkeypatch.setattr(reader.Reader, 'back', lambda _self: done.append('back'))
    found = reader.Reader.__new__(reader.Reader)
    found.on, found.toast_said, found.counted = True, None, {}
    found.watch = Quiet()   # type: ignore[assignment]
    with pytest.raises(channel.Gone):
        reader.loop(found)
    return done


def test_the_arrows_move(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, reader.DOWN, reader.UP) == ['move 1', 'move -1']


def test_an_arrow_with_alt_is_a_key_of_the_game(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, reader.ALT | reader.UP) == ['read again, asked True']


def test_ctrl_with_an_arrow_jumps_explains_and_goes_back(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, reader.CTRL | reader.DOWN, reader.CTRL | reader.UP, reader.CTRL | reader.RIGHT,
                 reader.CTRL | reader.LEFT) == ['jump 1', 'jump -1', 'explain', 'back']


def test_enter_presses_also_with_ctrl_or_shift_and_left_and_right_step(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, reader.ENTER, reader.CTRL | reader.ENTER, reader.SHIFT | reader.ENTER,
                 reader.LEFT, reader.RIGHT) == ['press', 'press', 'press', 'adjust -1', 'adjust 1']


def test_a_jump_lands_on_the_start_of_a_group_and_stops_at_the_ends(monkeypatch: pytest.MonkeyPatch,
                                                                    heard: speech.Recorder) -> None:
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    found = reader.Reader.__new__(reader.Reader)
    found.lines = [{'say': name, 'explain': None} for name in ('Council', 'Purohit', 'Souzan', 'Chancellor', 'Abdallah')]
    found.stops, found.at = [0, 1, 3], 2
    found.jump(-1)          # from inside a group to its first line
    found.jump(-1)          # and from there to the group before
    found.jump(-1)          # nothing before the first
    found.jump(1)
    found.jump(1)
    found.jump(1)           # nothing after the last
    assert heard.spoken == ['Purohit', 'Council', 'Purohit', 'Chancellor']


def claims(monkeypatch: pytest.MonkeyPatch, line: reading.Line) -> list[str]:
    """What the reader asks the hook to keep from the game while it stands on this line."""
    asked: list[str] = []

    def ask(command: str, **_how: float) -> str:
        asked.append(command)
        return ''

    monkeypatch.setattr(channel, 'ask', ask)
    found = reader.Reader.__new__(reader.Reader)
    found.on, found.lines, found.at, found.claimed = True, [line], 0, []
    found.claim()
    found.claim()       # the same list is not sent twice
    return asked


def test_left_and_right_are_claimed_only_on_a_line_with_a_value_to_step(monkeypatch: pytest.MonkeyPatch) -> None:
    plain = claims(monkeypatch, {'say': 'Show nudity, checked', 'explain': None, 'act': {'press': 'box'}})
    slider = claims(monkeypatch, {'say': 'Pan Speed, 50%', 'explain': None, 'act': {'lower': 'a', 'higher': 'b'}})
    always = [reader.TOGGLE, reader.UP, reader.DOWN, *reader.PRESS, reader.EXPLAIN, reader.BACK,
              reader.JUMP_UP, reader.JUMP_DOWN]
    assert plain == ['swallow ' + ' '.join(str(code) for code in always)]
    assert slider == [plain[0] + f' {reader.LEFT} {reader.RIGHT}']


def test_a_modifier_alone_is_passed_over(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, reader.CTRL | 17, reader.SHIFT | 16, reader.ALT | 18,
                 reader.CTRL | reader.SHIFT | 16) == []
