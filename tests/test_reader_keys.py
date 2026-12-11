"""Which key does what in the key loop, with the modifiers the hook reports.

The hook names a key with what is held: ctrl+up is another key than up, so it stays with the game
and counts as a key of the game. A modifier going down on its own is passed over: read again on
every ctrl, the reader started the window anew each time NVDA was silenced.
"""
import pytest

from tools.ck3 import channel, reader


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
    found = reader.Reader.__new__(reader.Reader)
    found.on, found.toast_said, found.counted = True, None, {}
    with pytest.raises(channel.Gone):
        reader.loop(found)
    return done


def test_the_arrows_move(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, reader.DOWN, reader.UP) == ['move 1', 'move -1']


def test_an_arrow_with_ctrl_is_a_key_of_the_game(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, reader.CTRL | reader.UP) == ['read again, asked True']


def test_a_modifier_alone_is_passed_over(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, reader.CTRL | 17, reader.SHIFT | 16, reader.ALT | 18,
                 reader.CTRL | reader.SHIFT | 16) == []
