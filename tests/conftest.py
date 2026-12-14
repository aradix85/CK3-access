"""What the tests share: NVDA replaced by a recorder, so a test hears what a player would; and the
game read in English, whatever language the game of the machine is set to, for the tests say the
English words of the game."""
from collections.abc import Iterator

import pytest

from product.disk import gamewords, mapscripts
from product.voice import speech


@pytest.fixture(autouse=True, scope='session')
def english() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(gamewords, 'game_language', lambda: 'english')
        gamewords.localization.cache_clear()
        mapscripts.titles.cache_clear()
        yield


@pytest.fixture(autouse=True)
def heard(monkeypatch: pytest.MonkeyPatch) -> speech.Recorder:
    """A recorder in place of the NVDA client in every test, put back afterwards. **No test may
    reach NVDA**: one that opened the map grid without asking for this recorder had NVDA say "at
    your capital: Huntingdonshire" aloud on every full run, heard by her on 13 December 2026."""
    recorder = speech.Recorder()
    monkeypatch.setattr(speech, '_client', recorder)
    return recorder
