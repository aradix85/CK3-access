"""A player record is older than its window when the gui file that declares it was written later.

Her decision of 7 December 2026 keeps the harvest on the newest version, and this is the list that
says what is left: the report names each such record with its player and route.
"""
import os
import pathlib
import time
from typing import Any

import pytest

from product import paths
from tools.ck3 import missing


def record(file: str, measured: str, route: str = 'shortcut F2') -> dict[str, Any]:
    return {'opened': True, 'route': route, 'file': file, 'measured': measured, 'player_name': 'Harold'}


def test_a_record_measured_before_its_file_was_written_is_named(monkeypatch: pytest.MonkeyPatch,
                                                               tmp_path: pathlib.Path) -> None:
    gui = tmp_path / 'game' / 'gui'
    gui.mkdir(parents=True)
    written = time.mktime((2026, 12, 3, 15, 2, 0, 0, 0, -1))
    for name in ('rewritten.gui', 'console.gui'):
        (gui / name).write_text('')
        os.utime(gui / name, (written, written))
    monkeypatch.setattr(paths, 'GAME', str(tmp_path))
    records: Any = {
        'before': record('gui/rewritten.gui', '2026-11-24 15:00'),
        'after': record('gui/rewritten.gui', '2026-12-07 14:00'),
        'console': record('gui/console.gui', '2026-11-24 15:00', 'GUI.CreateWidget'),
    }
    assert missing.older_than_files(records) == {'before': 'Harold: shortcut F2'}
