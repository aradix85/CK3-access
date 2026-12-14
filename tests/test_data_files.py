"""How the product reads its own data files, written in the game's format, without the game.

The tuning stood in JSON until 14 December 2026; in the game's format the C++ reader needs one
grammar, the one it needs for the gui files anyway.
"""
import pathlib

import pytest

from product import paths
from product.disk import guiparse


def test_the_product_carries_no_json() -> None:
    """Her decision of 13 December 2026: the product's tuning stands in the game's format."""
    assert [path.name for path in pathlib.Path(paths.PROJECT, 'product').rglob('*.json')] == []


def test_a_data_file_reads_as_json_would(tmp_path: pathlib.Path) -> None:
    """Keys become a dict and bare values a list, yes and no a truth, a number a number."""
    path = tmp_path / 'tuning.txt'
    path.write_text('# a comment\n'
                    'grid = 100\nfactor = 1.25\nnorth = -5\non = yes\noff = no\nname = Ctrl+F1\n'
                    'regions = { custom_england world_europe }\n'
                    'keys = { { key = Up step = { 0 1 } } { key = F12 } }\n'
                    'empty = { }\n', encoding='utf-8')
    assert guiparse.data(path) == {
        'grid': 100, 'factor': 1.25, 'north': -5, 'on': True, 'off': False, 'name': 'Ctrl+F1',
        'regions': ['custom_england', 'world_europe'],
        'keys': [{'key': 'Up', 'step': [0, 1]}, {'key': 'F12'}],
        'empty': []}
    assert [type(v) for v in guiparse.data(path).values()][:5] == [int, float, int, bool, bool]


def test_a_byte_order_mark_is_no_part_of_the_first_key(tmp_path: pathlib.Path) -> None:
    """An editor may write one; 41 gui files of the game start with one."""
    path = tmp_path / 'tuning.txt'
    path.write_text('grid = 100\n', encoding='utf-8-sig')
    assert guiparse.data(path) == {'grid': 100}


@pytest.mark.parametrize('text',['grid = 100\ngrid = 64\n', 'keys = { { key = Up key = Down } }\n',
                                  'regions = { custom_england north = 1 }\n'])
def test_a_key_twice_or_beside_a_bare_value_is_a_fault(tmp_path: pathlib.Path, text: str) -> None:
    path = tmp_path / 'tuning.txt'
    path.write_text(text, encoding='utf-8')
    with pytest.raises(guiparse.GuiError):
        guiparse.data(path)
