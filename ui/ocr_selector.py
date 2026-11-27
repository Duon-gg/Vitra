"""Screen-region selector used by the OCR fallback."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import win32con
import win32gui
from PIL import ImageTk

from ui.fluent_icons import glyph
from ui.typography import BODY


def select_screen_region(root: tk.Misc, on_selected: Callable[[tuple[int, int, int, int]], None]) -> None:
    overlay = tk.Toplevel(root)
    overlay.attributes("-fullscreen", True)
    overlay.attributes("-topmost", True)
    overlay.attributes("-alpha", 0.28)
    overlay.configure(bg="black")
    overlay.title("Vitra OCR")

    canvas = tk.Canvas(overlay, bg="#08111f", highlightthickness=0, cursor="crosshair")
    canvas.pack(fill=tk.BOTH, expand=True)
    hint = tk.Toplevel(overlay)
    hint.withdraw()
    hint.overrideredirect(True)
    hint.attributes("-topmost", True)
    scan_icon = ImageTk.PhotoImage(glyph("scan-text", "#FFFFFF", 24), master=hint)
    label = tk.Label(hint, text="Kéo chuột quanh vùng cần dịch • Esc để hủy",
                     image=scan_icon, compound="left", padx=12, pady=6,
                     font=(BODY, 15, "bold"), fg="#FFFFFF", bg="#172337")
    label.image = scan_icon  # type: ignore[attr-defined]  # Keep the Tk image alive.
    label.pack()
    hint.update_idletasks()
    x = overlay.winfo_rootx() + (overlay.winfo_width() - hint.winfo_reqwidth()) // 2
    y = overlay.winfo_rooty() + 16
    hint.geometry(f"+{x}+{y}")
    hwnd = win32gui.GetAncestor(hint.winfo_id(), win32con.GA_ROOT)
    style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
    win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, style | win32con.WS_EX_LAYERED
                           | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_NOACTIVATE)
    win32gui.SetLayeredWindowAttributes(hwnd, 0, 255, win32con.LWA_ALPHA)
    hint.deiconify()

    start: dict[str, int | None] = {"x": None, "y": None, "rect": None}

    def cancel(_event=None) -> None:
        overlay.destroy()

    def mouse_down(event: tk.Event) -> None:
        hint.withdraw()
        start["x"], start["y"] = event.x, event.y
        if start["rect"] is not None:
            canvas.delete(start["rect"])
        start["rect"] = canvas.create_rectangle(
            event.x,
            event.y,
            event.x,
            event.y,
            outline="#38bdf8",
            width=3,
            fill="#0ea5e9",
            stipple="gray25",
        )

    def mouse_move(event: tk.Event) -> None:
        if start["rect"] is not None and start["x"] is not None and start["y"] is not None:
            canvas.coords(start["rect"], start["x"], start["y"], event.x, event.y)

    def mouse_up(event: tk.Event) -> None:
        if start["x"] is None or start["y"] is None:
            return
        x1, x2 = sorted((int(start["x"]), int(event.x)))
        y1, y2 = sorted((int(start["y"]), int(event.y)))
        if x2 - x1 < 8 or y2 - y1 < 8:
            cancel()
            return
        root_x, root_y = overlay.winfo_rootx(), overlay.winfo_rooty()
        bbox = (root_x + x1, root_y + y1, root_x + x2, root_y + y2)
        overlay.destroy()
        root.after(120, lambda: on_selected(bbox))

    overlay.bind("<Escape>", cancel)
    canvas.bind("<ButtonPress-1>", mouse_down)
    canvas.bind("<B1-Motion>", mouse_move)
    canvas.bind("<ButtonRelease-1>", mouse_up)
    overlay.focus_force()
