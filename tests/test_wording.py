"""The reader's own sentences: one file per language, every key the code says stands in the English
one and every English sentence is said somewhere, a translation holds every sentence with the same
values and the forms its language counts with, and a sentence is put together without the game."""
import ast
import pathlib
import re

import pytest

from product.disk import gamewords, mapdata, mapfiles
from product.map import tallies
from product.reader import readerkeys
from product.reading import icons
from product.voice import wording

PRODUCT = pathlib.Path(__file__).resolve().parent.parent / 'product'
# The keys the code builds from a name: what a key of the reader does, a shortcut and a key of the
# game, a state icon, what a county borders, a crossing, a direction, and a sentence per faith,
# rite and culture.
BUILT = re.compile(r'^(does|shortcut|key|icon|edge|crossing|direction|tally_foreign|tally_own)_')


def base(key: str) -> str:
    """A key less the plural category behind it."""
    return re.sub(r'_(one|few|many|other)$', '', key)


def values(sentence: str) -> set[str]:
    return {found.group(1) for found in wording.VALUE.finditer(sentence)}


def literals() -> set[str]:
    """Every whole string the code of the product writes."""
    found: set[str] = set()
    for path in PRODUCT.rglob('*.py'):
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                found.add(node.value)
    return found


ENGLISH = wording.read(wording.WRITTEN)


def test_every_key_the_code_says_stands_in_the_english_file() -> None:
    said: set[str] = set()
    for path in PRODUCT.rglob('*.py'):
        said |= set(re.findall(r"wording\.say\(\s*'(\w+)'\s*[,)]", path.read_text(encoding='utf-8')))
    assert said and said <= {base(key) for key in ENGLISH}


def test_every_english_sentence_is_said_somewhere() -> None:
    """A sentence no code says is a sentence a translator translates for nothing."""
    written = literals()
    unused = {key for key in map(base, ENGLISH) if key not in written and not BUILT.match(key)}
    assert unused == set()


def test_the_keys_the_code_builds_from_a_name_all_stand_in_the_english_file() -> None:
    keys = {base(key) for key in ENGLISH}
    assert {readerkeys.does(key) for key in readerkeys.KEYS}         # every key of the reader says what it does
    assert {f'icon_{name}' for name in icons.STATES} <= keys
    assert {f'edge_{kind}' for kind in mapfiles.KINDS} <= keys
    assert {f'crossing_{how}' for _, _, how in mapfiles.special_links()} <= keys
    assert {f'direction_{name}' for name in mapdata.COMPASS.values()} <= keys
    assert {f'tally_{which}_{kind.lower()}' for which in ('foreign', 'own') for kind in tallies.GROUPS} <= keys


def test_a_sentence_that_counts_has_both_english_forms_and_no_plain_one() -> None:
    for key in ENGLISH:
        if key != base(key):
            assert f'{base(key)}_one' in ENGLISH and f'{base(key)}_other' in ENGLISH, key
            assert base(key) not in ENGLISH, key


def test_every_translation_holds_every_sentence_with_the_same_values_and_its_forms() -> None:
    files = sorted(wording.FOLDER.glob('reader_l_*.yml'))
    assert wording.path(wording.WRITTEN) in files
    english = {key: set().union(*(values(ENGLISH[one]) for one in ENGLISH if base(one) == key)) for key in map(base, ENGLISH)}
    # What the code says with a number: what has forms in English, and what says its number.
    counted = {base(key) for key in ENGLISH if key != base(key)} | {key for key, said in english.items() if 'count' in said}
    for file in files:
        language = file.name.removeprefix('reader_l_').removesuffix('.yml')
        assert language in wording.PLURAL, file.name
        assert file.read_text(encoding='utf-8-sig').startswith(f'l_{language}:'), file.name
        forms = {wording.PLURAL[language](count) for count in range(10000)}
        written = wording.read(language)
        for key, wanted in english.items():
            if key in written:
                found = values(written[key])
            else:
                assert key in counted, (file.name, key)       # only a sentence said with a number has forms
                assert all(f'{key}_{form}' in written for form in forms), (file.name, key)
                found = set().union(*(values(written[f'{key}_{form}']) for form in forms))
            assert found <= wanted | {'count'} and wanted - {'count'} <= found, (file.name, key)
        assert {base(key) for key in written} <= set(english), file.name


@pytest.mark.parametrize(('language', 'counts'), [
    ('english', {0: 'other', 1: 'one', 2: 'other', 21: 'other'}),
    ('french', {0: 'one', 1: 'one', 2: 'other'}),
    ('russian', {0: 'many', 1: 'one', 2: 'few', 4: 'few', 5: 'many', 11: 'many', 12: 'many', 21: 'one', 22: 'few',
                 111: 'many', 112: 'many', 1001: 'one'}),
    ('polish', {0: 'many', 1: 'one', 2: 'few', 5: 'many', 12: 'many', 21: 'many', 22: 'few', 102: 'few', 112: 'many'}),
    ('japanese', {0: 'other', 1: 'other', 2: 'other'}),
])
def test_the_plural_categories_are_those_of_cldr(language: str, counts: dict[int, str]) -> None:
    """CLDR's rules for whole numbers (plurals.xml, read 13 December 2026)."""
    assert {count: wording.PLURAL[language](count) for count in counts} == counts


def test_a_sentence_takes_its_values_and_its_form_by_the_count() -> None:
    assert wording.say('place_neighbours', count=1, names='Surrey') == '1 neighbouring county: Surrey'
    assert wording.say('place_neighbours', count=2, names='Essex, Surrey') == '2 neighbouring counties: Essex, Surrey'
    assert wording.fill('the $TIER|U$ of $NAME$', {'TIER': 'kingdom', 'NAME': 'England'}) == 'the Kingdom of England'
    with pytest.raises(KeyError):
        wording.fill('$place$: in the county of your capital', {})
    with pytest.raises(ValueError, match='format'):
        wording.fill('$NAME|L$', {'NAME': 'England'})
    assert wording.decimal(11.04, 1) == '11.0'


def test_the_reader_speaks_the_language_of_the_game_where_it_has_a_file_and_english_where_not(
        monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    (tmp_path / 'reader_l_english.yml').write_text('l_english:\n reader_on: "on"\n', encoding='utf-8')
    (tmp_path / 'reader_l_spanish.yml').write_text('﻿l_spanish:\n reader_on: "activado" # a comment\n',
                                                   encoding='utf-8')
    monkeypatch.setattr(wording, 'FOLDER', tmp_path)
    for language, said in (('spanish', 'activado'), ('german', 'on')):
        monkeypatch.setattr(gamewords, 'game_language', lambda language=language: language)
        wording.table.cache_clear()
        assert wording.say('reader_on') == said
    wording.table.cache_clear()
