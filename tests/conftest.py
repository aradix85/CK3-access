"""What the tests share: NVDA replaced by a recorder, so a test hears what a player would; and the
game read in English, whatever language the game of the machine is set to, for the tests say the
English words of the game."""
from collections.abc import Iterator

import pytest

from tools.ck3 import guimap, mapdata
from tools.nvda import speech


@pytest.fixture(autouse=True, scope='session')
def english() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(guimap, 'game_language', lambda: 'english')
        guimap.localization.cache_clear()
        mapdata.titles.cache_clear()
        yield


@pytest.fixture
def heard(monkeypatch: pytest.MonkeyPatch) -> speech.Recorder:
    """A recorder in place of the NVDA client, put back afterwards."""
    recorder = speech.Recorder()
    monkeypatch.setattr(speech, '_client', recorder)
    return recorder
