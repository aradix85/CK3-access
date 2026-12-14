"""Every file of code ends its lines with LF alone, as the working documents do.

On 14 December 2026 three splits wrote thirty Python files with CRLF, and no check saw it.
"""
import pathlib

from tools import codechecks


def test_every_file_of_code_ends_its_lines_with_lf() -> None:
    assert [path for path in codechecks.code_files() if b'\r' in pathlib.Path(path).read_bytes()] == []
