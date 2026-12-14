r"""Writes `product\disk\promotes.json` from the dump of the game's data types in `naslag\data_types`,
again after a patch once the dump is fetched again.

Usage:  python -m tools.ck3.promotes
"""
import glob
import json
import os
import pathlib
import re

from product import paths
from product.disk import datatypes


def promotes_from(folder: str) -> dict[str, str]:
    """Type.Call -> the type it gives, and a global call -> its type, from the dump of the data
    types: every promote, the calls that give an object rather than a value."""
    out: dict[str, str] = {}
    for path in sorted(glob.glob(os.path.join(folder, '*.txt'))):
        text = pathlib.Path(path).read_text(encoding='utf-8', errors='replace')
        for found in re.finditer(r'^(\S+)\nDefinition type: (Promote|Global promote)\nReturn type: (\w+)$', text, re.MULTILINE):
            out[found.group(1)] = found.group(3)
    return out


def main() -> None:
    found = promotes_from(os.path.join(paths.PROJECT, 'naslag', 'data_types'))
    written = {'about': 'Type.Call -> the type of object it gives, and a global call -> its type: every promote '
                        'in the dump of the data types of the game (naslag\\data_types), which `datatypes` walks '
                        'to know what a chain of data functions in a gui file gives. Written by '
                        'python -m tools.ck3.promotes.',
               'promotes': dict(sorted(found.items()))}
    datatypes.PROMOTES_FILE.write_text(json.dumps(written, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'{len(found)} promotes written')


if __name__ == '__main__':
    main()
