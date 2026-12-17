"""The explain key: the game's tooltip for a line, then every word of it with a tooltip of its own."""

from product.disk import concepts, guibuild
from product.engine import click, geometry, recorded, scroll
from product.reader import readerscroll
from product.reading import labels, reading, textplace, tooltip, widgets
from product.voice import speech, wording

Term = tuple[int | None, textplace.Link]      # a link, and its number in the text of the line, None for one named elsewhere


class Explain(readerscroll.Scrolling):
    """The explain key: the game's tooltip for a line, then the words it links to, and the concepts those
    name in turn."""
    terms: tuple[Term, ...] = ()        # what there is to say of the line last asked, besides its own tooltip
    heard = 0                           # how many of them were said
    headed: str | None = None           # the title of its own tooltip
    sourced: tuple[recorded.Record, dict[int, guibuild.Node | None]] | None = None      # of the window last asked

    def explain(self) -> None:
        """Ctrl+right: the tooltip the game shows for this line, else the one the gui files predict when
        it is a whole sentence, and on the same line again what it links to, one a press; a line with no
        tooltip of its own says the first of those at once.

        The game's tooltip of an icon of the top bar came 0.13 second after the move, nine of nine
        (12 December 2026, Harold)."""
        if not self.lines:
            return
        line, place = self.lines[self.at], (self.window, self.at)
        first = self.explaining != place
        if first:
            shown = self.begin(line, textplace.links(self.whole(line)))
            self.explaining = place
            if shown.lines or line['explain']:
                speech.output(', '.join(shown.lines) or line['explain'] or '')
                return
        while self.heard < len(self.terms):
            self.heard += 1
            said = self.term(*self.terms[self.heard - 1])
            if said:
                speech.output(said)
                return
        if first:
            speech.output(wording.say('no_tooltip'))

    def begin(self, line: reading.Line, links: list[textplace.Link]) -> tooltip.Tip:
        """The tooltip of the line itself, with its links as what there is to say after it.

        Where the middle of the text lies on a link, the tooltip there is that of the word and not of the
        line, and the word may stand in another requirement of a decision than this one."""
        self.terms, self.heard = (), 0
        placed = self.places() if links else {}
        on_word = self.ground is not None and placed and textplace.under(
            placed, *click.middle(int(line['address'], 16), *self.ground[:2])) is not None
        shown = tooltip.NONE if on_word else self.tip(line)
        self.headed = tooltip.title(shown)
        self.add([(at, link) for at, link in enumerate(links) if link.paragraph == line.get('paragraph', link.paragraph)])
        self.name(shown.named)
        return shown

    def add(self, terms: list[Term]) -> None:
        """Puts terms after those there are, each thing once, an alias being its concept."""
        def about(link: textplace.Link) -> tuple[str, str]:
            return link.kind, concepts.aliases().get(link.key, link.key) if link.kind == textplace.CONCEPT else link.key

        known = {about(link) for _, link in self.terms}
        for at, link in terms:
            if about(link) not in known:
                known.add(about(link))
                self.terms += ((at, link),)

    def name(self, keys: list[str]) -> None:
        """Puts the concepts a tooltip or an explanation names after the terms there are."""
        self.add([(None, textplace.Link(textplace.CONCEPT, key)) for key in keys])

    def term(self, at: int | None, link: textplace.Link) -> str | None:
        """What one link means: a concept from the files where they give it whole, and anything else by
        the tooltip the game shows on the word, number `at` of its text; None for a key nothing knows.

        What a word of the line itself names comes after its other words. The tooltip of an alias shows the name of its concept, "Subject Obligations" for Obligations, and
        one with another title on the place of a concept is not its tooltip."""
        words = labels.words_table()
        found = concepts.explained(link.key, words) if link.kind == textplace.CONCEPT else None
        name = found[0] if found else link.shown.strip()
        if not name:
            return None
        if found and at is not None:
            self.name(concepts.mentions(link.key, words))
        if found and found[1]:
            return wording.say('concept', name=name, explanation=found[1])
        shown = self.word(at) if at is not None else tooltip.NONE
        title = tooltip.title(shown)
        concept = concepts.explained(concepts.aliases()[link.key], words) if found else None
        if title and (title in (name, concept[0]) if concept else title != self.headed):
            self.name(shown.named)
            return ', '.join(shown.lines)
        return wording.say('concept', name=name, explanation=wording.say('concept_only_in_game'))

    def word(self, at: int) -> tooltip.Tip:
        """The tooltip the game shows on link number `at` of the line, scrolled into view where a long
        text leaves it outside its frame."""
        point = self.spot(at)
        if point is None or self.ground is None:
            return tooltip.NONE
        address = int(self.lines[self.at]['address'], 16)
        for area in scroll.areas(self.ground[0], address, self.ground[2]) if self.scrolls() else []:
            nodes, scales, _ = self.ground
            top, height = geometry.screen_pos(nodes, area, scales)[1], geometry.screen_size(nodes, area, scales)[1]
            if point is not None and not top <= point[1] < top + height:
                self.turn(area, point[1] - (top + height / 2))
                point = self.spot(at)
        if point is None or click.on_screen(address, *self.ground, point=point):
            return tooltip.NONE
        return tooltip.at(self.game, round(point[0]), round(point[1]))

    def spot(self, at: int) -> tuple[float, float] | None:
        """The point of link number `at` of the line on screen, or None where its place is not known."""
        pieces = self.places().get(at)
        return textplace.aim(pieces) if pieces else None

    def places(self) -> dict[int, list[textplace.Rect]]:
        """Where the links of the line stand on screen, worked out from the text, its box in the gui file
        and the fonts (`textplace.places`)."""
        line = self.lines[self.at]
        if self.ground is None or self.record is None or self.window is None or 'address' not in line:
            return {}
        if self.sourced is None or self.sourced[0] is not self.record:
            self.sourced = self.record, widgets.sources(self.window, self.tables, self.record)[1]
        node = next((one for one in self.record['tree'] if one['address'] == line['address']), None)
        source = self.sourced[1].get(id(node))
        if source is None:
            return {}
        address, (nodes, scales, _) = int(line['address'], 16), self.ground
        rect = (*geometry.screen_pos(nodes, address, scales), *geometry.screen_size(nodes, address, scales))
        own, above = scales[address]
        return textplace.places(self.whole(line), textplace.box_of(source), rect, own * above)
