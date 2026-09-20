"""Lightweight floating translation HUD popover for Windows."""

from __future__ import annotations

import logging
import math
import tkinter as tk
from typing import Any

from core import clipboard
from utils import config

LOGGER = logging.getLogger("vitra.hud")


def calculate_hud_position(
    cursor_x: int,
    cursor_y: int,
    hud_width: int,
    hud_height: int,
    screen_width: int,
    screen_height: int,
    offset_x: int = 16,
    offset_y: int = 16,
    margin: int = 12,
) -> tuple[int, int]:
    """Calculate clamped window coordinates near the cursor to stay within screen boundaries."""
    target_x = cursor_x + offset_x
    target_y = cursor_y + offset_y

    if target_x + hud_width > screen_width - margin:
        # Flip to the left of the cursor
        target_x = cursor_x - hud_width - offset_x
    if target_y + hud_height > screen_height - margin:
        # Flip above the cursor
        target_y = cursor_y - hud_height - offset_y

    # Clamp to boundaries
    max_x = max(margin, screen_width - hud_width - margin)
    max_y = max(margin, screen_height - hud_height - margin)
    clamped_x = max(margin, min(max_x, target_x))
    clamped_y = max(margin, min(max_y, target_y))
    return clamped_x, clamped_y


class FloatingHUD:
    """Non-intrusive floating HUD widget."""

    LIGHT_PALETTE: dict[str, str] = {
        "BG_COLOR": "#FFFFFF",
        "PANEL_BG": "#F8FAFC",
        "BORDER_COLOR": "#CBD5E1",
        "TEXT_COLOR": "#0F172A",
        "MUTED_COLOR": "#64748B",
        "ACCENT_COLOR": "#0284C7",
        "BTN_BG": "#0284C7",
        "BTN_HOVER": "#0369A1",
        "BTN_TEXT": "#FFFFFF",
    }
    DARK_PALETTE: dict[str, str] = {
        "BG_COLOR": "#0F172A",
        "PANEL_BG": "#1E293B",
        "BORDER_COLOR": "#334155",
        "TEXT_COLOR": "#F8FAFC",
        "MUTED_COLOR": "#94A3B8",
        "ACCENT_COLOR": "#38BDF8",
        "BTN_BG": "#2563EB",
        "BTN_HOVER": "#1D4ED8",
        "BTN_TEXT": "#FFFFFF",
    }

    BG_COLOR = LIGHT_PALETTE["BG_COLOR"]
    PANEL_BG = LIGHT_PALETTE["PANEL_BG"]
    BORDER_COLOR = LIGHT_PALETTE["BORDER_COLOR"]
    TEXT_COLOR = LIGHT_PALETTE["TEXT_COLOR"]
    MUTED_COLOR = LIGHT_PALETTE["MUTED_COLOR"]
    ACCENT_COLOR = LIGHT_PALETTE["ACCENT_COLOR"]
    BTN_BG = LIGHT_PALETTE["BTN_BG"]
    BTN_HOVER = LIGHT_PALETTE["BTN_HOVER"]

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.window: tk.Toplevel | None = None
        self._after_id: str | None = None
        self._seconds_left: float = 0.0
        self._is_paused = False
        self._current_text = ""

    def _get_palette(self) -> dict[str, str]:
        theme = str(config.config.get("theme", "light")).lower()
        return self.DARK_PALETTE if theme == "dark" else self.LIGHT_PALETTE

    def is_visible(self) -> bool:
        return bool(self.window and self.window.winfo_exists() and self.window.winfo_viewable())

    def show(
        self,
        translated_text: str,
        title: str = "Bản dịch Vitra",
        position: tuple[int, int] | None = None,
    ) -> None:
        """Show or update the floating HUD with the given translated text."""
        if not config.config.get("floating_hud_enabled", True) or not translated_text.strip():
            return

        def _render() -> None:
            self._render_window(translated_text.strip(), title, position)

        self.root.after(0, _render)

    def _render_window(
        self,
        translated_text: str,
        title: str,
        position: tuple[int, int] | None,
    ) -> None:
        self._cancel_timer()
        self._current_text = translated_text
        timeout = float(config.config.get("floating_hud_timeout_seconds", 6.0))
        self._seconds_left = max(2.0, timeout)
        self._is_paused = False

        if self.window is None or not self.window.winfo_exists():
            self._create_window()

        assert self.window is not None
        self._apply_palette()
        display_title = title if title.startswith("✦") else f"✦ {title}"
        self._title_label.config(text=display_title)
        self._text_widget.config(state=tk.NORMAL)
        self._text_widget.delete("1.0", tk.END)
        self._text_widget.insert("1.0", translated_text)
        self._text_widget.config(state=tk.DISABLED)

        self._copy_btn.config(text="Sao chép", state=tk.NORMAL)
        self._update_timer_label()

        self.window.update_idletasks()
        hud_w = max(280, min(480, self.window.winfo_reqwidth()))
        hud_h = max(120, min(360, self.window.winfo_reqheight()))

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()

        if position is None:
            cursor_x = self.root.winfo_pointerx()
            cursor_y = self.root.winfo_pointery()
        else:
            cursor_x, cursor_y = position

        target_x, target_y = calculate_hud_position(cursor_x, cursor_y, hud_w, hud_h, screen_w, screen_h)
        self.window.geometry(f"{hud_w}x{hud_h}+{target_x}+{target_y}")
        self.window.deiconify()
        self.window.lift()

        self._start_countdown()

    def _apply_palette(self) -> None:
        palette = self._get_palette()
        if self.window and self.window.winfo_exists():
            self.window.config(bg=palette["BORDER_COLOR"])
            self._outer_frame.config(bg=palette["BORDER_COLOR"])
            self._main_frame.config(bg=palette["BG_COLOR"])
            self._header_frame.config(bg=palette["BG_COLOR"])
            self._title_label.config(fg=palette["ACCENT_COLOR"], bg=palette["BG_COLOR"])
            self._close_btn.config(fg=palette["MUTED_COLOR"], bg=palette["BG_COLOR"])
            self._content_frame.config(bg=palette["PANEL_BG"])
            self._text_widget.config(
                bg=palette["PANEL_BG"],
                fg=palette["TEXT_COLOR"],
                insertbackground=palette["ACCENT_COLOR"],
            )
            self._footer_frame.config(bg=palette["BG_COLOR"])
            self._copy_btn.config(
                bg=palette["BTN_BG"],
                fg=palette["BTN_TEXT"],
                activebackground=palette["BTN_HOVER"],
                activeforeground="#FFFFFF",
            )
            self._timer_label.config(fg=palette["MUTED_COLOR"], bg=palette["BG_COLOR"])

    def _create_window(self) -> None:
        palette = self._get_palette()
        self.window = tk.Toplevel(self.root)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.config(bg=palette["BORDER_COLOR"])

        # Container frame providing subtle border
        self._outer_frame = tk.Frame(self.window, bg=palette["BORDER_COLOR"], padx=1, pady=1)
        self._outer_frame.pack(fill=tk.BOTH, expand=True)

        self._main_frame = tk.Frame(self._outer_frame, bg=palette["BG_COLOR"], padx=10, pady=8)
        self._main_frame.pack(fill=tk.BOTH, expand=True)

        # Header
        self._header_frame = tk.Frame(self._main_frame, bg=palette["BG_COLOR"])
        self._header_frame.pack(fill=tk.X, pady=(0, 6))

        self._title_label = tk.Label(
            self._header_frame,
            text="✦ Vitra",
            font=("Segoe UI", 9, "bold"),
            fg=palette["ACCENT_COLOR"],
            bg=palette["BG_COLOR"],
        )
        self._title_label.pack(side=tk.LEFT)

        self._close_btn = tk.Label(
            self._header_frame,
            text="✕",
            font=("Segoe UI", 9, "bold"),
            fg=palette["MUTED_COLOR"],
            bg=palette["BG_COLOR"],
            cursor="hand2",
            padx=4,
        )
        self._close_btn.pack(side=tk.RIGHT)
        self._close_btn.bind("<Button-1>", lambda _e: self.close())
        self._close_btn.bind("<Enter>", lambda _e: self._close_btn.config(fg="#EF4444"))
        self._close_btn.bind("<Leave>", lambda _e: self._close_btn.config(fg=self._get_palette()["MUTED_COLOR"]))

        # Content area with scrollbar if needed
        self._content_frame = tk.Frame(self._main_frame, bg=palette["PANEL_BG"], padx=6, pady=6)
        self._content_frame.pack(fill=tk.BOTH, expand=True)

        scrollbar = tk.Scrollbar(self._content_frame, width=8)
        self._text_widget = tk.Text(
            self._content_frame,
            wrap=tk.WORD,
            bg=palette["PANEL_BG"],
            fg=palette["TEXT_COLOR"],
            font=("Segoe UI", 10),
            relief=tk.FLAT,
            padx=4,
            pady=4,
            yscrollcommand=scrollbar.set,
            height=5,
            width=36,
        )
        scrollbar.config(command=self._text_widget.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self._text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Footer
        self._footer_frame = tk.Frame(self._main_frame, bg=palette["BG_COLOR"])
        self._footer_frame.pack(fill=tk.X, pady=(8, 0))

        self._copy_btn = tk.Button(
            self._footer_frame,
            text="Sao chép",
            font=("Segoe UI", 9),
            bg=palette["BTN_BG"],
            fg=palette["BTN_TEXT"],
            activebackground=palette["BTN_HOVER"],
            activeforeground="#FFFFFF",
            relief=tk.FLAT,
            padx=8,
            pady=2,
            cursor="hand2",
            command=self._on_copy_clicked,
        )
        self._copy_btn.pack(side=tk.LEFT)

        self._timer_label = tk.Label(
            self._footer_frame,
            text="",
            font=("Segoe UI", 8),
            fg=palette["MUTED_COLOR"],
            bg=palette["BG_COLOR"],
        )
        self._timer_label.pack(side=tk.RIGHT)

        # Hover pause / resume listeners
        for widget in (
            self.window,
            self._outer_frame,
            self._main_frame,
            self._header_frame,
            self._title_label,
            self._content_frame,
            self._text_widget,
            self._footer_frame,
            self._copy_btn,
            self._timer_label,
        ):
            widget.bind("<Enter>", self._on_enter, add="+")
            widget.bind("<Leave>", self._on_leave, add="+")

    def _on_enter(self, _event: Any = None) -> None:
        self._is_paused = True
        self._timer_label.config(text="Tạm dừng")

    def _on_leave(self, _event: Any = None) -> None:
        self._is_paused = False
        self._update_timer_label()

    def _on_copy_clicked(self) -> None:
        if self._current_text:
            clipboard.safe_copy(self._current_text)
            self._copy_btn.config(text="✓ Đã chép", state=tk.DISABLED)
            self.root.after(1200, self.close)

    def _start_countdown(self) -> None:
        self._cancel_timer()

        def tick() -> None:
            if not self.is_visible():
                return
            if not self._is_paused:
                self._seconds_left -= 0.5
                self._update_timer_label()
                if self._seconds_left <= 0:
                    self.close()
                    return
            self._after_id = self.root.after(500, tick)

        self._after_id = self.root.after(500, tick)

    def _update_timer_label(self) -> None:
        if not self._is_paused:
            sec = max(1, math.ceil(self._seconds_left))
            self._timer_label.config(text=f"Đóng sau {sec}s")

    def _cancel_timer(self) -> None:
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def close(self) -> None:
        self._cancel_timer()
        if self.window and self.window.winfo_exists():
            self.window.withdraw()


HUD: FloatingHUD | None = None


def init_hud(root: tk.Tk) -> FloatingHUD:
    global HUD
    HUD = FloatingHUD(root)
    return HUD


def show_hud(
    translated_text: str,
    title: str = "Bản dịch Vitra",
    position: tuple[int, int] | None = None,
) -> None:
    if HUD is not None:
        HUD.show(translated_text, title, position)


def close_hud() -> None:
    if HUD is not None:
        HUD.close()
