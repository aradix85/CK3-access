"""The running game as the measuring tools drive it: what is drawn, the bare screen and the console."""
import collections
import os
import time

from product import paths
from product.derivation import textfields
from product.engine import channel, geometry, onscreen, widgettree
from product.reading import livewindow


def console_drawn(nodes: widgettree.Nodes) -> bool:
    """Is the console on screen, by `onscreen.shown` on `console_window`?

    Shut, its frame is 0x0 and its flag byte 0x18; open, 0x00 (25 August 2026)."""
    address = next((a for a, k in nodes.items() if k[6] == 'console_window'), None)
    return address is not None and bool(onscreen.shown(nodes, [address]))


class Game(livewindow.Game):
    """The actions on the running game, each with the measurement that says whether it landed."""

    def __init__(self, pid: int) -> None:
        super().__init__(pid)
        self.field: int | None = None        # address of console_edit
        # The click point of that field; it does not change while the game runs.
        self.pos: tuple[int, int] | None = None

    def state(self, nodes: widgettree.Nodes | None = None) -> tuple[widgettree.Nodes, collections.Counter[str], set[str]]:
        """(the tree, instances per widget name, names of what is drawn), counting widgets of every class.

        Counting the window class alone gave four false failures on 23 August 2026."""
        nodes = nodes if nodes is not None else self.tree()
        windows = [a for a, k in nodes.items() if k[0] in self.window_classes]
        counts = collections.Counter(k[6] for k in nodes.values() if k[6])
        drawn = {nodes[a][6] for a in onscreen.shown(nodes, windows) if nodes[a][6]}
        return nodes, counts, drawn

    def bare(self) -> set[str]:
        """Brings the game to its bare screen, where Escape opens the pause menu, and returns what is drawn
        there.

        On 1.20 the achievement popup and the layer window are drawn there too (4 October 2026, Ghur
        played)."""
        from tools.ck3 import quit_game  # it imports this module
        if self.console_open():
            self.set_console(False)
        quit_game.escape_to(self.root, self.pid, self.window_classes, {quit_game.PAUSE_MENU})
        channel.ask('sendkey 27')
        for _ in range(20):
            time.sleep(0.5)
            _, _, drawn = self.state()
            if quit_game.PAUSE_MENU not in drawn:
                return drawn
        raise SystemExit('Escape did not shut the pause menu again')

    def console_open(self, nodes: widgettree.Nodes | None = None) -> bool:
        return console_drawn(nodes if nodes is not None else self.tree())

    def field_text(self, address: int) -> str:
        """The text of one widget in one channel question, without walking the tree."""
        return textfields.cstring(channel.read_known(address + self.fields['text'], 32), 0) or ''

    def set_console(self, on: bool, nodes: widgettree.Nodes | None = None) -> widgettree.Nodes:
        """Opens or closes the console, proven by its flag byte before anything is typed.

        A click into a shut console opened `character_window` (25 August 2026)."""
        nodes = nodes if nodes is not None else self.tree()
        self.field = next((a for a, k in nodes.items() if k[6] == 'console_edit'), None)
        for _ in range(3):
            if self.console_open(nodes) == on and (not on or self._captures_input()):
                if not on:
                    self.field = None       # so that the next command opens it first
                return nodes
            channel.ask('sendkey 192')
            time.sleep(1.4)
            nodes = self.tree()
            self.field = next((a for a, k in nodes.items() if k[6] == 'console_edit'), None)
        raise SystemExit('the console does not %s' % ('open' if on else 'close'))

    def input_field(self) -> int:
        """The address of `console_edit`, as `set_console` last found it."""
        if self.field is None:
            raise SystemExit('the console input field is not in the tree; open the console first')
        return self.field

    def _captures_input(self) -> bool:
        """Does a character typed into the input field land there?"""
        field = self.input_field()
        if self.pos is None:
            nodes = self.tree()
            scales = geometry.scales_for(list(nodes))
            x, y = geometry.screen_pos(nodes, field, scales)
            b, h = geometry.screen_size(nodes, field, scales)
            self.pos = (int(x + b / 2), int(y + h / 2))
        click_x, click_y = self.pos
        channel.ask(f'mouse {int(click_x)} {int(click_y)}')
        time.sleep(0.4)
        channel.ask(f"sendchar {ord('#')}")
        time.sleep(0.4)
        ok = '#' in self.field_text(field)
        channel.ask('sendkey 8')
        return ok

    def command(self, text: str, nodes: widgettree.Nodes | None = None) -> list[str]:
        """Types a console command, once its text stands in the input field, and returns what error.log
        added.

        Without that check eleven commands went into the game with the console shut (23 August 2026)."""
        if self.field is None:
            self.set_console(True, nodes)
        present = self._typed(text)
        if text[-14:] not in present:
            # Focus lost: establish it once more, and otherwise stop hard.
            self.set_console(True)
            present = self._typed(text)
            if text[-14:] not in present:
                raise SystemExit(f'the console does not catch the input; field holds {present[:60]!r}')
        log = paths.require('ERROR_LOG')
        size = os.path.getsize(log)
        channel.ask('sendkey 13')
        time.sleep(1.6)
        with open(log, 'rb') as file:
            file.seek(size)
            fresh = file.read().decode('utf-8', 'replace')
        return [r.strip() for r in fresh.splitlines() if r.strip()]

    def _typed(self, text: str) -> str:
        """Empties the input field, types `text`, and returns what the field holds then."""
        for _ in range(len(self.field_text(self.input_field())) + 4):
            channel.ask('sendkey 8')
        for char in text:
            channel.ask(f'sendchar {ord(char)}')
        time.sleep(0.35)
        return self.field_text(self.input_field())
