"""Prints where the project found the game, its documents, the saves and its own folders.

Usage:  python -m tools.showpaths
"""
from product import paths


def main() -> None:
    for name in ('GAME', 'DOCS', 'PROJECT', 'WORK', 'EXE', 'SETTINGS', 'SAVES', 'ERROR_LOG'):
        print(f'{name!s:<13} {getattr(paths, name)}')


if __name__ == '__main__':
    main()
