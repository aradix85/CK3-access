"""What the reader does on one widget of the window it read: a click, the tooltip the game shows there,
and the text memory holds.
"""
import time

from product.engine import (
    click,
    gamewindow,
    geometry,
    pan,
    scroll,
    widgettree,
)
from product.reading import livewindow, reading, tooltip, topwindow
from product.voice import speech, wording

OPENS = 0.6         # seconds a dropdown takes to draw its entries after the click on its button


class OnWidget:
    """A widget of the window that was read, in the running game."""
    pid: int
    game: livewindow.Game
    ground: topwindow.Ground | None       # the tree the lines were read from, for a click

    def click(self, address: str, ground: topwindow.Ground, right: bool = False) -> bool:
        """Clicks a widget of the window that was read, with the right button when `right`, after the
        questions a click asks; one that cannot land says why and is not made.

        Two seconds after a posted click on a check box the tooltip root was empty, so the hover
        point stays where the click put it (11 December 2026, Ghur played)."""
        ground = self.in_view(address, ground)
        if tooltip.cleared(self.game, *click.aim(int(address, 16), *ground[:2])):
            why = click.press(int(address, 16), *ground, right=right)
        else:
            why = wording.say('click_covered', window=wording.say('click_a_tooltip'))
        if why:
            speech.failure(wording.say('where_click'), wording.say('not_clickable', why=why),
                           wording.say('not_clickable_remedy'))
            return False
        time.sleep(OPENS)       # the game acts on a posted click a frame later, and then lays out
        return True

    def in_view(self, address: str, ground: topwindow.Ground) -> topwindow.Ground:
        """The tree with this widget dragged into view where it hangs in a zoom area (`pan.into_view`),
        kept for the lines that were read from it, and an entry of an open dropdown scrolled into view;
        a line itself was before it was said (`Scrolling.show`)."""
        nodes = pan.into_view(int(address, 16), *ground)
        if ground is self.ground:
            self.ground = (nodes, *ground[1:])
            return self.ground
        return scroll.into_view(int(address, 16), nodes, *ground[1:]), *ground[1:]

    def tip(self, line: reading.Line, ground: topwindow.Ground | None = None) -> tooltip.Tip:
        """The tooltip the game itself shows for the widget of this line (`tip_on`)."""
        return self.tip_on(line.get('address'), line.get('hover', False), ground)

    def tip_on(self, address: str | None, hover: bool = False, ground: topwindow.Ground | None = None) -> tooltip.Tip:
        """The tooltip the game shows for this widget of the window that was read, or of `ground`, or
        nothing when there is no widget, a click would not reach it or the game is not in front
        (`tooltip.at`); `hover`: it appears when the mouse enters."""
        ground = ground or self.ground
        if not address or ground is None:
            return tooltip.NONE
        nodes, scales, classes = self.in_view(address, ground) if gamewindow.in_front(self.pid) else ground
        if click.on_screen(int(address, 16), nodes, scales, classes, hover):
            return tooltip.NONE
        return tooltip.at(self.game, *click.aim(int(address, 16), nodes, scales))

    def tip_at(self, address: int, nodes: widgettree.Nodes) -> tooltip.Tip:
        """The game's tooltip for a widget of the HUD, found in a tree the watch walked."""
        chain, walk = [], address
        while walk in nodes:
            chain.append(walk)
            walk = nodes[walk][5]
        return tooltip.at(self.game, *click.aim(address, nodes, geometry.scales_for(chain)))

    def raw(self, line: reading.Line) -> str:
        """The text of this line as memory holds it, with its links, or '' where its widget shows
        no text of its own; of a text of more lines the one that is this line."""
        whole = self.whole(line)
        return whole.split('\n')[line['paragraph']] if 'paragraph' in line and '\n' in whole else whole

    def whole(self, line: reading.Line) -> str:
        """The text of the widget of this line as memory holds it, every line of it."""
        address = line.get('address')
        if not address or self.ground is None:
            return ''
        if self.ground[2].get(int(address, 16)) not in widgettree.TEXT_CLASSES:
            return ''       # on any other widget the text field is the neighbour's
        return widgettree.strings([int(address, 16)], self.game.fields['text']).get(int(address, 16), '')
