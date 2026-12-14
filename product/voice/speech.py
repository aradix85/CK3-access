"""Thin seam to NVDA: everything a player hears passes through `output`, and a fault through
`failure`.

Two modes, REPLACE for an answer to a keystroke and QUEUE for lines that belong together, and no
interrupt-and-resume. Braille always goes with the speech; a braille text that differs needs a
reason at the call site. Nothing speaks when there is nothing to say (her decision, 16 September
2026). The client is built on first use, NVDA only after `aloud` and a recorder otherwise, so a
test needs no NVDA. No worker thread: from this process beside the game a sentence is handed over
in 0.44 ms (27 July 2026).
"""
import ctypes
import os
import sys
import time
from typing import TextIO

DLL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'nvdaControllerClient.dll')
REPLACE, QUEUE = 'replace', 'queue'

# The NVDA controller client, or a `Recorder` in its place.
_client: 'ctypes.WinDLL | Recorder | None' = None
# **Only what a player hears reaches NVDA**: the reader, and a tool asked to speak, call `aloud`;
# a test or a script of a session gets a recorder, so it cannot talk over what she reads. Two did
# on 13 December 2026: a test that opened the map grid, and a script that built a game in the main
# menu, whose derivation said its sentence aloud.
_aloud = False


def aloud() -> None:
    """Let what is said reach NVDA: for the reader and a tool asked to speak, and nothing else."""
    global _aloud
    _aloud = True


def client() -> 'ctypes.WinDLL | Recorder':
    global _client
    if _client is None:
        _client = ctypes.windll.LoadLibrary(DLL) if _aloud else Recorder()
    return _client


class Recorder:
    """A stand-in client that keeps what it was given, for tests and for the beta gate."""

    def __init__(self) -> None:
        self.spoken: list[str | None] = []
        self.brailled: list[str | None] = []
        self.cancels = 0

    def nvdaController_testIfRunning(self) -> int:
        return 0

    def nvdaController_speakText(self, text: ctypes.c_wchar_p) -> int:
        self.spoken.append(text.value)
        return 0

    def nvdaController_brailleMessage(self, text: ctypes.c_wchar_p) -> int:
        self.brailled.append(text.value)
        return 0

    def nvdaController_cancelSpeech(self) -> int:
        self.cancels += 1
        return 0


# Where every line is also written as text, the moment it is said, or nowhere. This is the ear of
# the research side (her idea, 12 December 2026): what goes to NVDA can go to a session too, so
# the game is tested as a player plays it, with the reader and real keys, rather than against
# recordings that go out of date. `python -m product.reader <pid> --echo` sets it; it is no
# part of what a player gets.
ECHO: TextIO | None = None


def nvda_running() -> bool:
    return client().nvdaController_testIfRunning() == 0


def silence() -> None:
    client().nvdaController_cancelSpeech()


def output(text: str, mode: str = REPLACE, braille: str | None = None) -> None:
    """Speak, and write to the braille display in the same breath.

    braille=None means the same text, which is what almost every call wants: the user reads
    braille and listens at once, so two forms that can drift apart are two forms that can no
    longer be checked against each other.
    """
    if mode not in (REPLACE, QUEUE):
        raise ValueError(f'unknown mode: {mode!r}')
    # Echoed before NVDA is called: a line NVDA refused was still what the layer said.
    if ECHO is not None:
        print(f'{time.strftime("%H:%M:%S")} said: {text}', file=ECHO, flush=True)
    if mode == REPLACE:
        silence()

    error = client().nvdaController_speakText(ctypes.c_wchar_p(text))
    if error:
        raise OSError(f'NVDA returned error code {int(error)} on speech')

    error = client().nvdaController_brailleMessage(
        ctypes.c_wchar_p(text if braille is None else braille))
    if error:
        raise OSError(f'NVDA returned error code {int(error)} on braille')


def failure(where: str, what: str, remedy: str) -> str:
    """The exit for a failure: one sentence carrying where, what, and what to do now.

    No error code, no path, no exclamation mark without words. A player cannot act on an offset
    or a traceback, and a tester who hears nothing cannot report anything at all.

    This is the one place in the seam that is allowed to swallow, and the reason is the rule
    itself. Everywhere else an exception breaks where it happens, but an exit that raises while
    carrying a failure loses that failure. So the sentence goes to stderr first, which cannot
    fail, and only then to NVDA. It returns the sentence, so a caller can raise with the same
    words the player just heard.
    """
    sentence = f'{where}: {what}, {remedy}'
    print(sentence, file=sys.stderr, flush=True)
    try:
        output(sentence)
    except Exception as trouble:  # noqa: BLE001 - the failure exit must never fail; the sentence is on stderr already
        print(f'that sentence did not reach NVDA: {trouble}', file=sys.stderr, flush=True)
    return sentence
