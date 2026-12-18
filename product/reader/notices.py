"""What arrives while nobody presses a key, and where it shows: the reader asks this every round.

The game announces nothing by sound. An event builds a new window object, which the layer counts of
the reader notice; everything else arrives in a place that was already there, and none of it grows
a layer:

  a window the game built beforehand and now shows   a message, a request that opens itself, the
                                                     result of a war, an activity;
  an icon in the top bar                             a request of the AI or a result, which waits
                                                     there and runs out;
  the counter at the court button                    a court event;
  a line in the feed at the bottom right             a message without a kind;
  the clock that stops by itself                     an event inside a window that stood open.

**Each round asks only what is cheap** (measured 12 December 2026 on Harold, 1.21.1.1, 88059
widgets): whether 316 windows are drawn takes 4 milliseconds, the walk of the whole tree 0.8
second. So the windows, the clock and the counter are asked by their state bytes, a row of the top
bar by its own count of children, the feed by its small subtree; the tree is walked again only
once a row changed, to count the icons a click reaches.

The words for what the game shows only as an icon are the reader's own, in the language file
(`wording`, `notice_`); the sentence for the icons out of view is her choice of two proposals,
5 November 2026.
"""
import collections
import time
from collections.abc import Container
from typing import NamedTuple

from product.disk import gamewords
from product.engine import channel, onscreen, widgettree
from product.reader import hud
from product.reading import icons, labels, livewindow, topwindow
from product.voice import wording

MESSAGE = 'window_message_popup'
TOAST = 'toast_container_widget'
FEED, COURT_BUTTON = 'message_feed', 'royal_court_button_tutorial_uses_this'
SPACE = 32
SETTLE = 4          # rounds, each a walk of the tree, that a row is looked at again after its count changed


class Notice(NamedTuple):
    kind: str           # 'window', 'clock', 'request', 'court' or 'feed'
    text: str           # the window's name, or what to say
    hidden: int = 0     # for a request: how many icons lie past the edge of the bar
    address: int = 0    # for a request: its icon, when a click reaches it, to ask its tooltip


class Watch:
    """The places asked every round, and what they held the last time."""

    def __init__(self, game: livewindow.Game, parts: Container[str]) -> None:
        """`parts`: the named blocks of the gui files (`guimap.parts`), which out of a play are the
        screen."""
        self.game = game
        self.parts = parts
        self.look(game.tree())
        self.requests = len(hud.icons_in(self.nodes, hud.REQUESTS))
        self.settling = 0       # rounds left to look for an icon whose row already counts it
        self.rebase()

    def look(self, nodes: widgettree.Nodes) -> None:
        """Take the addresses from a walk of the tree, which stay until the game builds its windows
        anew for a play or the main menu."""
        self.nodes = nodes
        self.windows = {a: k[6] for a, k in nodes.items() if k[0] in self.game.window_classes and k[6]}
        self.rows = [a for a, k in nodes.items() if k[6] == hud.REQUESTS]
        self.feeds = [a for a, k in nodes.items() if k[6] == FEED]
        # The main menu has no HUD and so no clock, and neither has the game while it leaves a
        # play for the menu or the desktop: Exit to Desktop stopped the reader with a sentence of
        # failure as the game let go of the map (13 December 2026, Andronikos).
        bar = hud.clock(nodes)
        if bar is None:
            # Out of a play the blocks are the screen, and one that comes is said as a window is.
            self.windows.update({a: nodes[a][6] for a in topwindow.blocks(nodes, self.parts, self.game.window_classes)})
        self.pause_icon = next((a for a, k in nodes.items() if k[5] == bar), None) if bar is not None else None
        # The counter is a text box inside the court button, drawn only while a court event waits;
        # the button itself is drawn always (measured 12 December 2026 on Harold).
        under = {a for a, k in nodes.items() if k[6] == COURT_BUTTON}
        grown = True
        while grown:
            below = {a for a, k in nodes.items() if k[5] in under} - under
            grown = bool(below)
            under |= below
        kinds = widgettree.class_map(self.game.pid, {a: nodes[a][0] for a in under})
        self.counters = [a for a in under if kinds[a] in widgettree.TEXT_CLASSES]

    def drawn_now(self) -> tuple[set[str], bool, bool]:
        """(the built windows that are drawn, is the clock running, is the court counter drawn)."""
        clock = [self.pause_icon] if self.pause_icon is not None else []
        shown = onscreen.shown(self.nodes, [*self.windows, *clock, *self.counters])
        return ({self.windows[a] for a in shown if a in self.windows}, self.pause_icon in shown,
                any(a in shown for a in self.counters))

    def row_counts(self) -> dict[int, int]:
        return channel.field_for(dict.fromkeys(self.rows, ''), self.game.fields['count'], 4)

    def feed_text(self) -> list[str]:
        """The messages the feed shows, each its title with its text behind it, oldest first; it keeps
        several at once."""
        messages: list[str] = []
        for feed in self.feeds:
            below = widgettree.widgets(feed)
            kinds = widgettree.class_map(self.game.pid, {a: k[0] for a, k in below.items()})
            for address, node in below.items():
                text = icons.spoken(node[7], gamewords.localization())
                if not text or kinds[address] not in widgettree.TEXT_CLASSES:
                    continue
                if node[6] == 'title':
                    messages.append(text)
                elif node[6] == 'text' and messages:
                    messages[-1] = f'{messages[-1]}, {text}'
        return messages

    def rebase(self) -> None:
        """Take what stands now as known: after a key, when the player made the change."""
        self.drawn, self.clock, self.court = self.drawn_now()
        self.counted = self.row_counts()
        self.fed = self.feed_text()

    def poll(self) -> list[Notice]:
        """What came since the last round, in the order a player should hear it."""
        found: list[Notice] = []
        drawn, clock, court = self.drawn_now()
        found += [Notice('window', name) for name in sorted(drawn - self.drawn)]
        if self.clock and not clock and not found:
            found.append(Notice('clock', ''))
        counted = self.row_counts()
        if counted != self.counted:
            self.settling = SETTLE
        if self.settling:
            # The row counts its child before the icon is drawn: it grows from nothing as it comes in.
            self.settling -= 1
            self.look(self.game.tree())
            icons = hud.icons_in(self.nodes, hud.REQUESTS)
            if len(icons) != self.requests:
                self.settling = 0
                if len(icons) > self.requests:
                    hidden = sum(1 for icon in icons if not hud.inside(self.nodes, icon))
                    newest = icons[-1] if hud.inside(self.nodes, icons[-1]) else 0
                    found.append(Notice('request', wording.say('notice_request'), hidden, newest))
                self.requests = len(icons)
        if court and not self.court:
            found.append(Notice('court', wording.say('notice_court')))
        fed = self.feed_text()
        # Counted, not looked up: a message that says the same as one still in the feed is new as well.
        known = collections.Counter(self.fed)
        new: list[str] = []
        for text in fed:
            if known[text]:
                known[text] -= 1
            else:
                new.append(text)
        if new:
            # A wave of messages is one line, and the message log of the game has each of them, her
            # decision of 23 August 2026.
            found.append(Notice('feed', new[0] if len(new) == 1 else wording.say('notice_messages', count=len(new))))
        self.drawn, self.clock, self.court, self.counted, self.fed = drawn, clock, court, counted, fed
        return found

    def stop_clock(self) -> bool:
        """Stop a running clock by hand for a request or a result, which the game does not pause for,
        but not while a message stands, whose own pause a space would let go; True when it stands
        by hand afterwards (her decision, 5 November 2026)."""
        drawn, running, _ = self.drawn_now()
        if MESSAGE in drawn or not running:
            return not running
        channel.ask(f'sendkey {SPACE}')
        for _ in range(6):          # a space is given three seconds to show (`clock.set_clock`)
            time.sleep(0.5)
            if not self.drawn_now()[1]:
                return True
        return False

    def bar(self) -> tuple[list[tuple[str, int]], widgettree.Nodes]:
        """The top bar as lines for a player with no window open, every warning and request a click
        reaches left to right as the game draws them, the court event last, then how many lie out of
        view, and the tree they were found in, for the click."""
        nodes = self.game.tree()
        self.look(nodes)
        lines: list[tuple[str, int]] = []
        hidden = 0
        for row, word in ((hud.WARNINGS, 'notice_warning'), (hud.REQUESTS, 'notice_request')):
            for icon in hud.icons_in(nodes, row):
                if hud.inside(nodes, icon):
                    lines.append((wording.say(word), icon))
                else:
                    hidden += 1
        if hidden:
            lines.append((wording.say('notice_out_of_view', count=hidden), 0))
        if self.drawn_now()[2]:
            lines.append((wording.say('notice_court'), next(a for a, k in nodes.items() if k[6] == COURT_BUTTON)))
        return lines, nodes


class Toast(NamedTuple):
    """The toast that shows now, by what tells it from the next one: the game shows the next in the
    same widgets, with no moment between them (18 December 2026, Harold)."""
    container: int
    texts: tuple[str, ...]      # what its text boxes say, a bare number aside
    drawn: frozenset[int]       # its widgets that are drawn: a portrait more or less


def toast(pid: int, containers: list[int], above: widgettree.Nodes) -> Toast | None:
    """The toast showing now, or None when none is, a bare number left out of its texts.

    The opinion on a portrait went from +42 to +57 while its toast stood, and the toast was said
    again (18 December 2026, Harold)."""
    for container in onscreen.shown(above, containers):
        below = widgettree.widgets(container)
        kinds = widgettree.class_map(pid, {a: n[0] for a, n in below.items()})
        drawn = onscreen.shown({**above, **below}, list(below))
        texts = [icons.spoken(below[a][7], gamewords.localization()) for a in below
                 if a in drawn and kinds[a] in widgettree.TEXT_CLASSES]
        said = tuple(dict.fromkeys(text for text in texts if text and not labels.NUMBER.match(text)))
        if said:
            return Toast(container, said, frozenset(drawn))
    return None
