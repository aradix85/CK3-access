"""The measures of the claims that need nothing but this disk: sizes, lines, files, JSON and the harvest."""
import glob
import json
import os
import pathlib

from product import paths


def expanded(part: str) -> str:
    """Placeholders instead of absolute paths, so a claim is not tied to one machine, `<workshop>`
    derived from the game folder."""
    game = paths.require('GAME')
    workshop = os.path.join(os.path.dirname(os.path.dirname(game)), 'workshop', 'content', '1158310')
    return (part.replace('<game>', game).replace('<project>', paths.PROJECT)
            .replace('<documents>', paths.require('DOCS')).replace('<workshop>', workshop))


def bytes_of(part: str) -> int:
    return os.path.getsize(expanded(part))


def lines_of(part: str) -> int:
    with open(expanded(part), 'rb') as file:
        return sum(1 for _ in file)


def files_in(part: str, pattern: str) -> int:
    root = expanded(part)
    return sum(len(glob.glob(os.path.join(map_, pattern))) for map_, _, _ in os.walk(root))


def json_field(part: str, *keys: str) -> object:
    value = json.loads(pathlib.Path(expanded(part)).read_text(encoding='utf-8'))
    for build_key in keys:
        value = value[build_key]
    return value


def json_keys(part: str, *skip: str) -> int:
    value = json.loads(pathlib.Path(expanded(part)).read_text(encoding='utf-8'))
    return len([k for k in value if k not in skip])


def harvest_total(part: str, field: str) -> int:
    """A number summed over the harvest records: the windows opened, or a field such as `boxes`
    and `confirmed`."""
    total = 0
    for name in sorted(glob.glob(os.path.join(expanded(part), '*.json'))):
        record = json.loads(pathlib.Path(name).read_text(encoding='utf-8'))
        if field == 'windows':
            total += 1 if record.get('opened') else 0
        else:
            total += record.get(field, 0)
    return total
