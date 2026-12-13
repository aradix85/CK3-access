"""The localization table holds the keys of every layer the engine loads, a later layer winning.

Until 11 December 2026 only `game\\localization\\english` was read. The engine keeps keys of its own
under `jomini\\localization`, sorted by subject and told apart by the language in the file name, and
`EFFECT_LIST_BULLET`, the bullet 406 lines of the concept descriptions quote, is one of them.
"""
import pathlib

import pytest

from tools import paths
from tools.ck3 import guimap


def write(path: pathlib.Path, *lines: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('l_english:\n' + ''.join(f' {line}\n' for line in lines), encoding='utf-8-sig')


def test_every_layer_is_read_by_language_and_the_later_layer_wins(monkeypatch: pytest.MonkeyPatch,
                                                                 tmp_path: pathlib.Path) -> None:
    write(tmp_path / 'clausewitz' / 'localization' / 'text_utils' / 'core_l_english.yml', 'AND: "and"')
    write(tmp_path / 'jomini' / 'localization' / 'jomini' / 'script_system' / 'script_system_l_english.yml',
          'EFFECT_LIST_BULLET: "* "', 'SHARED: "of jomini"')
    write(tmp_path / 'jomini' / 'localization' / 'jomini' / 'script_system' / 'script_system_l_french.yml',
          'EFFECT_LIST_BULLET: "- "')
    write(tmp_path / 'game' / 'localization' / 'english' / 'concepts_l_english.yml', 'game_concept_gold: "Gold"')
    write(tmp_path / 'game' / 'localization' / 'jomini' / 'override_l_english.yml', 'SHARED: "of the game"')
    monkeypatch.setattr(paths, 'GAME', str(tmp_path))
    monkeypatch.setattr(paths, 'DOCS', str(tmp_path / 'documents'))
    # The table is read once a run; this reads it afresh from the folder above, and keeps nothing.
    assert guimap.localization.__wrapped__() == {'AND': 'and', 'EFFECT_LIST_BULLET': '* ', 'SHARED': 'of the game',
                                                 'game_concept_gold': 'Gold'}
