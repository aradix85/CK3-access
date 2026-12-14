"""Grabs an image of the game window without it having to be in the foreground.

The image is a yardstick, not a product: what the mod reads aloud comes from the widget tree.
Which window it is and where its drawing area lies comes from `product\\engine\\gamewindow.py`.
"""
import ctypes
import ctypes.wintypes as w

from PIL import Image

from product.engine import gamewindow

PW_RENDERFULLCONTENT = 2

_user32 = ctypes.windll.user32
_gdi32 = ctypes.windll.gdi32


class _Header(ctypes.Structure):
    _fields_ = [('biSize', w.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long),
                ('biPlanes', w.WORD), ('biBitCount', w.WORD), ('biCompression', w.DWORD),
                ('biSizeImage', w.DWORD), ('biXPelsPerMeter', ctypes.c_long),
                ('biYPelsPerMeter', ctypes.c_long), ('biClrUsed', w.DWORD),
                ('biClrImportant', w.DWORD)]


def grab(pid: int) -> tuple[Image.Image, int, int]:
    """Returns (image, width, height) of the game window's drawing area."""
    hwnd, outer_width, outer_height = gamewindow.window_of(pid)
    width, height = gamewindow.client_size(hwnd)
    dx, dy = gamewindow.borders(hwnd)

    hdc_screen = _user32.GetDC(0)
    hdc_memory = _gdi32.CreateCompatibleDC(hdc_screen)
    bitmap = _gdi32.CreateCompatibleBitmap(hdc_screen, outer_width, outer_height)
    _gdi32.SelectObject(hdc_memory, bitmap)
    _user32.PrintWindow(hwnd, hdc_memory, PW_RENDERFULLCONTENT)

    header = _Header()
    header.biSize = ctypes.sizeof(_Header)
    header.biWidth = outer_width
    header.biHeight = -outer_height
    header.biPlanes = 1
    header.biBitCount = 32
    buffer = ctypes.create_string_buffer(outer_width * outer_height * 4)
    _gdi32.GetDIBits(hdc_memory, bitmap, 0, outer_height, buffer, ctypes.byref(header), 0)

    _gdi32.DeleteObject(bitmap)
    _gdi32.DeleteDC(hdc_memory)
    _user32.ReleaseDC(0, hdc_screen)

    whole = Image.frombuffer('RGB', (outer_width, outer_height), buffer.raw, 'raw', 'BGRX', 0, 1)
    return whole.crop((dx, dy, dx + width, dy + height)), width, height


if __name__ == '__main__':
    import sys
    screenshot, b, h = grab(int(sys.argv[1]))
    screenshot.save(sys.argv[2])
    print(f'capture {int(b)}x{int(h)} written to {sys.argv[2]}')
