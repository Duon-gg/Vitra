"""Lightweight floating translation HUD popover for Windows."""

from __future__ import annotations

import ctypes
import logging
import math
import threading
import tkinter as tk
from collections.abc import Callable
from concurrent.futures import Future
from datetime import UTC, datetime
from functools import partial
from typing import Any

import darkdetect
from PIL import Image, ImageTk

from core import clipboard, cloudflare
from ui import tray
from ui.fluent_icons import glyph
from ui.hud_position import Rect, cursor_region, place_hud, work_area
from ui.typography import BODY, HEADING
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
        "MUTED_COLOR": "#526178",
        "ACCENT_COLOR": "#005BD3",
        "DANGER_COLOR": "#B91C1C",
        "BTN_BG": "#005BD3",
        "BTN_HOVER": "#004EB8",
        "BTN_TEXT": "#FFFFFF",
    }
    DARK_PALETTE: dict[str, str] = {
        "BG_COLOR": "#0F172A",
        "PANEL_BG": "#1E293B",
        "BORDER_COLOR": "#334155",
        "TEXT_COLOR": "#F8FAFC",
        "MUTED_COLOR": "#94A3B8",
        "ACCENT_COLOR": "#38BDF8",
        "DANGER_COLOR": "#FCA5A5",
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
        self._region: Rect | None = None
        self._after_id: str | None = None
        self._seconds_left: float = 0.0
        self._is_paused = False
        self._current_text = ""
        self._retry: Callable[[], str] | None = None
        self._style_retry: Callable[[str], str] | None = None
        self._shown_style: str | None = None

    def _get_palette(self) -> dict[str, str]:
        theme = str(config.config.get("theme", "light")).lower()
        if theme == "system":
            theme = (darkdetect.theme() or "light").lower()
        return self.DARK_PALETTE if theme == "dark" else self.LIGHT_PALETTE

    def is_visible(self) -> bool:
        return bool(self.window and self.window.winfo_exists() and self.window.winfo_viewable())

    def show(
        self,
        translated_text: str,
        title: str = "Bản dịch Vitra",
        position: tuple[int, int] | None = None,
        retry: Callable[[], str] | None = None,
        ai_result: bool = False,
        bounds: Rect | None = None,
        style_retry: Callable[[str], str] | None = None,
        style: str | None = None,
    ) -> None:
        """Show or update the floating HUD with the given translated text."""
        if not translated_text.strip():
            return
        if not config.config.get("floating_hud_enabled", True):
            if ai_result:
                self._load_quota()
            return

        def _render() -> None:
            if not config.config.get("floating_hud_enabled", True):
                return
            self._retry = retry
            self._style_retry = style_retry
            self._shown_style = style
            self._region = bounds
            self._render_window(translated_text.strip(), title, position, quota=self._load_quota() if ai_result else None)

        self.root.after(0, _render)

    def _render_window(
        self,
        translated_text: str,
        title: str,
        position: tuple[int, int] | None,
        *,
        quota: Future[str] | None = None,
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
        display_title = title
        self._title_label.config(text=display_title, wraplength=0)
        self._text_widget.config(state=tk.NORMAL)
        self._text_widget.delete("1.0", tk.END)
        self._text_widget.insert("1.0", translated_text)
        self._text_widget.config(state=tk.DISABLED)

        if self._style_retry:
            self._style_bar.pack(fill=tk.X, before=self._footer_frame, pady=(6, 0))
            self._style_bar.configure(bg=self._get_palette()["BG_COLOR"])
            self._style_buttons_state()
        else:
            self._style_bar.pack_forget()

        if self._retry:
            self._ai_btn.config(state=tk.NORMAL, text="Dịch lại bằng AI")
            self._ai_btn.pack(side=tk.LEFT, padx=(6, 0))
        else:
            self._ai_btn.pack_forget()
        if quota is None:
            self._quota_label.pack_forget()
        else:
            self._quota_label.config(text="Đang đọc hạn mức…")
            self._quota_label.pack(side=tk.RIGHT, padx=6)
        self._copy_btn.config(text="Sao chép", state=tk.NORMAL)
        self._update_timer_label()

        self.window.update_idletasks()
        point = position or (self.root.winfo_pointerx(), self.root.winfo_pointery())
        self._work, self._scale = work_area(self._region or (*point, point[0]+1, point[1]+1))
        if self._region is None:
            self._region = cursor_region(point, self._scale)
        self._size_and_place()
        self.window.deiconify()
        self.window.lift()

        self._start_countdown(quota)

    def _size_and_place(self) -> None:
        assert self.window is not None and self._region is not None
        self.window.update_idletasks()
        left, top, right, bottom = self._work
        reserved_w = min(round(520 * self._scale), right-left)
        reserved_h = min(round(360 * self._scale), bottom-top)
        width = min(reserved_w, max(round(410*self._scale), self.window.winfo_reqwidth()))
        height = min(reserved_h, max(round(120*self._scale), self.window.winfo_reqheight()))
        x, y = place_hud(self._region, self._work, reserved_w, reserved_h, self._scale)
        self.window.geometry(f"{width}x{height}+{x}+{y}")

    def _apply_palette(self) -> None:
        palette = self._get_palette()
        if self.window and self.window.winfo_exists():
            self.window.config(bg=palette["BORDER_COLOR"])
            self._outer_frame.config(bg=palette["BORDER_COLOR"])
            self._main_frame.config(bg=palette["BG_COLOR"])
            self._header_frame.config(bg=palette["BG_COLOR"])
            self._brand_mark.config(bg=palette["BG_COLOR"])
            self._title_label.config(fg=palette["TEXT_COLOR"], bg=palette["BG_COLOR"])
            self._copy_image = ImageTk.PhotoImage(glyph("copy", "#FFFFFF", 16))
            self._hide_image = ImageTk.PhotoImage(glyph("eye-off", palette["TEXT_COLOR"], 16))
            self._copy_btn.config(image=self._copy_image, compound=tk.LEFT)
            self._hide_btn.config(image=self._hide_image, compound=tk.LEFT,
                                  fg=palette["TEXT_COLOR"], bg=palette["PANEL_BG"],
                                  activeforeground=palette["ACCENT_COLOR"], activebackground=palette["BG_COLOR"])
            self._close_image = ImageTk.PhotoImage(glyph("x", palette["MUTED_COLOR"], 15))
            self._close_btn.config(image=self._close_image, highlightbackground=palette["BG_COLOR"],
                                   highlightcolor=palette["ACCENT_COLOR"], fg=palette["MUTED_COLOR"], bg=palette["BG_COLOR"])
            self._content_frame.config(bg=palette["PANEL_BG"])
            self._text_widget.config(
                bg=palette["PANEL_BG"],
                fg=palette["TEXT_COLOR"],
                insertbackground=palette["ACCENT_COLOR"],
            )
            self._footer_frame.config(bg=palette["BG_COLOR"])
            self._ai_btn.config(fg=palette["ACCENT_COLOR"], bg=palette["PANEL_BG"],
                                activeforeground=palette["TEXT_COLOR"], activebackground=palette["PANEL_BG"],
                                disabledforeground=palette["MUTED_COLOR"])
            self._copy_btn.config(
                disabledforeground=palette["BTN_TEXT"],
                bg=palette["BTN_BG"],
                fg=palette["BTN_TEXT"],
                activebackground=palette["BTN_HOVER"],
                activeforeground="#FFFFFF",
            )
            self._quota_label.config(fg=palette["MUTED_COLOR"], bg=palette["BG_COLOR"])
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

        self._main_frame = tk.Frame(self._outer_frame, bg=palette["BG_COLOR"], padx=14, pady=12)
        self._main_frame.pack(fill=tk.BOTH, expand=True)

        # Header
        self._header_frame = tk.Frame(self._main_frame, bg=palette["BG_COLOR"])
        self._header_frame.pack(fill=tk.X, pady=(0, 6))

        self._title_label = tk.Label(
            self._header_frame,
            text="Vitra",
            font=(HEADING, 12),
            fg=palette["ACCENT_COLOR"],
            bg=palette["BG_COLOR"],
        )
        self._title_label.pack(side=tk.LEFT)

        with Image.open(tray.ICON_PATH) as book:
            self._brand_image = ImageTk.PhotoImage(book.resize((26, 26), Image.Resampling.LANCZOS))
        self._brand_mark = tk.Label(self._header_frame, image=self._brand_image, bg=palette["BG_COLOR"])
        self._brand_mark.pack(side=tk.LEFT, before=self._title_label, padx=(0, 8))
        self._close_btn = tk.Button(
            self._header_frame,
            text="Đóng", command=self.close, takefocus=True, relief=tk.FLAT,
            borderwidth=0, highlightthickness=1, highlightcolor=palette["ACCENT_COLOR"],
            font=(BODY, 9, "bold"),
            fg=palette["MUTED_COLOR"],
            bg=palette["BG_COLOR"],
            cursor="hand2",
            padx=4,
        )
        self._close_btn.pack(side=tk.RIGHT)
        def dismiss(_event: tk.Event) -> str:
            self.close()
            return "break"

        self._close_btn.bind("<Return>", dismiss)
        self._close_btn.bind("<space>", dismiss)
        self.window.bind("<Escape>", dismiss)
        self._close_btn.bind("<Enter>", lambda _e: self._close_btn.config(fg=self._get_palette()["DANGER_COLOR"]))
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
            font=(BODY, 15),
            relief=tk.FLAT,
            padx=4,
            pady=4,
            yscrollcommand=scrollbar.set,
            height=3,
            width=36,
        )
        scrollbar.config(command=self._text_widget.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self._text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._style_bar = tk.Frame(self._main_frame)
        self._style_buttons = {}
        for style in config.TRANSLATION_STYLES:
            button = tk.Button(self._style_bar, text=style, font=(BODY, 9), relief=tk.FLAT,
                               cursor="hand2", takefocus=True, padx=5, pady=2,
                               command=partial(self._on_ai_clicked, style))
            button.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
            self._style_buttons[style] = button

        # Footer
        self._footer_frame = tk.Frame(self._main_frame, bg=palette["BG_COLOR"])
        self._footer_frame.pack(fill=tk.X, pady=(8, 0))

        self._copy_btn = tk.Button(
            self._footer_frame,
            text="Sao chép",
            font=(HEADING, 10),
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
        self._copy_btn.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self._hide_btn = tk.Button(
            self._footer_frame, text="Ẩn từ nay", command=self._hide_future_results,
            font=(BODY, 10), relief=tk.FLAT, cursor="hand2", padx=6, pady=4,
        )
        self._hide_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0))

        self._ai_btn = tk.Button(
            self._footer_frame, text="Dịch lại bằng AI", command=self._on_ai_clicked,
            font=(BODY, 9), relief=tk.FLAT, cursor="hand2", padx=8, pady=2,
        )

        self._quota_label = tk.Label(self._header_frame, font=(HEADING, 10))
        self._timer_label = tk.Label(
            self._footer_frame,
            text="",
            font=(BODY, 8),
            fg=palette["MUTED_COLOR"],
            bg=palette["BG_COLOR"],
        )
        self._timer_label.pack(side=tk.RIGHT, padx=(6, 0))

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
            self._hide_btn,
            self._ai_btn,
            self._style_bar,
            *self._style_buttons.values(),
            self._quota_label,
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

    @staticmethod
    def _load_quota() -> Future[str]:
        quota: Future[str] = Future()

        def fetch() -> None:
            try:
                used = tray.read_daily_usage(datetime.now(UTC).date())
                remaining = max(0.0, 1 - used / cloudflare.DAILY_FREE_NEURONS)
                quota.set_result(f"Hạn mức còn {remaining:.2%}".replace(".", ","))
            except Exception:
                quota.set_result("Chưa đọc được hạn mức")

        threading.Thread(target=fetch, name="vitra-hud-quota", daemon=True).start()
        return quota

    def _style_buttons_state(self, busy: bool = False) -> None:
        palette = self._get_palette()
        for name, button in self._style_buttons.items():
            selected = name == self._shown_style
            fg = palette["BTN_TEXT" if selected else "TEXT_COLOR"]
            bg = palette["BTN_BG" if selected else "PANEL_BG"]
            button.configure(fg=fg, bg=bg, activeforeground=fg, activebackground=bg,
                             disabledforeground=fg, state=tk.DISABLED if busy or selected else tk.NORMAL)

    def _on_ai_clicked(self, style: str | None = None) -> None:
        style_retry = self._style_retry
        if style_retry is not None:
            choice = style or config.config.get("vi_en_style", config.TRANSLATION_STYLES[0])
            if choice == self._shown_style:
                return
            def retry() -> str:
                return style_retry(choice)
            self._style_buttons_state(busy=True)
        elif self._retry is not None:
            retry = self._retry
            choice = None
        else:
            return
        self._cancel_timer()
        self._copy_btn.config(state=tk.DISABLED)
        self._title_label.config(text=f"Đang dịch · {choice}" if choice else "Đang dịch bằng AI…")
        self._ai_btn.config(state=tk.DISABLED, text="Đang dịch…")
        self._timer_label.config(text="")
        result: Future[str] = Future()

        def worker() -> None:
            try:
                result.set_result(retry())
            except Exception as exc:
                result.set_exception(exc)
                return


        def poll() -> None:
            self._after_id = None
            if not result.done():
                self._after_id = self.root.after(100, poll)
                return
            try:
                answer = result.result()
            except Exception as exc:
                message = str(exc) if isinstance(exc, RuntimeError) else "Không thể dịch bằng AI."
                self._title_label.config(text=message, wraplength=270)
                self._copy_btn.config(state=tk.NORMAL)
                self._style_buttons_state()
                self._ai_btn.config(state=tk.NORMAL, text="Dịch lại bằng AI")
                if self.window:
                    self.window.update_idletasks()
                    self._size_and_place()
                return
            self._retry = None
            self._shown_style = choice
            self._render_window(answer, "Bản dịch AI · SEA-LION", None, quota=self._load_quota())

        threading.Thread(target=worker, name="vitra-cloudflare", daemon=True).start()
        self._after_id = self.root.after(100, poll)

    def _on_copy_clicked(self) -> None:
        if self._current_text:
            if not clipboard.safe_copy(self._current_text):
                return
            self._copy_btn.config(text="Đã chép", state=tk.DISABLED)
            self._cancel_timer()
            enabled = ctypes.c_int()
            animate = ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
            self._show_copy_frame(1 if animate and enabled.value else 8)

    def _show_copy_frame(self, frame: int) -> None:
        name = "check" if frame == 8 else f"copy-{frame}"
        self._copy_image = ImageTk.PhotoImage(glyph(name, "#FFFFFF", 16))
        self._copy_btn.config(image=self._copy_image)
        if frame < 8:
            self._after_id = self.root.after(20, self._show_copy_frame, frame + 1)
        else:
            self._after_id = self.root.after(1060, self.close)

    def _start_countdown(self, quota: Future[str] | None = None) -> None:
        self._cancel_timer()

        def tick() -> None:
            nonlocal quota
            if not self.is_visible():
                return
            if quota is not None and quota.done():
                self._quota_label.config(text=quota.result())
                quota = None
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

    def _hide_future_results(self) -> None:
        config.config["floating_hud_enabled"] = False
        try:
            config.save_config()
        except OSError:
            config.config["floating_hud_enabled"] = True
            LOGGER.exception("Unable to save HUD preference")
            self._title_label.config(text="Không lưu được tùy chọn ẩn cửa sổ.")
            return
        self.close()
        self.root.event_generate("<<VitraHUDHidden>>", when="tail")

    def close(self) -> None:
        self._cancel_timer()
        self._retry = None
        self._style_retry = None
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
    retry: Callable[[], str] | None = None,
    ai_result: bool = False,
    bounds: Rect | None = None,
    style_retry: Callable[[str], str] | None = None,
    style: str | None = None,
) -> None:
    if HUD is not None:
        HUD.show(translated_text, title, position, retry, ai_result, bounds, style_retry, style)


def close_hud() -> None:
    if HUD is not None:
        HUD.close()
