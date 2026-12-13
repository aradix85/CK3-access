"""The window of the game as Windows holds it: which one it is, and the drawing area inside it.

A minimised game draws nothing. That also happens in windowed mode once the window has lost the
foreground for long enough, so it is not a property of fullscreen. `window_of` therefore restores
a minimised window itself with SW_SHOWNOACTIVATE, which makes the window draw again without
taking the foreground away from whatever the user is reading.

The size of the drawing area is part of the product: `onscreen.use_screen` asks `window_of` and
`client_size` at every start, the reader's included. A picture of the window is not, and lives in
`tools\\windowgrab.py`.
"""
import ctypes
import ctypes.wintypes as w

SW_SHOWNOACTIVATE = 4          # restore without taking the foreground; 9 would take it

_user32 = ctypes.windll.user32


def window_of(pid: int) -> tuple[int, int, int]:
    """The largest visible window of that process, with its outer size.

    Every route to the window starts here, so here the process is made DPI aware: from then on
    every rectangle is in physical pixels, those of the widget tree, not scaled by Windows."""
    _user32.SetProcessDPIAware()
    found: list[tuple[int, int, int]] = []

    def collect(hwnd: int, _lparam: int) -> bool:
        owner = w.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and _user32.IsWindowVisible(hwnd):
            r = w.RECT()
            _user32.GetWindowRect(hwnd, ctypes.byref(r))
            found.append((hwnd, r.right - r.left, r.bottom - r.top))
        return True

    _user32.EnumWindows(ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)(collect), 0)
    if not found:
        raise LookupError(f'process {int(pid)} has no visible window')
    hwnd, width, height = max(found, key=lambda v: v[1] * v[2])
    if _user32.IsIconic(hwnd):
        _user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        if _user32.IsIconic(hwnd):
            raise SystemExit('the game window stayed minimised after restoring it')
        r = w.RECT()
        _user32.GetWindowRect(hwnd, ctypes.byref(r))
        width, height = r.right - r.left, r.bottom - r.top
    return hwnd, width, height


def in_front(pid: int) -> bool:
    """Is a window of that process the foreground window? Only then does the game take a posted
    move as its hover point; behind another window that point stays with the real pointer
    (measured 9 December 2026)."""
    owner = w.DWORD()
    _user32.GetWindowThreadProcessId(_user32.GetForegroundWindow(), ctypes.byref(owner))
    return owner.value == pid


def pointer(pid: int) -> tuple[int, int]:
    """Where the real pointer stands, in points of the game's drawing area. That is where the
    game's hover point rests by itself, so it is where a tool puts it back."""
    hwnd, _, _ = window_of(pid)
    point = w.POINT()
    _user32.GetCursorPos(ctypes.byref(point))
    _user32.ScreenToClient(hwnd, ctypes.byref(point))
    return point.x, point.y


def client_size(hwnd: int) -> tuple[int, int]:
    """The drawing area inside the window, without title bar and border."""
    r = w.RECT()
    _user32.GetClientRect(hwnd, ctypes.byref(r))
    return r.right - r.left, r.bottom - r.top


def borders(hwnd: int) -> tuple[int, int]:
    """Where the drawing area starts inside the window: title bar and border.

    `PrintWindow` draws the whole window, title bar included. Treating that as the drawing area
    gives positions that sit one title bar too high, and clicks then land beside their target.
    """
    point = w.POINT(0, 0)
    _user32.ClientToScreen(hwnd, ctypes.byref(point))
    window = w.RECT()
    _user32.GetWindowRect(hwnd, ctypes.byref(window))
    return point.x - window.left, point.y - window.top
