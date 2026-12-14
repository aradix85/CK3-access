"""The reader: one unit per keystroke, its keys taken from the game in the game's own window
procedure, and what arrives by itself said between the lines.

Usage:  python -m product.reader <pid> [--echo] [--mute]
"""
import sys
import time

from product.engine import channel
from product.reader import notices, readerexplain, readerhelp, readerkeys, readerlines, readerplaces
from product.voice import speech, terminal, wording

POLL = 400          # milliseconds the DLL waits for a key before answering with nothing


class Reader(readerlines.Lines, readerexplain.Explain, readerplaces.PlaceKey, readerhelp.Help):
    """The reader with every key it answers: the lines and their controls, the explain key, the place
    key and the map grid, and the help."""


def keys_waiting(answer: str) -> list[int]:
    return [int(line.split('\t')[1]) for line in answer.split('\n') if line.startswith('key\t')]


def loop(reader: Reader) -> None:
    """Reads the keys the hook reported, every key the game receives: the reader's are acted on, one
    of the game means reading again, and each round asks after a toast, the layers and the watch.

    A window can take a quarter of a second to be drawn, and the character finder fills its list
    up to two and a half seconds after it opened (9 December 2026, Ghur played)."""
    while True:
        pressed = keys_waiting(channel.ask(f'waitkey {int(POLL)}', timeout=POLL / 1000.0 + 30))
        stale = False       # a key of the game went by and the window is not read again yet
        for code in pressed:
            if code & 0xFF in readerkeys.MODIFIER_KEYS:
                continue
            if speech.ECHO is not None:
                print(f'{time.strftime("%H:%M:%S")} key: {code}', file=speech.ECHO, flush=True)
            key = readerkeys.BOUND.get(code)
            if key and key['action'] == 'toggle':
                reader.toggle()
                stale = False
            elif not reader.on:
                continue
            elif key is None and code in reader.own and not reader.helping:
                reader.own_key(code)
                stale = False
            elif key is None:
                stale = True
            else:
                if stale:
                    reader.game_key()
                    stale = False
                if 'step' in key:
                    getattr(reader, key['action'])(key['step'])
                else:
                    getattr(reader, key['action'])()
        if stale:
            reader.game_key()
        reader.told = False
        if not reader.on:
            continue
        said = reader.toast()
        if said and said != reader.toast_said:
            speech.output(said)
        reader.toast_said = said
        now = reader.counts()
        if now != reader.counted:
            moved = sorted(reader.layers[a] for a in now if now[a] != reader.counted.get(a))
            print('layer changed: {}'.format(', '.join(moved)), flush=True)
            # Read again, and say it only when it is another window or other lines: with debug
            # mode a second layer grows for the same event, which was said twice.
            reader.notice(notices.Notice('window', ''))
        for notice in reader.watch.poll():
            print(f'notice: {notice.kind} {notice.text}', flush=True)
            reader.notice(notice)


def give_back() -> None:
    """The game gets every key back, before anything is said about why."""
    channel.ask('swallow')
    channel.ask('keys off')


def main() -> None:
    """python -m product.reader <pid> [--echo] [--mute]

    `--echo` writes every line said and every key handed to this process's output, `--mute` keeps
    NVDA silent; a player's version has neither."""
    pid = int(sys.argv[1])
    # Written to a file, the echo stopped the reader at the ū of Ghurshah Sūrí, which the code page
    # of Windows has not (14 December 2026).
    terminal.utf8()
    if '--echo' in sys.argv:
        speech.ECHO = sys.stdout
    if '--mute' not in sys.argv:
        speech.aloud()
    # The start is inside the watch too: a derivation that stopped ended the reader without a word,
    # while the player waited for its question (measured 21 November 2026 on 1.21.0.3).
    try:
        reader = Reader(pid)
        channel.ask('keys on')
        reader.claim()
        print(f'reader ready on pid {int(pid)}: F12 switches it on, up and down step through the window', flush=True)
        print(f'watching {len(reader.toasts)} toast container(s)', flush=True)
        print(f"watching {len(reader.layers)} layers: {', '.join(f'{reader.layers[a]} {count}' for a, count in sorted(reader.counted.items(), key=lambda pair: reader.layers[pair[0]]))}", flush=True)
        loop(reader)
    except channel.Gone:
        print('the game has ended, and so has the reader', flush=True)
    except BaseException as trouble:
        give_back()
        speech.failure(wording.say('where_reader'), wording.say('reader_stopped', trouble=type(trouble).__name__),
                       wording.say('reader_stopped_remedy'))
        raise
