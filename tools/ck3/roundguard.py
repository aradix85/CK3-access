"""What keeps a round honest: free memory, a clock that stands, the channel, and the same player."""
import ctypes
import time

from product.engine import channel, widgettree
from product.model import records
from product.reader import hud
from tools.ck3 import gamecontrol

FREE_MEMORY_FLOOR = 2.0          # gigabytes of physical memory left free; a round stops below it
# The window of a message shown as a popup: it pauses, with the icon of a stop by hand (`unpaused`).
MESSAGE = 'window_message_popup'


class _Memory(ctypes.Structure):
    _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong),
                ('total', ctypes.c_ulonglong), ('free', ctypes.c_ulonglong),
                ('total_page', ctypes.c_ulonglong), ('free_page', ctypes.c_ulonglong),
                ('total_virtual', ctypes.c_ulonglong), ('free_virtual', ctypes.c_ulonglong),
                ('extended', ctypes.c_ulonglong)]


def free_memory() -> float:
    """Free physical memory in gigabytes, straight from Windows."""
    status = _Memory()
    status.length = ctypes.sizeof(_Memory)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return float(status.free / (1024.0 ** 3))


def game_date(nodes: widgettree.Nodes) -> str | None:
    """The date the game shows, from `date_text_sp`, the one text widget carrying a month name
    (24 August 2026)."""
    for k in nodes.values():
        if k[6] == 'date_text_sp' and k[7]:
            return widgettree.strip_markup(k[7])
    return None


def unpaused(game: gamecontrol.Game) -> str | None:
    """Why the clock cannot be trusted to stand through a round, or None: no message may stand, the
    clock has to be stopped by hand, and the date has to stand for six seconds.

    Five hand routes on Vitale Faliero began on a date a message held and ran through two and a
    half game years (3 December 2026)."""
    seconds: float = 6.0
    nodes, _, drawn = game.state()
    first = game_date(nodes)
    if first is None:
        raise SystemExit('no date widget in the tree: this needs a loaded game, and without it '
                         'there is no way to tell whether the clock is running')
    if MESSAGE in drawn:
        return 'a message stands, which holds the clock only until it is shut: shut it, then pause the game'
    if not hud.stopped_by_hand(nodes):
        return 'the clock is not stopped by hand: pause the game first'
    time.sleep(seconds)
    if first != game_date(game.tree()):
        return 'the date moves: pause the game first'
    return None


def paused(game: gamecontrol.Game) -> bool:
    return unpaused(game) is None


def require_pause(game: gamecontrol.Game, where: str = '') -> None:
    """Stops with a sentence unless the clock stands for a round (`unpaused`), `where` saying after
    what."""
    why = unpaused(game)
    if why:
        raise SystemExit(f"{where + ': ' if where else ''}{why}")


def stop_checks(pid: int, player: int, player_name: str | None, before: str) -> None:
    """The three conditions asked before every window: memory, the channel, and the player."""
    if free_memory() < FREE_MEMORY_FLOOR:
        raise SystemExit(f'stopping: {free_memory():.1f} GB free, below the floor of {FREE_MEMORY_FLOOR:.1f}')
    channel.ask('hello')            # a channel that no longer answers stops the round here
    # The fifth stop condition. Cheap enough to ask every window - six four-byte reads in one
    # question - and it is the only thing that catches a state that has been moved to another
    # character. Measured 29 August 2026: a mod event did exactly that in the middle of a round
    # and nothing said so.
    now, now_name = records.player(pid)
    if now != player:
        raise SystemExit(f'stopping before {before}: the player is no longer {player_name} ({int(player)}) but {now_name} ({int(now)}). '
                         'Everything after this would be measured on somebody else\'s game; '
                         'reload the state and start the round again.')
