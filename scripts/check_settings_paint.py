"""Windows visual regression check. Run with python -m scripts.check_settings_paint OUTPUT_DIR."""

import ctypes
import os

if __name__ == "__main__":
    user32 = ctypes.windll.user32
    user32.CreateDesktopW.restype = ctypes.c_void_p
    desktop = user32.CreateDesktopW(f"VitraPaint{os.getpid()}", None, None, 0, 0x1FF, None)
    assert desktop and user32.SetThreadDesktop(ctypes.c_void_p(desktop))

import sys
from pathlib import Path
from unittest.mock import patch

import win32con
import win32gui
import win32ui
from PIL import Image, ImageChops


def capture(hwnd, *, live=False):
    _, _, width, height = win32gui.GetClientRect(hwnd)
    handle = win32gui.GetDC(hwnd)
    source = win32ui.CreateDCFromHandle(handle)
    target = source.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(source, width, height)
    old = target.SelectObject(bitmap)
    try:
        if live:
            target.BitBlt((0, 0), (width, height), source, (0, 0), win32con.SRCCOPY)
        else:
            assert ctypes.windll.user32.PrintWindow(hwnd, target.GetSafeHdc(), 3)
        return Image.frombytes("RGB", (width, height), bitmap.GetBitmapBits(True), "raw", "BGRX")
    finally:
        target.SelectObject(old)
        target.DeleteDC()
        del source
        win32gui.ReleaseDC(hwnd, handle)
        win32gui.DeleteObject(bitmap.GetHandle())


def settled_image(root, hwnd):
    previous = None
    for _ in range(20):
        root.update()
        ctypes.windll.user32.RedrawWindow(
            hwnd, None, None, win32con.RDW_INVALIDATE | win32con.RDW_ALLCHILDREN | win32con.RDW_UPDATENOW
        )
        ctypes.windll.dwmapi.DwmFlush()
        root.after(120, root.quit)
        root.mainloop()
        image = capture(hwnd)
        if previous is not None and image.tobytes() == previous.tobytes():
            return image
        previous = image
    raise AssertionError("Window did not settle within 20 captures")


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def check_hover(root, hwnd, rows, output, name):
    root.update()
    idle = capture(hwnd, live=True)
    # Cross multiple rows before Tk has a chance to paint the previous one.
    for _ in range(8):
        for row in (*rows, *reversed(rows)):
            row.event_generate("<Enter>", detail="NotifyNonlinear")
            row.event_generate("<Leave>", detail="NotifyNonlinear")
    root.update()
    ctypes.windll.dwmapi.DwmFlush()
    actual = capture(hwnd, live=True)
    if ImageChops.difference(idle, actual).getbbox():
        actual.save(output / f"{name}-rapid-hover.png")
        raise AssertionError("Rapid pointer crossings changed the idle frame")
    # Read the actual client pixels before asking Windows to repaint. PrintWindow
    # alone could conceal stale pixels left by an earlier hover.
    previous = None
    for index in (*range(len(rows)), *reversed(range(len(rows)))):
        if previous is not None:
            previous.event_generate("<Leave>", detail="NotifyNonlinear")
        row = rows[index]
        row.event_generate("<Enter>", detail="NotifyNonlinear")
        root.update()
        ctypes.windll.dwmapi.DwmFlush()
        actual = capture(hwnd, live=True)
        changed = ImageChops.difference(idle, actual).getbbox()
        marker = row.children["hover_marker"]
        left, top = win32gui.ScreenToClient(hwnd, (marker.winfo_rootx(), marker.winfo_rooty()))
        expected = (left, top, left + marker.winfo_width(), top + marker.winfo_height())
        if changed != expected:
            raise AssertionError(f"Hover changed {changed}, expected only the gutter {expected}")
        ctypes.windll.user32.RedrawWindow(
            hwnd, None, None, win32con.RDW_INVALIDATE | win32con.RDW_ALLCHILDREN | win32con.RDW_UPDATENOW
        )
        # Tk labels can queue their text paint after Windows erases the background.
        # Compare the live hover frame against a completed reference repaint.
        root.update()
        ctypes.windll.dwmapi.DwmFlush()
        repainted = capture(hwnd, live=True)
        difference = ImageChops.difference(actual, repainted).getbbox()
        if difference:
            actual.save(output / f"{name}-stale-{index}.png")
            repainted.save(output / f"{name}-repainted-{index}.png")
            raise AssertionError(f"Stale hover pixels at {difference}")
        if index == 0:
            actual.save(output / f"{name}-hover.png")
        previous = row
    if previous is not None:
        previous.event_generate("<Leave>", detail="NotifyNonlinear")


def painted(widget, colors, option):
    value = widget._apply_appearance_mode(widget.cget(option))
    target = tuple(channel // 257 for channel in widget.winfo_rgb(value))
    return sum(count for count, rgb in colors
               if max(abs(a - b) for a, b in zip(rgb, target, strict=True)) <= 18) >= 3


def check_page_crossings(root, hwnd, pane, output, name):
    """Sweep visible native controls and labels, including those below the fold."""
    canvas = pane.canvas
    original, end = canvas.yview()
    visible_fraction = end - original
    seen = set()
    position = 0.0
    while True:
        canvas.yview_moveto(position)
        root.update()
        first, last = canvas.yview()
        top = canvas.winfo_rooty()
        bottom = top + canvas.winfo_height()
        targets = [w for w in descendants(pane.active)
                   if not w.winfo_children() and w.winfo_ismapped()
                   and top <= w.winfo_rooty() + w.winfo_height() // 2 < bottom]
        assert targets, name
        idle = capture(hwnd, live=True)
        for widget in (*targets, *reversed(targets)):
            widget.event_generate("<Enter>", detail="NotifyNonlinear")
            root.update_idletasks()
            widget.event_generate("<Leave>", detail="NotifyNonlinear")
            seen.add(str(widget))
        root.update()
        ctypes.windll.dwmapi.DwmFlush()
        actual = capture(hwnd, live=True)
        difference = ImageChops.difference(idle, actual).getbbox()
        if difference:
            idle.save(output / f"{name}-controls-before.png")
            actual.save(output / f"{name}-controls-after.png")
            raise AssertionError(f"{name} controls failed to restore at {difference}, scroll {first}")
        rows = [w for w in descendants(pane.active) if "hover_marker" in w.children
                and w.winfo_ismapped() and top <= w.winfo_rooty()
                and w.winfo_rooty() + w.winfo_height() <= bottom]
        if rows:
            check_hover(root, hwnd, rows, output, f"{name}-{first:.3f}")
            root.update()
        if last >= 1:
            break
        position = min(1, first + visible_fraction * .75)
    canvas.yview_moveto(original)
    root.update()
    print(name, len(seen), "hover targets", flush=True)


def main(output):
    import tkinter as tk

    import customtkinter as ctk

    from ui import settings
    from utils import config

    root = tk.Tk()
    root.withdraw()
    output.mkdir(parents=True, exist_ok=True)
    with (
        patch.dict(config.config, dict(config.DEFAULT_CONFIG, theme="light", sound_enabled=False, browser_bridge_token="vitra-demo", glossary={"AI": "Trí tuệ nhân tạo"})),
        patch.object(settings.cloudflare, "credentials", return_value=None),
        patch.object(settings.tray, "read_daily_usage", return_value=180),
    ):
        settings.open_settings_window(root, lambda: None)
        win = settings.settings_window
        assert win is not None
        root.update()
        hwnd = win32gui.GetAncestor(win.winfo_id(), win32con.GA_ROOT)
        widgets = list(descendants(win))
        buttons = {w.cget("text"): w for w in widgets if isinstance(w, ctk.CTkButton)}
        buttons["Giao diện"].invoke()
        root.update()
        widgets = list(descendants(win))
        segment = next(
            w
            for w in widgets
            if isinstance(w, ctk.CTkSegmentedButton) and "Theo hệ thống" in w.cget("values")
        )
        states = [(820, 640, "light"), (1280, 800, "dark"), (820, 640, "dark"), (1280, 800, "light")]
        pages = {"general": "Cài đặt chung", "performance": "Hiệu năng", "appearance": "Giao diện",
                 "models": "Mô hình offline", "integrations": "Browser & OCR", "glossary": "Từ điển"}
        baseline: dict[str, Image.Image] = {}
        pane = next(w for w in widgets if isinstance(w, settings._ScrollPane) and not w.autohide)
        for width, height, theme in states + list(reversed(states)) + states:
            buttons["Giao diện"].invoke()
            root.update()
            segment._buttons_dict["Theo hệ thống"].invoke()
            segment._buttons_dict["Sáng" if theme == "light" else "Tối"].invoke()
            win.geometry(f"{width}x{height}+40+40")
            for key, title in pages.items():
                buttons[title].invoke()
                root.after(500, root.quit)
                root.mainloop()
                shot = settled_image(root, hwnd)
                assert shot.size == (width, height)
                if key == "general":
                    labels = [
                        w.cget("text") for w in descendants(win) if isinstance(w, (ctk.CTkLabel, tk.Label)) and w.winfo_ismapped() and not isinstance(w.master, ctk.CTkLabel)
                    ]
                    for text in ("Mô hình", "Dự phòng", "SEA-LION v4 27B", "Argos"):
                        assert labels.count(text) == 1, text
                    assert any("180 / 10.000 Neurons" in text for text in labels)
                    fields = [
                        w for w in widgets if isinstance(w, ctk.CTkEntry) and w.get() == "F2" and w.winfo_ismapped()
                    ]
                    accent_label = next(
                        w
                        for w in widgets
                        if isinstance(w, tk.Label) and w.cget("text") == "Tự chuẩn hóa tiếng Việt không dấu"
                    )
                    toggle = next(
                        w for w in descendants(accent_label.master) if isinstance(w, ctk.CTkSwitch)
                    )
                    assert len(fields) == 1 and toggle.winfo_ismapped()
                    for widget in (fields[0], toggle):
                        x = widget.winfo_rootx() - win.winfo_rootx()
                        y = widget.winfo_rooty() - win.winfo_rooty()
                        area = shot.crop((x, y, x + widget.winfo_width(), y + widget.winfo_height()))
                        # A blank background can pass geometry checks even when the control is missing.
                        parts = (
                            ("button_color", "progress_color" if toggle.get() else "fg_color")
                            if widget is toggle else ("text_color", "fg_color")
                        )
                        colors = area.convert("RGB").getcolors(area.width * area.height)
                        if not all(painted(widget, colors, option) for option in parts):
                            shot.save(output / f"{theme}-{width}-missing-control.png")
                            raise AssertionError(f"{widget} missing from {(x, y, area.width, area.height)}")
                name = f"{key}-{theme}-{width}"
                check_page_crossings(root, hwnd, pane, output, name)
                if name in baseline:
                    difference = ImageChops.difference(baseline[name], shot)
                    if difference.getbbox():
                        difference.save(output / f"{name}-difference.png")
                        shot.save(output / f"{name}-changed.png")
                        raise AssertionError(f"{name} changed at {difference.getbbox()}")
                else:
                    baseline[name] = shot
                    shot.save(output / f"{name}.png")
                print(name, "OK", flush=True)
        root.destroy()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
