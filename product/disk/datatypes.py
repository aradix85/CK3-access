"""What the game's data types say a chain of data functions in a gui file gives.

A gui file fills a text or acts on a click with a chain of data functions, `HoldingView.GetCountyTitle.GetName`.
Which object each step gives is in the dump of the game's data types (`naslag\\data_types`): a
promote is a call that gives an object rather than a value. `promotes.txt` keeps them all, 2455 on
1.21.1.1, written again after a patch with `python -m tools.ck3.promotes`.

Product side: the place key and the reading of a window ask this, so nothing here loads a measuring
tool.
"""
import pathlib
import re

from product.disk import guiparse

PROMOTES_FILE = pathlib.Path(__file__).with_name('promotes.txt')
# A call that gives the name of its object: GetName, GetNameNoTooltip, GetNameNoTierNoTooltip,
# GetBaseName.
NAME_CALL = re.compile(r'^Get(Base)?Name\w*$')
CHAIN = re.compile(r'\[([A-Za-z_][\w.]*)')
SENTENCE = re.compile(r'\$(\w+)\$')


PROMOTES: dict[str, str] = guiparse.data(PROMOTES_FILE)


def object_of(chain: str) -> str | None:
    """The type of the object the last call of a chain is made on, or None when the chain passes a
    call the data types do not know: `Character.GetID` is made on a Character, and so is
    `GuestItem.GetCharacter.GetName`."""
    parts = chain.split('.')
    if len(parts) < 2:
        return None
    kind: str | None = PROMOTES.get(parts[0], parts[0])
    for part in parts[1:-1]:
        kind = PROMOTES.get(f'{kind}.{part}')
        if kind is None:
            return None
    return kind


def kind_of(chain: str) -> str | None:
    """The type of the object whose name a chain of data functions gives, or None when the chain
    gives no name or passes a call the data types do not know."""
    return object_of(chain) if NAME_CALL.match(chain.split('.')[-1]) else None


def chains(source: str | None, words: dict[str, str], depth: int = 0) -> list[str]:
    """The chains of data functions in what a gui file writes into a text: its own, or those of
    the sentence behind its key, and of the sentences that one names."""
    if not source or depth > 3:
        return []
    if '[' in source:
        return CHAIN.findall(source)
    sentence = words.get(source)
    if sentence is None:
        return []
    return CHAIN.findall(sentence) + [chain for other in SENTENCE.findall(sentence)
                                      for chain in chains(other, words, depth + 1)]
