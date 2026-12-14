"""The reader's own sentences, in the language the game shows.

**Every sentence the product says that is not the game's own text stands in one file per
language**, `localization\\reader_l_<language>.yml` beside this module (her wish, 13 December
2026): wording and translation touch one file, and someone who wants to can translate the reader.
The file is in the format of the game's own localisation, a key, a colon and the sentence in
quotes, with `$name$` where a value goes, so a translator who knows the game's files knows this
one. The language is the game's (`gamewords.game_language`); where the reader has no file for it,
it speaks English, the language the sentences are written in.

**A sentence that counts** carries `$count$`, and a language whose words change with the number
writes it once per plural category, its key with `_one`, `_few`, `_many` or `_other` behind it:
"1 neighbouring county", "2 neighbouring counties". A plain key in a translation is one form for
every number, so each language decides by itself which sentences take forms. The categories are
CLDR's for whole numbers (its plurals.xml, read 13 December 2026, from the internet): one for 1
and other for the rest in English, German and Spanish, one for 0 and 1 in French; one, few and
many in Russian and Polish; other alone in Japanese, Korean and Chinese. CLDR gives French and
Spanish a many for whole millions, which no count of the reader comes near (the most it counts
are the counties of the map, under ten thousand), so it is left out.

**What stays out of the file is structure**: the comma that joins the parts of a line or the
items of a list, which NVDA speaks as a pause in every language. And words the game's own
identifiers give - a data function that names a number, a widget that names a mark - are the
game's, not the reader's.

Pure: putting a sentence together needs no game (`tests\\test_wording.py`).
"""
import functools
import pathlib
import re
from collections.abc import Callable

from product.disk import gamewords

FOLDER = pathlib.Path(__file__).with_name('localization')
WRITTEN = 'english'         # the language the sentences are written in, which every translation follows
# A value in a sentence, `$name$`, or with the game's format behind it, `$TIER|U$`: U writes the
# first letter as a capital, the one format the game's templates for a title use (13 December
# 2026, in all nine languages).
VALUE = re.compile(r'\$(\w+)(?:\|(\w+))?\$')
CATEGORIES = ('one', 'few', 'many', 'other')


def _slavic(count: int, one: bool) -> str:
    ones, tens = count % 10, count % 100
    if one:
        return 'one'
    return 'few' if 2 <= ones <= 4 and not 12 <= tens <= 14 else 'many'


# Language -> the plural category of a whole number, by CLDR's rules for whole numbers.
PLURAL: dict[str, Callable[[int], str]] = {
    'english': lambda n: 'one' if n == 1 else 'other',
    'german': lambda n: 'one' if n == 1 else 'other',
    'spanish': lambda n: 'one' if n == 1 else 'other',
    'french': lambda n: 'one' if n in (0, 1) else 'other',
    'russian': lambda n: _slavic(n, n % 10 == 1 and n % 100 != 11),
    'polish': lambda n: _slavic(n, n == 1),
    'japanese': lambda _n: 'other',
    'korean': lambda _n: 'other',
    'simp_chinese': lambda _n: 'other',
}


def path(language: str) -> pathlib.Path:
    return FOLDER / f'reader_l_{language}.yml'


def read(language: str) -> dict[str, str]:
    """Key -> sentence, from the reader's file for one language."""
    return gamewords.keyed(path(language).read_text(encoding='utf-8-sig').splitlines())


@functools.cache
def table() -> tuple[str, dict[str, str]]:
    """(the language, key -> sentence): the reader's file for the language of the game, or the
    English one where there is none, read once a run."""
    language = gamewords.game_language()
    if not path(language).exists():
        language = WRITTEN
    return language, read(language)


def fill(sentence: str, values: dict[str, object]) -> str:
    """A sentence with its values in place, `$name$` and the game's `$name|U$`, stopping at a value
    the sentence names and the caller does not give, and at a format the game does not use here."""
    def value(found: re.Match[str]) -> str:
        text = str(values[found.group(1)])
        if found.group(2) is None:
            return text
        if found.group(2) != 'U':
            raise ValueError(f'the format {found.group(2)!r} in {sentence!r} is not one this reader knows')
        return text[:1].upper() + text[1:]
    return VALUE.sub(value, sentence)


def form(sentences: dict[str, str], language: str, key: str, count: int | None) -> str:
    """The sentence for a key: the key itself, or for a count its form for that number."""
    if key in sentences or count is None:
        return sentences[key]
    return sentences[f'{key}_{PLURAL[language](count)}']


def say(key: str, count: int | None = None, **values: object) -> str:
    """The sentence for a key in the language of the game, its values in place; `count` picks
    the form of a sentence that counts, and is `$count$` in it."""
    language, sentences = table()
    if count is not None:
        values['count'] = count
    return fill(form(sentences, language, key, count), values)


def has(key: str) -> bool:
    """Does the file hold a sentence for this key: for the keys the game names, such as the words
    for a shortcut of the game, where a name the file does not know is said as the game writes it."""
    return key in table()[1]


def decimal(number: float, places: int) -> str:
    """A number with a fraction, written with the decimal point of the language."""
    return f'{number:.{places}f}'.replace('.', say('decimal_point'))
