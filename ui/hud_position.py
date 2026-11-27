"""HUD placement in physical pixels of the target monitor's work area."""

import ctypes
from collections.abc import Iterable

import win32api

Rect = tuple[int, int, int, int]


def union_rects(rects: Iterable[Rect]) -> Rect | None:
    valid = [r for r in rects if r[2] > r[0] and r[3] > r[1]]
    if not valid:
        return None
    return (min(r[0] for r in valid), min(r[1] for r in valid),
            max(r[2] for r in valid), max(r[3] for r in valid))


def work_area(rect: Rect) -> tuple[Rect, float]:
    monitor = win32api.MonitorFromRect(rect, 2)
    dpi_x, dpi_y = ctypes.c_uint(96), ctypes.c_uint(96)
    ctypes.windll.shcore.GetDpiForMonitor(ctypes.c_void_p(int(monitor)), 0,
                                         ctypes.byref(dpi_x), ctypes.byref(dpi_y))
    return win32api.GetMonitorInfo(monitor)["Work"], dpi_x.value / 96


def cursor_region(point: tuple[int, int], scale: float) -> Rect:
    x, y = point
    dx, dy = round(150 * scale), round(10 * scale)
    return x - dx, y - dy, x + dx, y + dy


def place_hud(region: Rect, work: Rect, width: int, height: int, scale: float) -> tuple[int, int]:
    left, top, right, bottom = region
    x0, y0, x1, y1 = work
    gap = round(8 * scale)
    xmax, ymax = max(x0, x1-width), max(y0, y1-height)
    def clamp_x(x: int) -> int:
        return min(xmax, max(x0, x))
    def clamp_y(y: int) -> int:
        return min(ymax, max(y0, y))
    # Only move along the aligned edge until all four preferred sides fail.
    candidates = [(clamp_x(left), bottom+gap), (clamp_x(left), top-gap-height),
                  (right+gap, clamp_y(top)), (left-gap-width, clamp_y(top))]
    for x, y in candidates:
        if x0 <= x <= xmax and y0 <= y <= ymax:
            return x, y
    clamped = [(clamp_x(x), clamp_y(y)) for x, y in candidates]
    clamped.extend([(x0, y0), (xmax, y0), (x0, ymax), (xmax, ymax)])
    def overlap(point: tuple[int, int]) -> int:
        x, y = point
        return max(0, min(x+width, right)-max(x, left)) * max(0, min(y+height, bottom)-max(y, top))
    return min(clamped, key=overlap)
