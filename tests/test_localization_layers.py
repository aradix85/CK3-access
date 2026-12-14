"""The localization table holds the keys of every layer the engine loads, a later layer winning.

Until 11 December 2026 only `game\\localization\\english` was read. The engine keeps keys of its own
under `jomini\\localization`, sorted by subject and told apart by the language in the file name, and
`EFFECT_LIST_BULLET`, the bullet 406 lines of the concept descriptions quote, is one of them.
"""
import pathlib

import pytest

from product import paths
from product.disk import gamewords

# As the module has it: the tests read the game in English (conftest.py), and this one reads the setting.
GAME_LANGUAGE = gamewords.game_language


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
    assert gamewords.localization.__wrapped__() == {'AND': 'and', 'EFFECT_LIST_BULLET': '* ', 'SHARED': 'of the game',
                                                 'game_concept_gold': 'Gold'}
    # In the language the game is set to, the file of that language.
    monkeypatch.setattr(gamewords, 'game_language', lambda: 'french')
    assert gamewords.localization.__wrapped__() == {'EFFECT_LIST_BULLET': '- '}


def test_the_language_is_the_games_own_setting_or_else_its_default(monkeypatch: pytest.MonkeyPatch,
                                                                   tmp_path: pathlib.Path) -> None:
    """The setting in pdx_settings.txt, as the game writes it; with none, the default of the
    launcher's settings layout of the installed game, l_english on 1.21.1.1."""
    settings = tmp_path / 'pdx_settings.txt'
    settings.write_text('"System"={\n\t"language"={\n\t\tversion=0\n\t\tvalue="l_spanish"\n\t}\n}\n', encoding='utf-8')
    monkeypatch.setattr(paths, 'SETTINGS', str(settings))
    assert GAME_LANGUAGE() == 'spanish'
    settings.write_text('"System"={\n}\n', encoding='utf-8')
    assert GAME_LANGUAGE() == 'english'
