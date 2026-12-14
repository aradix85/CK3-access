"""The explain key: the game's tooltip for a line, then the concepts it links to."""

from product.disk import concepts
from product.reader import readerbase
from product.reading import labels, reading
from product.voice import speech, wording


class Explain(readerbase.ReaderBase):
    """The explain key: the game's tooltip for a line, then the concepts it links to."""

    def links(self, line: reading.Line) -> list[str]:
        """The concepts the text of this line links to, read from memory, where the links are."""
        return concepts.named(self.raw(line))

    def explain(self) -> None:
        """Ctrl+right: the tooltip the game shows for this line, else the one the gui files predict when
        it is a whole sentence, and on the same line again the concepts they link to, one a press.

        The game's tooltip of an icon of the top bar came 0.13 second after the move, nine of nine
        (12 December 2026, Harold)."""
        if not self.lines:
            return
        place = (self.window, self.at)
        if self.explaining == place:
            while self.heard < len(self.terms):
                found = concepts.explained(self.terms[self.heard], labels.words_table())
                self.heard += 1
                if found:
                    speech.output(wording.say('concept', name=found[0],
                                              explanation=found[1] or wording.say('concept_only_in_game')))
                    return
            return
        line = self.lines[self.at]
        shown = self.tip(line)
        self.explaining, self.heard = place, 0
        self.terms = tuple(dict.fromkeys([*self.links(line), *shown.named]))
        if shown.lines:
            speech.output(', '.join(shown.lines))
        elif line['explain']:
            speech.output(line['explain'])
        else:
            speech.output(wording.say('no_tooltip'))
