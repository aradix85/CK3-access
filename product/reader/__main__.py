"""Starts the reader on a running game: python -m product.reader <pid> [--echo] [--mute]."""
from product.reader import reader

if __name__ == '__main__':
    reader.main()
