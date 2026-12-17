"""The concepts a text names, and what the game says each of them means.

A concept is a link in a text: `\\x15TOOLTIP:GAME_CONCEPT,<key> <the word shown>\\x15!`. A sighted
player rests the pointer on the word and reads its tooltip, and from there on a word inside that
tooltip. The name and the explanation of every concept stand on disk (`game_concept_<key>` and
`game_concept_<concept>_desc`, read and counted 11 December 2026: 1270 concepts, 1937 aliases, an
alias shares the explanation of its concept), and what the game showed for two of them was the
sentence of the files. So the reader finds the links in the text as memory holds it and says each
from the files, with no pointer to steer onto a word.

**What the files cannot say** is an explanation with a data function in it, which only the game
fills in: such a concept gives its name and no explanation (`None`), and the caller says so.

Product side: nothing here loads a measuring tool.
"""
import glob
import os
import re

from product import paths

LINK = re.compile('\x15TOOLTIP:GAME_CONCEPT,(\\w+) ')
# In a sentence of the files: `[key|E]` is a concept by its name, `$key$` another sentence,
# `#tag text#!` formatting around text, and any other `[...]` a data function of the game.
NAMED = re.compile(r'\[(\w+)\|[A-Za-z]\]')
SENTENCE = re.compile(r'\$(\w+)\$')
FORMAT = re.compile(r'#[A-Za-z_;:]+ |#!')
FUNCTION = re.compile(r'\[[^\]]*\]')
ALIASES: dict[str, str] | None = None


def named(text: str) -> list[str]:
    """The keys of the concepts a text links to, in the order it names them, each once."""
    found: list[str] = []
    for key in LINK.findall(text):
        if key not in found:
            found.append(key)
    return found


def aliases() -> dict[str, str]:
    """Alias -> the concept it stands for, from common\\game_concepts; a concept stands for itself."""
    global ALIASES
    if ALIASES is None:
        if paths.GAME is None:
            raise SystemExit('the folder of the game is not known, so neither are its concepts')
        ALIASES = {}
        for path in sorted(glob.glob(os.path.join(paths.GAME, 'game', 'common', 'game_concepts', '*.txt'))):
            with open(path, encoding='utf-8-sig') as handle:
                text = re.sub('#.*', '', handle.read())
            # A concept starts at the margin and runs to the next one: some are one line, `key = {}`.
            heads = list(re.finditer(r'^(\w+)\s*=\s*\{', text, re.MULTILINE))
            for head, after in zip(heads, [*heads[1:], None], strict=True):
                concept = head.group(1)
                ALIASES[concept] = concept
                # a concept may write several alias blocks, intrigue_lifestyle four
                for block in re.findall(r'alias\s*=\s*\{([^}]*)\}', text[head.end():after.start() if after else len(text)]):
                    for alias in block.split():
                        ALIASES[alias] = concept
    return ALIASES


def plain(sentence: str, words: dict[str, str], depth: int = 0) -> str | None:
    """A sentence of the files as a player reads it, or None when the game has to fill it in."""
    if depth > 4:
        return None
    sentence = NAMED.sub(lambda found: words.get(f'game_concept_{found.group(1)}', found.group(1)), sentence)
    missing = False

    def other(found: re.Match[str]) -> str:
        nonlocal missing
        inner = plain(words[found.group(1)], words, depth + 1) if found.group(1) in words else None
        missing = missing or inner is None
        return inner or ''

    sentence = SENTENCE.sub(other, sentence)
    sentence = FORMAT.sub('', sentence)
    if missing or FUNCTION.search(sentence):
        return None
    return ' '.join(sentence.replace('\\n', ' ').split())


def mentions(key: str, words: dict[str, str]) -> list[str]:
    """The keys of the concepts the explanation of this one names, as the files write it."""
    return NAMED.findall(words.get(f'game_concept_{aliases().get(key)}_desc', ''))


def explained(key: str, words: dict[str, str]) -> tuple[str, str | None] | None:
    """(the name of the concept, its explanation or None when only the game can give it) for a
    key a text links to; None for a key the files do not know."""
    concept = aliases().get(key)
    name = words.get(f'game_concept_{key}')
    if name is None or name.startswith('@'):        # an alias that is only the icon of its concept
        name = words.get(f'game_concept_{concept}') if concept else None
    if concept is None or name is None:
        return None
    told = words.get(f'game_concept_{concept}_desc')
    return plain(name, words) or name, plain(told, words) if told else None
