"""The speech seam, checked without a sound card.

Five cases, because the seam is two functions. A recorder stands in for the NVDA client, so what
runs here is the real `output` and the real `failure` rather than a stand-in for them.

**What this is guarding.** On 15 September 2026 the seam was changed and its one caller was not,
so the beta gate called a function that no longer existed and nobody noticed until the next
session read the file.
"""

import ctypes

import pytest

from tools.nvda import speech


def test_speech_and_braille_carry_the_same_text(heard: speech.Recorder) -> None:
    speech.output('the council has five seats')
    assert heard.spoken == ['the council has five seats']
    assert heard.brailled == ['the council has five seats']


def test_a_different_braille_text_is_possible_because_it_is_the_exception(heard: speech.Recorder) -> None:
    speech.output('the council has five seats', braille='council 5')
    assert heard.spoken == ['the council has five seats']
    assert heard.brailled == ['council 5']


def test_replace_silences_first_and_queue_does_not(heard: speech.Recorder) -> None:
    speech.output('first', speech.REPLACE)
    assert heard.cancels == 1
    speech.output('second', speech.QUEUE)
    assert heard.cancels == 1


@pytest.mark.usefixtures('heard')
def test_an_unknown_mode_breaks_where_it_happens() -> None:
    with pytest.raises(ValueError):
        speech.output('text', 'sideways')


def test_what_is_said_is_kept_and_echoed_before_nvda_is_called(monkeypatch: pytest.MonkeyPatch,
                                                               capsys: pytest.CaptureFixture[str]) -> None:
    """The last fifty lines stay to be read back, and a session that listens in gets every line as
    text: a line NVDA refused was still what the layer said."""
    class Deaf(speech.Recorder):
        def nvdaController_speakText(self, _text: ctypes.c_wchar_p) -> int:
            raise OSError('NVDA is gone')

    import sys
    monkeypatch.setattr(speech, '_client', Deaf())
    monkeypatch.setattr(speech, 'ECHO', sys.stdout)
    speech.HEARD.clear()
    with pytest.raises(OSError):
        speech.output('Council')
    assert [text for _, text in speech.HEARD] == ['Council']
    assert capsys.readouterr().out.strip().endswith('said: Council')
    monkeypatch.setattr(speech, '_client', speech.Recorder())
    for number in range(60):
        speech.output(f'line {number}', speech.QUEUE)
    assert len(speech.HEARD) == 50 and speech.HEARD[-1][1] == 'line 59'


def test_muted_the_layer_says_everything_and_nothing_sounds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(speech, '_client', None)
    speech.mute()
    speech.HEARD.clear()
    speech.output('Council')
    assert isinstance(speech.client(), speech.Recorder) and speech.client().spoken == ['Council']
    assert [text for _, text in speech.HEARD] == ['Council']


def test_a_failure_is_written_out_even_when_it_cannot_be_spoken(monkeypatch: pytest.MonkeyPatch,
                                                                capsys: pytest.CaptureFixture[str]) -> None:
    """The one place in the seam allowed to swallow, and the reason it is allowed.

    An exit that raises while carrying a failure loses the failure it was carrying. So the
    sentence goes to stderr first, which cannot fall over, and only then to NVDA.
    """
    class Deaf(speech.Recorder):
        def nvdaController_speakText(self, _text: ctypes.c_wchar_p) -> int:
            raise OSError('NVDA is gone')

    monkeypatch.setattr(speech, '_client', Deaf())
    sentence = speech.failure('the game', 'the link with it is gone', 'start it again')

    assert sentence == 'the game: the link with it is gone, start it again'
    assert sentence in capsys.readouterr().err
