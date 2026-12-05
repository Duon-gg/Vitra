"""Vitra settings with lazy pages and one shared scrolling content area."""

from __future__ import annotations

import ctypes
import os
import threading
import tkinter as tk
from collections.abc import Callable
from concurrent.futures import Future
from datetime import UTC, datetime, time, timedelta
from functools import partial
from importlib.util import find_spec
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from core import clipboard, cloudflare, engine
from ui import tray
from ui.fluent_icons import icon as fluent_icon
from ui.motion_frames import FRAME_MS, QUOTA_EASE
from ui.typography import BODY, HEADING
from utils import config

APP_VERSION = "3.0.0"

GENERAL_PAGE = ("#F5F7FA", "#171C24")
GENERAL_CARD = ("#FCFDFE", "#23282F")
GENERAL_HOVER = ("#F0F4FA", "#2B323C")
GENERAL_LINE = ("#D7DEE7", "#39424E")
GENERAL_DESCRIPTION = ("#475569", "#BEC8D5")

settings_window: ctk.CTkToplevel | None = None


def _format_neurons(value: float) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".").translate(str.maketrans(",.", ".,"))


def _wrap_label(label: ctk.CTkLabel) -> ctk.CTkLabel:
    """Wrap to the allocated pixel width, converted to CTk logical units."""
    label.configure(justify="left")
    def resize(event: tk.Event) -> None:
        width = max(1, int(event.width / label._get_widget_scaling()) - 4)
        if label.cget("wraplength") != width:
            label.configure(wraplength=width)
    tk.Misc.bind(label, "<Configure>", resize, add="+")
    return label


def _flow_controls(box: tk.Misc, controls: list) -> None:
    """Keep a compact row when possible, otherwise stack inside the same column."""
    previous = False

    def arrange(event: tk.Event) -> None:
        nonlocal previous
        gap = round(6 * controls[0]._get_widget_scaling())
        stacked = sum(item.winfo_reqwidth() for item in controls) + gap * len(controls) > event.width
        if previous == stacked:
            return
        previous = stacked
        for index, item in enumerate(controls):
            item.grid(row=index if stacked else 0, column=0 if stacked else index,
                      sticky="w", padx=(0, 6), pady=(0, 4))
    tk.Misc.bind(box, "<Configure>", arrange, add="+")
    for index, item in enumerate(controls):
        item.grid(row=0, column=index, sticky="w", padx=(0, 6), pady=(0, 4))


class _FlatFrame(ctk.CTkBaseClass):
    """A theme-aware layout frame that needs no additional drawing canvas."""
    def __init__(self, parent, color, **kwargs):
        super().__init__(parent, bg_color=color, **kwargs)

    def cget(self, attribute_name):
        return super().cget("bg_color" if attribute_name == "fg_color" else attribute_name)

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        if not no_color_updates:
            tk.Frame.configure(self, bg=self._apply_appearance_mode(self._bg_color))


class _ActionCard(tk.Frame):
    """Native container for the labels and controls of one settings row."""
    style_copy: Callable[[], None] | None = None

    def __init__(self, parent, fg_color):
        super().__init__(parent, width=1, height=1, highlightthickness=0, bd=0)
        self.colors = fg_color
        ctk.AppearanceModeTracker.add(self._update_style, self)
        ctk.ScalingTracker.add_widget(self._update_style, self)
        self._update_style()

    def destroy(self):
        ctk.AppearanceModeTracker.remove(self._update_style)
        ctk.ScalingTracker.remove_widget(self._update_style, self)
        super().destroy()

    def _get_widget_scaling(self):
        return ctk.ScalingTracker.get_widget_scaling(self)

    def _get_appearance_mode(self):
        return ctk.get_appearance_mode().lower()

    def _apply_appearance_mode(self, colors):
        return colors[int(self._get_appearance_mode() == "dark")]

    def _update_style(self, *_):
        self.configure(bg=self._apply_appearance_mode(GENERAL_CARD))
        if self.style_copy:
            self.style_copy()



class _NavigationButton(ctk.CTkButton):
    def _on_release(self, event=None):
        # The selected tab provides persistent feedback. A delayed button flash
        # would repaint it a second time after the destination has appeared.
        if self._mouse_inside:
            self.invoke()


class _SettingsSwitch(ctk.CTkSwitch):
    """A labelled switch using the same state and input bindings as CTkSwitch."""

    def __init__(self, parent, variable):
        super().__init__(parent, variable=variable, text="", font=(BODY, 12),
                         width=80, height=28, switch_width=40, switch_height=20,
                         fg_color=("#64748B", "#A9A9A9"), progress_color=("#005BD3", "#4CC2FF"))
        self._text_label.grid_configure(column=0, sticky="e")
        self._canvas.grid_configure(column=2, sticky="e")
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(2, weight=0)
        self._canvas.configure(takefocus=True)
        self._canvas.bind("<space>", self.toggle)
        self._canvas.bind("<Return>", self.toggle)
        self._canvas.bind("<FocusIn>", lambda _: self._draw())
        self._canvas.bind("<FocusOut>", lambda _: self._draw())

    def _on_enter(self, event=None):
        self._hover_state = True
        self._draw()

    def _on_leave(self, event=None):
        self._hover_state = False
        self._draw()

    def _draw(self, no_color_updates=False):
        on = self._check_state
        colors = self.master.colors if isinstance(self.master, _ActionCard) else self._bg_color
        bg = self._apply_appearance_mode(colors)
        accent = self._apply_appearance_mode(self._progress_color)
        outline = self._apply_appearance_mode(self._fg_color)
        self._button_color = ("#FFFFFF", "#14232B") if on else ("#64748B", "#CCCCCC")
        thumb = self._apply_appearance_mode(self._button_color)
        width = max(1, round(self._apply_widget_scaling(self._switch_width)))
        height = max(1, round(self._apply_widget_scaling(self._switch_height)))
        self._bg_canvas.configure(bg=bg)
        self._canvas.configure(bg=bg)
        self._text_label.configure(text="Bật" if on else "Tắt", bg=bg,
                                   fg=self._apply_appearance_mode(self._text_color))
        key = (width, height, on, bg, accent, outline, thumb, self._hover_state, self._canvas.focus_get() is self._canvas)
        if key == getattr(self, "_paint_key", None):
            return
        self._paint_key = key
        factor = 4
        w, h = width * factor, height * factor
        image = Image.new("RGBA", (w, h))
        draw = ImageDraw.Draw(image)
        stroke = max(1, round(h / 20))
        draw.rounded_rectangle((0, 0, w-1, h-1), radius=h//2, fill=accent if on else None,
                               outline=accent if on else outline, width=stroke)
        radius = h * (.34 if self._hover_state else .30)
        cx, cy = (w - h/2 if on else h/2), h/2
        draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), fill=thumb)
        if key[-1]:
            draw.rounded_rectangle((stroke, stroke, w-1-stroke, h-1-stroke),
                                   radius=h//2-stroke, outline=thumb, width=stroke)
        self._track_photo = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS),
                                               master=self._canvas)
        self._canvas.delete("track")
        self._canvas.create_image(0, 0, anchor="nw", image=self._track_photo, tags="track")


def _scrollbar_style(parent):
    style = ttk.Style(parent)
    name = "Vitra.Vertical.TScrollbar"
    prefix = "Vitra.Vertical.Scrollbar."
    if prefix + "thumb" not in style.element_names():
        for part in ("trough", "thumb"):
            style.element_create(prefix + part, "from", "clam", "Vertical.Scrollbar." + part)
        style.layout(name, [(prefix + "trough",  # type: ignore[list-item]
            {"sticky": "nswe", "children": [
            (prefix + "thumb", {"expand": True, "sticky": "nswe"})]})])
    dark = ctk.get_appearance_mode() == "Dark"
    track = GENERAL_PAGE[int(dark)]
    thumb = ("#8795A6", "#738297")[int(dark)]
    style.configure(name, troughcolor=track, background=thumb, bordercolor=track,
                    lightcolor=thumb, darkcolor=thumb, arrowsize=8, width=8, gripcount=0)
    style.map(name, background=[("disabled", track), ("active", ("#66768B", "#94A5B9")[int(dark)])],
              lightcolor=[("disabled", track)], darkcolor=[("disabled", track)])
    return name


class _Scrollbar(ttk.Scrollbar):
    def set(self, first, last):
        self.state(["disabled"] if float(last) - float(first) >= .999 else ["!disabled"])
        super().set(first, last)


class _ScrollPane(_FlatFrame):
    """One canvas window for the active page. Native scrollbars let Tk batch paints."""
    def __init__(self, parent, colors, autohide=False):
        super().__init__(parent, colors)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, width=1, height=1,
                                yscrollincrement=16, bg=self._apply_appearance_mode(colors))
        self.bar = _Scrollbar(self, style=_scrollbar_style(self), orient="vertical", command=self.canvas.yview)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.bar.grid(row=0, column=1, sticky="ns")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.autohide = autohide
        self.canvas.configure(yscrollcommand=self._scroll)
        self.items = {}
        self.canvas.bind("<Configure>", self._resize)
        self.active = None

    def _scroll(self, first, last):
        self.bar.set(first, last)
        if self.autohide:
            if float(last) - float(first) >= .999:
                self.bar.grid_remove()
            else:
                self.bar.grid()

    def _set_appearance_mode(self, mode_string):
        super()._set_appearance_mode(mode_string)
        _scrollbar_style(self)
        self.canvas.configure(bg=self._apply_appearance_mode(self.cget("fg_color")))

    def _resize(self, event):
        if self.active is not None:
            self.canvas.itemconfigure(self.items[self.active], width=event.width)

    def _region(self, event):
        if event.widget is self.active:
            self.canvas.configure(scrollregion=self.canvas.bbox(self.items[self.active]))

    def show(self, page, position=0.0):
        previous = self.active
        self.active = page
        width = max(1, self.canvas.winfo_width())
        if page not in self.items:
            self.items[page] = self.canvas.create_window(0, 0, window=page, width=width, anchor="nw")
            tk.Misc.bind(page, "<Configure>", self._region, add="+")
        else:
            self.canvas.itemconfigure(self.items[page], state="normal", width=width)
        if previous is not None and previous is not page:
            self.canvas.itemconfigure(self.items[previous], state="hidden")
        self.canvas.configure(scrollregion=self.canvas.bbox(self.items[page]))
        self.canvas.yview_moveto(position)


def open_settings_window(root: tk.Misc, on_save_callback: Callable[[], None]) -> None:
    global settings_window
    if settings_window and settings_window.winfo_exists():
        settings_window.deiconify()
        settings_window.lift()
        settings_window.focus_force()
        return

    # Sync appearance mode with configuration
    current_theme = str(config.config.get("theme", "light")).lower()
    ctk.set_appearance_mode(current_theme)
    ctk.set_default_color_theme("blue")
    ctk.ThemeManager.theme["CTkFont"]["family"] = BODY
    theme = ctk.ThemeManager.theme
    theme["CTkButton"].update(fg_color="#005BD3", hover_color="#004EB8",
                              text_color="#FFFFFF", text_color_disabled="#E2E8F0")
    theme["CTkEntry"].update(border_color=("#718096", "#8393A8"),
                             placeholder_text_color=("#475569", "#CBD5E1"))
    theme["CTkProgressBar"]["fg_color"] = ("#DCE4ED", "#334155")
    theme["CTkSegmentedButton"].update(selected_color="#005BD3", selected_hover_color="#004EB8",
                                       unselected_color="#475569", unselected_hover_color="#334155",
                                       text_color="#FFFFFF")


    window = settings_window = ctk.CTkToplevel(root)
    settings_window.title("Cài đặt Vitra")
    settings_window.geometry("1020x760")
    settings_window.minsize(820, 640)
    settings_window.attributes("-topmost", True)

    # Set window icon safely after window handle initialization
    try:
        icon_path = Path(config.APP_DIR) / "assets" / "icon-v3.ico"
        if not icon_path.exists():
            icon_path = Path(config.APP_DIR) / "assets" / "icon-v2.ico"
        if icon_path.exists():
            settings_window.after(200, lambda: window.iconbitmap(str(icon_path)))
    except Exception:
        pass

    # ==================== STATE VARIABLES ====================
    hotkey_var = tk.StringVar(value=str(config.config.get("hotkey", "f2")).upper())
    direction_labels = {
        "Tự nhận diện": "auto",
        "Việt → Anh": "vi_en",
        "Anh → Việt": "en_vi",
    }
    style_var = tk.StringVar(value=config.config.get("vi_en_style", config.TRANSLATION_STYLES[0]))
    current_direction = str(config.config.get("direction", "auto"))
    direction_var = tk.StringVar(
        value=next(
            (label for label, value in direction_labels.items() if value == current_direction), "Tự nhận diện"
        )
    )
    performance_labels = {
        "Cân bằng (Khuyên dùng)": "balanced",
        "Hiệu năng cao": "performance",
        "Tiết kiệm RAM": "low_memory",
    }
    current_mode = str(config.config.get("performance_mode", "balanced"))
    performance_var = tk.StringVar(
        value=next(
            (label for label, value in performance_labels.items() if value == current_mode),
            list(performance_labels)[0],
        )
    )
    startup_var = tk.BooleanVar(value=bool(config.config.get("startup", False)))
    unload_var = tk.StringVar(value=str(config.config.get("auto_unload_minutes", 30)))
    restore_var = tk.StringVar(value=str(config.config.get("restore_delay_seconds", 0.35)))
    compute_var = tk.StringVar(value=str(config.config.get("compute_type", "auto")))
    device_var = tk.StringVar(value=str(config.config.get("device", "cpu")))
    normalize_accentless_var = tk.BooleanVar(
        value=bool(config.config.get("normalize_accentless_vietnamese", True))
    )
    sound_var = tk.BooleanVar(value=bool(config.config.get("sound_enabled", True)))
    hud_var = tk.BooleanVar(value=bool(config.config.get("floating_hud_enabled", True)))
    hud_binding = root.bind("<<VitraHUDHidden>>", lambda _: hud_var.set(False), add="+")

    def remove_hud_binding(event: tk.Event) -> None:
        global settings_window
        if event.widget is window:
            if render_task is not None:
                window.after_cancel(render_task)
            settings_window = None
            root.unbind("<<VitraHUDHidden>>", hud_binding)

    window.bind("<Destroy>", remove_hud_binding, add="+")
    hud_timeout_var = tk.DoubleVar(value=float(config.config.get("floating_hud_timeout_seconds", 6.0)))

    bridge_enabled_var = tk.BooleanVar(value=bool(config.config.get("browser_bridge_enabled", True)))
    bridge_port_var = tk.StringVar(value=str(config.config.get("browser_bridge_port", 8765)))
    token_var = tk.StringVar(value=str(config.config.get("browser_bridge_token", "")))
    uia_var = tk.BooleanVar(value=bool(config.config.get("uiautomation_enabled", True)))
    ocr_var = tk.BooleanVar(value=bool(config.config.get("ocr_enabled", True)))
    ocr_hotkey_var = tk.StringVar(value=str(config.config.get("ocr_hotkey", "alt+f2")).upper())
    ocr_confidence_var = tk.StringVar(value=str(config.config.get("ocr_min_confidence", 0.45)))

    # ==================== MAIN 2-PANE ARCHITECTURE ====================
    footer = _FlatFrame(window, GENERAL_PAGE)
    footer.pack(side="bottom", fill="x")
    _FlatFrame(window, GENERAL_LINE, height=1).pack(side="bottom", fill="x")

    # Left Navigation Sidebar
    sidebar = ctk.CTkFrame(
        settings_window,
        width=196,
        corner_radius=0,
        fg_color=("#F8FAFC", "#0B1120"),
        border_width=1,
        border_color=("#E2E8F0", "#1E293B"),
    )
    sidebar.pack(side="left", fill="y")
    sidebar.pack_propagate(False)

    # Right Content Viewport


    assets = tray.ICON_PATH.parent
    with Image.open(assets / "vitra-logo.png") as day, Image.open(assets / "vitra-logo-dark.png") as night:
        logo = ctk.CTkImage(light_image=day.copy(), dark_image=night.copy(), size=(116, 34))
    ctk.CTkLabel(sidebar, text="", image=logo).pack(anchor="w", padx=16, pady=(18, 16))

    def resize_sidebar(event: tk.Event) -> None:
        if event.widget is window:
            width = 240 if event.width >= 1280 * sidebar._get_widget_scaling() else 196
            if sidebar.cget("width") != width:
                sidebar.configure(width=width)

    window.bind("<Configure>", resize_sidebar, add="+")
    # --- Sidebar Header ---
    brand_header = _FlatFrame(sidebar, "transparent")
    brand_header.pack(side="bottom", fill="x", padx=18, pady=(0, 12))

    quota_summary = ctk.CTkLabel(
        brand_header, text="Đang đọc hạn mức AI…", font=(BODY, 12), anchor="w",
    )
    quota_summary.pack(fill="x", pady=(3, 0))

    # --- Navigation Items Definition ---
    nav_buttons: dict[str, ctk.CTkButton] = {}
    pages: dict[str, _FlatFrame] = {}
    current_page_name: str | None = None
    indicators: dict[str, ctk.CTkFrame] = {}
    scroll_positions: dict[str, float] = {}
    viewport = _ScrollPane(window, GENERAL_PAGE)
    viewport.pack(fill="both", expand=True)

    selected_page: str | None = None
    render_task: str | None = None

    def render_selected_page() -> None:
        nonlocal current_page_name, render_task
        render_task = None
        name = selected_page
        if name is None or name == current_page_name:
            return
        if current_page_name is not None:
            scroll_positions[current_page_name] = viewport.canvas.yview()[0]
        if name not in pages:
            builders[name]()
        viewport.show(pages[name], scroll_positions.get(name, 0.0))
        current_page_name = name

    def request_page(name: str) -> None:
        nonlocal selected_page, render_task
        if name == selected_page:
            return
        if selected_page is not None:
            indicators[selected_page].place_forget()
            nav_buttons[selected_page].configure(
                fg_color="transparent", hover_color=("#E2E8F0", "#1E293B"), text_color=("gray25", "gray85"))
        selected_page = name
        selected_fill = ("#E3EDFE", "#23344A")
        indicators[name].place(x=4, rely=.5, anchor="w")
        nav_buttons[name].configure(fg_color=selected_fill, hover_color=selected_fill,
                                    text_color=("#005BD3", "#38BDF8"))
        if current_page_name is None:
            render_selected_page()
        elif render_task is None:
            render_task = window.after_idle(render_selected_page)

    categories = [
        ("general", "Cài đặt chung"), ("performance", "Hiệu năng"),
        ("appearance", "Giao diện"), ("models", "Mô hình offline"),
        ("integrations", "Browser & OCR"), ("glossary", "Từ điển"),
    ]

    nav_scroll = _ScrollPane(sidebar, ("#F8FAFC", "#0B1120"), autohide=True)
    nav_scroll.pack(fill="both", expand=True, padx=6, pady=(8, 0))
    nav_menu = _FlatFrame(nav_scroll.canvas, ("#F8FAFC", "#0B1120"))
    nav_scroll.show(nav_menu)

    def wheel(event: tk.Event) -> None:
        if isinstance(event.widget, tk.Text):
            return
        widget: tk.Misc | None = event.widget
        while widget is not None:
            if isinstance(widget, _ScrollPane):
                widget.canvas.yview_scroll(-int(event.delta / 120), "units")
                return
            widget = widget.master
    window.bind("<MouseWheel>", wheel, add="+")

    nav_icons = {"general": "settings", "performance": "gauge", "appearance": "palette",
                 "models": "cpu", "integrations": "globe", "glossary": "book-open"}
    for key, label in categories:
        btn = _NavigationButton(
            nav_menu,
            text_color=("gray25", "gray85"),
            text=label, image=fluent_icon(nav_icons[key], 18), compound="left", border_spacing=10,
            font=(BODY, 14),
            anchor="w",
            height=36,
            corner_radius=8,
            fg_color="transparent",
            hover_color=("#E2E8F0", "#1E293B"),
            command=lambda k=key: request_page(k),
        )
        btn.pack(fill="x", pady=2)
        nav_buttons[key] = btn
        indicators[key] = ctk.CTkFrame(btn, width=3, height=18, corner_radius=1,
                                       bg_color=("#E3EDFE", "#23344A"), fg_color=("#005BD3", "#79B8FF"))

    # --- Sidebar Footer ---

    theme_modes = {"Sáng": "light", "Tối": "dark", "Theo hệ thống": "system"}
    theme_choice = tk.StringVar(value=next(label for label, mode in theme_modes.items() if mode == current_theme))

    saved_account = ""
    cf_account = tk.StringVar()
    cf_token = tk.StringVar()
    original_glossary = dict(config.config.get("glossary", {}))
    glossary_draft: str | None = None

    def save() -> None:
        try:
            glossary_values = original_glossary
            if glossary_draft is not None:
                glossary_values = {}
                for line_number, line in enumerate(glossary_draft.splitlines(), start=1):
                    if not line.strip():
                        continue
                    if "=" not in line:
                        raise ValueError(f"Glossary dòng {line_number} thiếu dấu '='")
                    source, target = (part.strip() for part in line.split("=", 1))
                    if not source or not target:
                        raise ValueError(f"Glossary dòng {line_number} không hợp lệ")
                    glossary_values[source] = target

            values = {
                "hotkey": hotkey_var.get().strip().lower(),
                "ocr_hotkey": ocr_hotkey_var.get().strip().lower(),
                "vi_en_style": style_var.get(),
                "direction": direction_labels[direction_var.get()],
                "startup": startup_var.get(),
                "sound_enabled": sound_var.get(),
                "floating_hud_enabled": hud_var.get(),
                "floating_hud_timeout_seconds": float(hud_timeout_var.get()),
                "theme": theme_modes[theme_choice.get()],
                "performance_mode": performance_labels[performance_var.get()],
                "auto_unload_minutes": int(unload_var.get()),
                "restore_delay_seconds": float(restore_var.get()),
                "compute_type": compute_var.get(),
                "device": device_var.get(),
                "normalize_accentless_vietnamese": normalize_accentless_var.get(),
                "browser_bridge_enabled": bridge_enabled_var.get(),
                "browser_bridge_port": int(bridge_port_var.get()),
                "uiautomation_enabled": uia_var.get(),
                "ocr_enabled": ocr_var.get(),
                "ocr_min_confidence": float(ocr_confidence_var.get()),
                "glossary": glossary_values,
            }
            account, token = cf_account.get().strip(), cf_token.get().strip()
            if token or account != saved_account:
                cloudflare.save_credentials(account, token)
            config.config.update(values)
            config.save_config()
            if not config.set_startup(config.config["startup"]):
                raise RuntimeError("Không thể thay đổi cấu hình khởi động cùng Windows")

            # Visual confirmation feedback
            save_btn.configure(text="Đã lưu cài đặt", image=fluent_icon("check", 16, on_accent=True), fg_color="#166534", hover_color="#14532D")
            on_save_callback()
            window.after(600, window.destroy)
        except (ValueError, RuntimeError, OSError) as exc:
            messagebox.showerror("Cấu hình không hợp lệ", str(exc), parent=settings_window)

    save_btn: ctk.CTkButton = ctk.CTkButton(
        footer,
        text="Lưu cài đặt",
        image=fluent_icon("save", 16, on_accent=True), compound="left",
        font=(BODY, 12, "bold"),
        fg_color="#005BD3",
        hover_color="#004EB8",
        height=36,
        corner_radius=8,
        command=save,
    )
    save_btn.pack(side="right", padx=(6, 16), pady=10)

    close_btn = ctk.CTkButton(
        footer,
        text="Đóng",
        image=fluent_icon("x", 16), compound="left",
        text_color=("#334155", "#E2E8F0"),
        font=(BODY, 12),
        fg_color="transparent",
        hover_color=("#E2E8F0", "#1E293B"),
        border_width=1,
        border_color=("gray75", "gray40"),
        height=32,
        corner_radius=8,
        command=settings_window.destroy,
    )
    close_btn.pack(side="right", pady=10)

    # ==================== PIXEL-PERFECT ACTION CARD BUILDER ====================
    def create_page(key: str, title: str, subtitle: str) -> _FlatFrame:
        page = _FlatFrame(viewport.canvas, GENERAL_PAGE)
        body = _FlatFrame(page, GENERAL_PAGE)
        body.pack(fill="x", padx=16, pady=(14, 8))
        column_padding = 16
        def fit_column(event: tk.Event) -> None:
            nonlocal column_padding
            width = round(event.width / body._get_widget_scaling())
            right = max(16, width - 916)
            if right != column_padding:
                column_padding = right
                body.pack(padx=(16, right))
        tk.Misc.bind(page, "<Configure>", fit_column, add="+")

        header = _FlatFrame(body, GENERAL_PAGE)
        header.pack(fill="x", pady=(0, 16))
        ctk.CTkLabel(
            header,
            text=title,
            font=(HEADING, 24),
            text_color=("#0F172A", "#F8FAFC"),
            anchor="w",
        ).pack(fill="x")
        subtitle_label = ctk.CTkLabel(
            header,
            text=subtitle,
            font=(BODY, 12),
            text_color=("#475569", "#B6C2D2"),
            anchor="w",
        )
        if key != "general":
            subtitle_label.pack(fill="x", pady=(2, 0))

        for child in header.winfo_children():
            if isinstance(child, ctk.CTkLabel):
                _wrap_label(child)
        pages[key] = page
        return body

    def settings_group(parent, title: str) -> _FlatFrame:
        ctk.CTkLabel(parent, text=title, anchor="w", height=22, font=(HEADING, 14)).pack(fill="x", pady=(8, 5))
        shell = ctk.CTkFrame(parent, corner_radius=6, fg_color=GENERAL_CARD,
                            border_width=1, border_color=GENERAL_LINE)
        shell.pack(fill="x")
        group = _FlatFrame(shell, GENERAL_LINE)
        group.pack(fill="x", padx=3, pady=2)
        return group

    def add_action_card(
        parent: _FlatFrame,
        icon: str,
        title: str,
        description: str,
        control_builder: Callable[[tk.Misc], tk.Frame],
    ) -> _ActionCard:
        """Create a setting card with strict 2-column grid alignment."""
        separator = int(bool(parent.pack_slaves()))
        card = _ActionCard(parent, fg_color=GENERAL_CARD)
        card.pack(fill="x", pady=(separator, 0))
        # Keep hover paint in the empty left gutter. Mapping a full-width sibling
        # behind native child windows left stale controls during rapid crossings.
        marker = tk.Frame(card, name="hover_marker", bd=0, highlightthickness=0)
        hovered = False
        for row in (0, 1):
            card.grid_rowconfigure(row, weight=1, minsize=round(27 * card._get_widget_scaling()))
        card.grid_columnconfigure(1, weight=1)
        title_label = tk.Label(card, text=title, anchor="w", justify="left", bd=0, padx=0, pady=0)
        title_label.grid(row=0, column=1, sticky="sew" if description else "ew", rowspan=1 if description else 2)
        desc_label = None
        if description:
            desc_label = tk.Label(card, text=description, anchor="w", justify="left", bd=0, padx=0, pady=0)
            desc_label.grid(row=1, column=1, sticky="new")
        control_container = control_builder(card)

        def paint_hover(inside: bool) -> None:
            nonlocal hovered
            if hovered != inside:
                hovered = inside
                marker.configure(bg=card._apply_appearance_mode(GENERAL_LINE if inside else GENERAL_CARD))

        def paint_control(bg: str) -> None:
            if isinstance(control_container, ctk.CTkBaseClass):
                if control_container.cget("bg_color") != bg:
                    control_container.configure(bg_color=bg)
            elif control_container.cget("bg") != bg:
                control_container.configure(bg=bg)

        # Crossing between a row and one of its children is still inside the row.
        for sequence, inside in (("<Enter>", True), ("<Leave>", False)):
            callback = card.register(partial(paint_hover, inside))
            card.tk.call("bind", str(card), sequence,
                         f'if {{"%d" ne "NotifyInferior"}} {{{callback}}}')

        def style_copy() -> None:
            scale = card._get_widget_scaling()
            bg = card._apply_appearance_mode(card.colors)
            marker.configure(bg=card._apply_appearance_mode(GENERAL_LINE) if hovered else bg)
            marker.place(x=0, rely=0.15, width=max(2, round(3 * scale)), relheight=0.7)
            paint_control(bg)
            pad = (round(12 * scale), round(10 * scale))
            vertical = round(8 * scale)
            title_label.configure(bg=bg, fg=card._apply_appearance_mode(("#0F172A", "#F8FAFC")),
                                  font=(BODY, -round(14 * scale)))
            title_label.grid_configure(padx=pad, pady=(vertical, 0 if description else vertical))
            if desc_label is not None:
                desc_label.configure(bg=bg, fg=card._apply_appearance_mode(GENERAL_DESCRIPTION),
                                     font=(BODY, -round(12 * scale)))
                desc_label.grid_configure(padx=pad, pady=(2, vertical))

        card.style_copy = style_copy
        style_copy()
        def wrap_copy(event: tk.Event) -> None:
            width = max(1, event.width)
            if str(title_label.cget("wraplength")) != str(width):
                title_label.configure(wraplength=width)
                if desc_label is not None:
                    desc_label.configure(wraplength=width)
        title_label.bind("<Configure>", wrap_copy)


        layout: tuple[bool, float] | None = None

        def reflow(width: int) -> None:
            nonlocal layout
            scale = card._get_widget_scaling()
            # Reserve room for the icon, gutters and a readable text column.
            minimum = max(control_container.winfo_reqwidth(), 220 * scale)
            narrow = width < minimum + 245 * scale
            if layout == (narrow, scale):
                return
            layout = (narrow, scale)
            title_label.grid_configure(columnspan=2 if narrow else 1)
            if desc_label is not None:
                desc_label.grid_configure(columnspan=2 if narrow else 1)
            control_container.grid_configure(row=2 if narrow else 0, column=0 if narrow else 2,
                                            rowspan=1 if narrow else 2, columnspan=3 if narrow else 1,
                                            sticky="ew" if narrow and not isinstance(control_container, ctk.CTkBaseClass) else "e",
                                            padx=(round(18 * scale) if narrow else 0, round(18 * scale)),
                                            pady=(0 if narrow else round(12 * scale), round(12 * scale)))
        scale = card._get_widget_scaling()
        reflow(min(viewport.canvas.winfo_width() - round(32 * scale), round(900 * scale)) - round(6 * scale))
        tk.Misc.bind(card, "<Configure>", lambda event: reflow(event.width), add="+")

        return card

    def build_general() -> None:
        p_gen = create_page(
            "general",
            "Cài đặt chung",
            "Dịch văn bản đã chọn giữa tiếng Việt và tiếng Anh.",
        )

        translation = settings_group(p_gen, "Dịch văn bản")
        def build_hotkey_control(box: tk.Misc) -> ctk.CTkBaseClass:
            return ctk.CTkEntry(
                box,
                textvariable=hotkey_var,
                width=166,
                height=32,
                font=(HEADING, 17),
                justify="center",
                corner_radius=6,
                fg_color=("#F8FAFC", "#0F172A"),
                border_width=1,
                border_color=("#718096", "#8393A8"),
            )

        add_action_card(
            translation,
            "keyboard",
            "Phím dịch",
            "",
            build_hotkey_control,
        )

        def build_menu(box: tk.Misc, variable: tk.StringVar, values: list[str]) -> ctk.CTkBaseClass:
            return ctk.CTkOptionMenu(
                box,
                variable=variable,
                values=values,
                width=150,
                height=32,
                corner_radius=6,
                fg_color=("#F6F8FC", "#0F172A"),
                button_color=("#DBEAFE", "#334155"),
                button_hover_color=("#BFDBFE", "#475569"),
                text_color=("gray10", "gray95"),
            )

        add_action_card(
            translation,
            "languages",
            "Chiều dịch mặc định",
            "Nhận diện ngôn ngữ hoặc chọn chiều dịch cố định.",
            partial(build_menu, variable=direction_var, values=list(direction_labels)),
        )

        add_action_card(translation, "languages", "Kiểu dịch Việt → Anh",
                        "Kiểu mặc định khi dịch bằng SEA-LION.",
                        partial(build_menu, variable=style_var, values=list(config.TRANSLATION_STYLES)))

        def build_accent_switch(box: tk.Misc) -> ctk.CTkBaseClass:
            return _SettingsSwitch(box, normalize_accentless_var)

        add_action_card(
            translation,
            "check",
            "Tự chuẩn hóa tiếng Việt không dấu",
            "Ví dụ: “toi dang hoc” → “tôi đang học”.",
            build_accent_switch,
        )

        models_group = settings_group(p_gen, "Mô hình dịch")
        def model_value(value: str, box: tk.Misc) -> ctk.CTkLabel:
            return ctk.CTkLabel(box, text=value, anchor="e", font=(BODY, 14))

        for icon, title, value in (("cloud", "Mô hình", "SEA-LION v4 27B"), ("layers", "Dự phòng", "Argos")):
            add_action_card(models_group, icon, title, "", partial(model_value, value))

        behavior = settings_group(p_gen, "Ứng dụng")
        add_action_card(behavior, "app-window", "Cửa sổ dịch", "",
                        lambda box: _SettingsSwitch(box, hud_var))

        def build_startup_switch(box: tk.Misc) -> ctk.CTkBaseClass:
            return _SettingsSwitch(box, startup_var)

        add_action_card(
            behavior,
            "power",
            "Khởi động cùng Windows",
            "Tự động chạy ngầm Vitra vào khay hệ thống khi bạn đăng nhập máy tính.",
            build_startup_switch,
        )

        quota = ctk.CTkFrame(p_gen, corner_radius=6, fg_color=GENERAL_CARD,
                             border_width=1, border_color=GENERAL_LINE)
        quota.pack(fill="x", pady=(14, 6), after=translation.master)
        ctk.CTkLabel(quota, text="Hạn mức Workers AI còn lại", font=(HEADING, 14)).grid(
            row=0, column=0, sticky="w", padx=14, pady=(8, 0)
        )
        quota.grid_columnconfigure(0, weight=1)
        usage_label = _wrap_label(ctk.CTkLabel(quota, text="", anchor="w", font=(BODY, 12), text_color=GENERAL_DESCRIPTION))
        usage_label.grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 6))
        percent_label = ctk.CTkLabel(quota, text="—", font=(HEADING, 22))
        percent_label.grid(row=1, column=1, sticky="e", padx=14, pady=(2, 6))
        usage_bar = ctk.CTkProgressBar(quota, height=8)
        usage_bar.set(0)
        animation_id: str | None = None

        def animate_bar(target: float) -> None:
            nonlocal animation_id
            if animation_id is not None:
                quota.after_cancel(animation_id)
                animation_id = None
            start = usage_bar.get()
            enabled = ctypes.c_int()
            system = ctypes.windll.user32.SystemParametersInfoW
            if not system(0x1042, 0, ctypes.byref(enabled), 0) or not enabled.value or start == target:
                usage_bar.set(target)
                return

            def frame(index: int) -> None:
                nonlocal animation_id
                usage_bar.set(start + (target - start) * QUOTA_EASE[index])
                animation_id = quota.after(FRAME_MS, frame, index + 1) if index + 1 < len(QUOTA_EASE) else None

            frame(0)
        pending_usage: Future[float] | None = None
        next_refresh: str | None = None

        def refresh_usage() -> None:
            nonlocal pending_usage, next_refresh
            if next_refresh is not None:
                quota.after_cancel(next_refresh)
                next_refresh = None
            if pending_usage is not None:
                return
            day = datetime.now(UTC).date()
            result: Future[float] = Future()
            pending_usage = result
            refresh_button.configure(state="disabled")
            usage_label.configure(text="Đang đọc mức sử dụng của tài khoản…")
            usage_bar.grid_remove()

            def fetch() -> None:
                try:
                    result.set_result(tray.read_daily_usage(day))
                except Exception as exc:
                    result.set_exception(exc)

            def display() -> None:
                nonlocal pending_usage, next_refresh
                if not result.done():
                    quota.after(100, display)
                    return
                pending_usage = None
                refresh_button.configure(state="normal")
                if day != datetime.now(UTC).date():
                    refresh_usage()
                    return
                try:
                    used = result.result()
                except Exception as exc:
                    percent_label.configure(text="—")
                    quota_summary.configure(text="Chưa đọc được hạn mức AI", text_color=("gray35", "gray75"))
                    next_refresh = quota.after(60000, refresh_usage)
                    usage_label.configure(text=str(exc) if isinstance(exc, RuntimeError) else "Không đọc được hạn mức.")
                    return
                limit = cloudflare.DAILY_FREE_NEURONS
                remaining = max(0.0, limit - used)
                fraction = remaining / limit
                low = fraction < tray.LOW_QUOTA_FRACTION
                percent = f"{fraction:.2%}".replace(".", ",")
                quota_summary.configure(
                    text=f"Cảnh báo · AI còn {percent}" if low else f"Hạn mức AI còn {percent}",
                    text_color=("#92400E", "#FBBF24") if low else ("#004EB8", "#38BDF8"),
                )
                usage_bar.configure(progress_color=("#B45309", "#FBBF24") if low else ("#005BD3", "#38BDF8"))
                reset = datetime.combine(day + timedelta(days=1), time(), UTC).astimezone()
                usage_label.configure(text=(
                    f"Đã dùng {_format_neurons(used)} / {_format_neurons(limit)} Neurons"
                    f"\nĐặt lại lúc {reset:%H:%M · %d/%m} (giờ máy)"
                ))
                percent_label.configure(text=percent, text_color=("#92400E", "#FBBF24") if low else ("#075FE4", "#7DB8FF"))
                animate_bar(fraction)
                usage_bar.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 12))
                until_reset = (reset - datetime.now(UTC)).total_seconds()
                next_refresh = quota.after(max(100, min(60000, int(until_reset * 1000))), refresh_usage)

            threading.Thread(target=fetch, daemon=True, name="vitra-usage").start()
            quota.after(100, display)

        refresh_button: ctk.CTkButton = ctk.CTkButton(quota, text="Làm mới", image=fluent_icon("refresh-cw", 15, on_accent=True), compound="left", width=90, command=refresh_usage)
        refresh_button.grid(row=0, column=1, sticky="e", padx=14, pady=(8, 0))

        refresh_usage()

    def build_performance() -> None:
        p_perf = create_page(
            "performance",
            "Hiệu năng & RAM",
            "Cấu hình cách nạp và giải phóng mô hình dịch thuật để tối ưu RAM máy.",
        )

        p_perf = settings_group(p_perf, "Bộ nhớ và tính toán")

        def build_perf_control(box: tk.Misc) -> ctk.CTkFrame:
            choices = ctk.CTkFrame(box, fg_color=("#F1F5F9", "#273449"), corner_radius=8)
            for label in performance_labels:
                choice = ctk.CTkRadioButton(
                    choices, text=label, variable=performance_var, value=label,
                    height=28, font=(BODY, 13), radiobutton_width=16, radiobutton_height=16,
                    border_width_unchecked=1, border_width_checked=5,
                    border_color=("#64748B", "#94A3B8"), fg_color=("#005BD3", "#7DB8FF"),
                    hover_color=("#004EB8", "#AFD4FF"),
                )
                choice.pack(anchor="w", padx=12, pady=2)

            return choices

        add_action_card(
            p_perf,
            "gauge",
            "Chế độ hiệu năng & RAM",
            "Cân bằng tự giải phóng khi rảnh; Hiệu năng giữ model trong RAM để dịch tức thì.",
            build_perf_control,
        )

        def build_unload_box(parent: tk.Misc) -> tk.Frame:
            box = tk.Frame(parent, bd=0, highlightthickness=0, bg=parent.cget("bg"))
            ctk.CTkLabel(box, text="phút", font=(BODY, 12)).pack(side="right", padx=(4, 0))
            ctk.CTkEntry(
                box,
                textvariable=unload_var,
                width=55,
                height=32,
                justify="center",
                corner_radius=6,
            ).pack(side="right")
            return box

        add_action_card(
            p_perf,
            "timer",
            "Thời gian tự giải phóng RAM",
            "Khoảng thời gian không dùng trước khi Vitra tự động giải phóng model khỏi RAM.",
            build_unload_box,
        )

        def build_compute_control(box: tk.Misc) -> ctk.CTkBaseClass:
            return ctk.CTkOptionMenu(
                box,
                variable=compute_var,
                values=["auto", "int8", "int8_float32", "float32", "float16"],
                width=130,
                height=32,
                corner_radius=6,
                fg_color=("#F6F8FC", "#0F172A"),
                button_color=("#DBEAFE", "#334155"),
                button_hover_color=("#BFDBFE", "#475569"),
                text_color=("gray10", "gray95"),
            )

        add_action_card(
            p_perf,
            "cpu",
            "CTranslate2 Compute Type",
            "Định dạng tính toán của engine dịch. Tự động (auto) được tối ưu tốt nhất cho CPU.",
            build_compute_control,
        )

        def build_device_control(box: tk.Misc) -> ctk.CTkBaseClass:
            return ctk.CTkOptionMenu(
                box,
                variable=device_var,
                values=["cpu", "cuda", "auto"],
                width=110,
                height=32,
                corner_radius=6,
                fg_color=("#F6F8FC", "#0F172A"),
                button_color=("#DBEAFE", "#334155"),
                button_hover_color=("#BFDBFE", "#475569"),
                text_color=("gray10", "gray95"),
            )

        add_action_card(
            p_perf,
            "monitor",
            "Thiết bị tính toán (Device)",
            "Sử dụng CPU máy hoặc GPU CUDA nếu máy tính có card đồ họa rời NVIDIA.",
            build_device_control,
        )

    def build_appearance() -> None:
        p_app = create_page(
            "appearance",
            "Giao diện & HUD",
            "Cấu hình bong bóng dịch nổi (Floating HUD) và âm thanh phản hồi.",
        )

        p_app = settings_group(p_app, "Tùy chọn hiển thị")

        def build_theme_control(box: tk.Misc) -> ctk.CTkSegmentedButton:
            return ctk.CTkSegmentedButton(
                box, values=list(theme_modes), variable=theme_choice,
                command=lambda choice: ctk.set_appearance_mode(theme_modes[choice]),
                font=(BODY, 12), height=32,
            )

        add_action_card(p_app, "palette", "Chủ đề", "", build_theme_control)

        def build_hud_switch(box: tk.Misc) -> ctk.CTkBaseClass:
            return _SettingsSwitch(box, hud_var)

        add_action_card(
            p_app,
            "app-window",
            "Cửa sổ dịch nổi (Floating HUD)",
            "Hiện bản dịch và hạn mức còn lại khi dùng SEA-LION.",
            build_hud_switch,
        )

        def build_slider_box(parent: tk.Misc) -> tk.Frame:
            box = tk.Frame(parent, bd=0, highlightthickness=0, bg=parent.cget("bg"))
            sec_lbl = ctk.CTkLabel(
                box,
                text=f"{int(hud_timeout_var.get())}s",
                font=(BODY, 11, "bold"),
                width=28,
            )
            slider = ctk.CTkSlider(
                box,
                from_=2,
                to=30,
                number_of_steps=28,
                width=120,
                progress_color="#005BD3",
                variable=hud_timeout_var,
                command=lambda val: sec_lbl.configure(text=f"{int(val)}s"),
            )
            sec_lbl.pack(side="right", padx=(6, 0))
            slider.pack(side="right")
            return box

        add_action_card(
            p_app,
            "hourglass",
            "Thời gian tự đóng cửa sổ nổi",
            "Số giây cửa sổ HUD tự biến mất (sẽ tạm dừng đếm ngược khi bạn rê chuột vào).",
            build_slider_box,
        )

        def build_sound_switch(box: tk.Misc) -> ctk.CTkBaseClass:
            return _SettingsSwitch(box, sound_var)

        add_action_card(
            p_app,
            "bell",
            "Âm thanh thông báo nhẹ (Ting)",
            "Phát âm thanh nhẹ nhàng sau khi hoàn tất dịch thuật hoặc nhận diện chữ OCR.",
            build_sound_switch,
        )

        def build_restore_box(parent: tk.Misc) -> tk.Frame:
            box = tk.Frame(parent, bd=0, highlightthickness=0, bg=parent.cget("bg"))
            ctk.CTkLabel(box, text="giây", font=(BODY, 12)).pack(side="right", padx=(4, 0))
            ctk.CTkEntry(
                box,
                textvariable=restore_var,
                width=55,
                height=32,
                justify="center",
                corner_radius=6,
            ).pack(side="right")
            return box

        add_action_card(
            p_app,
            "clipboard",
            "Độ trễ khôi phục bộ nhớ tạm",
            "Thời gian chờ trước khi khôi phục nội dung clipboard gốc của bạn sau khi dán.",
            build_restore_box,
        )

    def build_models() -> None:
        p_models = create_page(
            "models",
            "Mô hình dịch AI (Argos)",
            "Quản lý gói mô hình dịch thuật offline được lưu trữ trên ổ đĩa máy tính.",
        )

        model_status_var = tk.StringVar(value="Đang kiểm tra…")
        status_card = settings_group(p_models, "Gói dịch đã cài")
        s_inner = _FlatFrame(status_card, GENERAL_CARD)
        s_inner.pack(fill="x")
        content = _FlatFrame(s_inner, GENERAL_CARD)
        content.pack(fill="x", padx=12, pady=8)
        s_inner = content

        ctk.CTkLabel(
            s_inner,
            text="Trạng thái 2 chiều dịch VI ↔ EN",
            font=(BODY, 13, "bold"),
            text_color=("#0F172A", "#F8FAFC"),
            anchor="w",
        ).pack(fill="x")

        status_lbl = ctk.CTkLabel(
            s_inner,
            textvariable=model_status_var,
            font=(BODY, 12),
            text_color=("#005BD3", "#38BDF8"),
            anchor="w",
        )
        _wrap_label(status_lbl)
        status_lbl.pack(fill="x", pady=(4, 12))

        progress_bar = ctk.CTkProgressBar(s_inner, progress_color="#005BD3", corner_radius=6)
        progress_bar.set(0)
        progress_bar.pack(fill="x", pady=(0, 14))

        btn_row = _FlatFrame(s_inner, "transparent")
        btn_row.pack(fill="x")

        def ui_call(callback: Callable[[], None]) -> None:
            if settings_window and settings_window.winfo_exists():
                root.after(0, callback)

        def refresh_model_status() -> None:
            status = engine.get_status()
            model_status_var.set(
                f"VI→EN: {'Đã cài đặt' if status['vi2en'] else 'Chưa có'}   •   "
                f"EN→VI: {'Đã cài đặt' if status['en2vi'] else 'Chưa có'}   •   "
                f"Engine: {status['state']}"
            )

        def set_model_busy(busy: bool) -> None:
            state = "disabled" if busy else "normal"
            download_btn.configure(state=state)
            local_btn.configure(state=state)

        def model_status_cb(message: str) -> None:
            ui_call(lambda: model_status_var.set(message))

        def model_progress_cb(value: float) -> None:
            ui_call(lambda: progress_bar.set(max(0.0, min(1.0, value / 100.0))))

        def model_complete_cb(success: bool, message: str) -> None:
            def finish() -> None:
                set_model_busy(False)
                refresh_model_status()
                if not success:
                    messagebox.showerror("Vitra", message, parent=settings_window)

            ui_call(finish)

        def download_models_action() -> None:
            set_model_busy(True)
            progress_bar.set(0)
            engine.download_model(model_status_cb, model_progress_cb, model_complete_cb)

        def install_local_action() -> None:
            file_path = filedialog.askopenfilename(
                parent=settings_window,
                title="Chọn gói model Argos (.argosmodel)",
                filetypes=[("Argos Model", "*.argosmodel"), ("Tất cả file", "*.*")],
            )
            if file_path:
                set_model_busy(True)
                engine.install_from_local_file(file_path, model_status_cb, model_complete_cb)

        download_btn: ctk.CTkButton = ctk.CTkButton(
            btn_row,
            text="Tải đủ model VI↔EN",
            image=fluent_icon("download", 16, on_accent=True), compound="left",
            font=(BODY, 11, "bold"),
            fg_color="#005BD3",
            hover_color="#004EB8",
            height=32,
            corner_radius=6,
            command=download_models_action,
        )


        local_btn: ctk.CTkButton = ctk.CTkButton(
            btn_row,
            text="Cài từ file…",
            image=fluent_icon("folder-open", 16), compound="left",
            font=(BODY, 12),
            fg_color="transparent",
            text_color=("#334155", "#E2E8F0"),
            text_color_disabled=("#475569", "#A8B7CC"),
            hover_color=("#E2E8F0", "#334155"),
            border_width=1,
            border_color=("gray75", "gray40"),
            height=32,
            corner_radius=6,
            command=install_local_action,
        )


        refresh_btn = ctk.CTkButton(
            btn_row,
            text="Làm mới",
            image=fluent_icon("refresh-cw", 16), compound="left",
            font=(BODY, 12),
            fg_color="transparent",
            text_color=("#334155", "#E2E8F0"),
            text_color_disabled=("#475569", "#A8B7CC"),
            hover_color=("#E2E8F0", "#334155"),
            height=32,
            corner_radius=6,
            command=refresh_model_status,
        )
        _flow_controls(btn_row, [download_btn, local_btn, refresh_btn])

        refresh_model_status()

    def build_integrations() -> None:
        nonlocal saved_account
        p_int = create_page(
            "integrations",
            "Trình duyệt & OCR",
            "Cấu hình kết nối Extension (Chrome/Edge/Brave) và quét ảnh OCR.",
        )

        p_int_body = p_int
        p_int = settings_group(p_int_body, "Cloudflare Workers AI")

        try:
            stored = cloudflare.credentials()
            saved_account = stored[0] if stored else ""
            token_hint = "Đã lưu token. Chỉ nhập khi muốn thay token." if stored else "Nhập API Token rồi lưu cài đặt."
            del stored
        except RuntimeError as exc:
            saved_account = ""
            token_hint = str(exc)
        cf_account.set(saved_account)
        add_action_card(
            p_int, "cloud", "Cloudflare Account ID", "F2 gửi đoạn đang chọn tới SEA-LION. Mất kết nối sẽ dùng Argos.",
            lambda box: ctk.CTkEntry(box, width=150, textvariable=cf_account),
        )
        add_action_card(
            p_int, "key-round", "Workers AI API Token", token_hint,
            lambda box: ctk.CTkEntry(box, width=150, textvariable=cf_token, show="*"),
        )

        p_int = settings_group(p_int_body, "Kết nối trình duyệt")

        def build_bridge_switch(box: tk.Misc) -> ctk.CTkBaseClass:
            return _SettingsSwitch(box, bridge_enabled_var)

        add_action_card(
            p_int,
            "globe",
            "Browser Extension Bridge",
            "Giao tiếp WebSocket localhost để dịch văn bản trực tiếp trên trình duyệt web.",
            build_bridge_switch,
        )

        def build_port_control(box: tk.Misc) -> ctk.CTkBaseClass:
            return ctk.CTkEntry(
                box,
                textvariable=bridge_port_var,
                width=88,
                font=(BODY, 14),
                border_width=1,
                border_color=("#8797AA", "#73849A"),
                fg_color=("#F8FAFC", "#172234"),
                height=32,
                justify="center",
                corner_radius=6,
            )

        add_action_card(
            p_int,
            "plug",
            "Cổng Port localhost",
            "Cổng lắng nghe nội bộ giữa ứng dụng Vitra và Extension trình duyệt.",
            build_port_control,
        )

        def build_token_box(parent: tk.Misc) -> tk.Frame:
            box = tk.Frame(parent, bd=0, highlightthickness=0, bg=parent.cget("bg"))
            folder = ctk.CTkButton(
                box,
                text="Folder Ext",
                image=fluent_icon("folder-open", 16), compound="left",
                width=70,
                height=32,
                corner_radius=6,
                fg_color="transparent",
                text_color=("#334155", "#E2E8F0"),
                hover_color=("#E2E8F0", "#334155"),
                border_width=1,
                border_color=("gray75", "gray40"),
                command=lambda: os.startfile(Path(config.APP_DIR) / "browser_extension"),
            )
            copy = ctk.CTkButton(
                box,
                text="Copy",
                image=fluent_icon("copy", 16, on_accent=True), compound="left",
                width=50,
                height=32,
                corner_radius=6,
                fg_color="#005BD3",
                command=lambda: clipboard.safe_copy(token_var.get()),
            )
            entry = ctk.CTkEntry(
                box,
                textvariable=token_var,
                width=130,
                height=32,
                state="readonly",
                corner_radius=6,
            )
            _flow_controls(box, [entry, copy, folder])
            return box

        add_action_card(
            p_int,
            "key-round",
            "Mã bí mật kết nối Token",
            "Mã xác thực nội bộ để Extension kết nối an toàn với ứng dụng Vitra.",
            build_token_box,
        )

        p_int = settings_group(p_int_body, "Nhận diện chữ OCR")

        def build_ocr_switch(box: tk.Misc) -> ctk.CTkBaseClass:
            return _SettingsSwitch(box, ocr_var)

        add_action_card(
            p_int,
            "scan-text",
            "Nhận diện chữ OCR Offline",
            "Cho phép quét chữ và dịch ảnh chụp màn hình khi không thể bôi đen văn bản.",
            build_ocr_switch,
        )

        def build_ocr_hk_control(box: tk.Misc) -> ctk.CTkBaseClass:
            return ctk.CTkEntry(
                box,
                textvariable=ocr_hotkey_var,
                width=100,
                height=32,
                font=(BODY, 12, "bold"),
                justify="center",
                corner_radius=6,
            )

        add_action_card(
            p_int,
            "keyboard",
            "Phím tắt chụp vùng OCR",
            "Nhấn phím tắt này để mở vùng kéo chọn chụp màn hình dịch ngay lập tức.",
            build_ocr_hk_control,
        )

        def build_ocr_conf_control(box: tk.Misc) -> ctk.CTkBaseClass:
            return ctk.CTkEntry(
                box,
                textvariable=ocr_confidence_var,
                width=60,
                height=32,
                justify="center",
                corner_radius=6,
            )

        add_action_card(
            p_int,
            "crosshair",
            "Độ tin cậy OCR tối thiểu",
            "Ngưỡng tin cậy nhận diện chữ (0.0 đến 1.0) để lọc bỏ ký tự nhiễu.",
            build_ocr_conf_control,
        )

        ocr_status_badge = ctk.CTkLabel(
            p_int_body,
            text="Đang kiểm tra RapidOCR…",
            font=(BODY, 12),
            text_color=GENERAL_DESCRIPTION,
            anchor="w",
        )
        ocr_status_badge.pack(fill="x", padx=16, pady=(6, 0))

        status: Future[bool] = Future()

        def probe_ocr() -> None:
            try:
                status.set_result(find_spec("rapidocr_onnxruntime") is not None)
            except Exception as exc:
                status.set_exception(exc)

        def show_ocr_status() -> None:
            if not status.done():
                ocr_status_badge.after(100, show_ocr_status)
                return
            if status.exception():
                ocr_status_badge.configure(text="Không thể kiểm tra RapidOCR.")
                return
            installed = status.result()
            ocr_status_badge.configure(
                text="Đã cài RapidOCR" if installed else "RapidOCR chưa cài đặt",
                text_color=("#166534", "#86EFAC") if installed else ("#B91C1C", "#FCA5A5"),
            )

        ocr_status_badge.after_idle(
            threading.Thread(target=probe_ocr, daemon=True, name="vitra-ocr-status").start
        )
        ocr_status_badge.after(100, show_ocr_status)

    def build_glossary() -> None:
        p_gloss = create_page(
            "glossary",
            "Từ điển thuật ngữ (Glossary)",
            "Thiết lập các thuật ngữ bắt buộc dịch theo ý bạn (khớp chính xác ranh giới từ).",
        )

        tip_card = settings_group(p_gloss, "Quy tắc thay thế")
        ctk.CTkLabel(
            tip_card, fg_color=GENERAL_CARD,
            image=fluent_icon("lightbulb", 20), compound="left", text=" Mỗi dòng một quy tắc:  thuật_ngữ_nguồn = bản_dịch_bắt_buộc\nVí dụ:  AI = Trí tuệ nhân tạo\n           CTranslate2 = CTranslate2",
            font=(BODY, 12),
            text_color=GENERAL_DESCRIPTION,
            justify="left",
            anchor="w",
            padx=14,
            pady=10,
        ).pack(fill="x")

        editor_frame = _ActionCard(tip_card, fg_color=GENERAL_CARD)
        editor_frame.pack(fill="both", expand=True, pady=(1, 0))
        editor = tk.Text(editor_frame, font=("Consolas", -round(12 * editor_frame._get_widget_scaling())),
                         height=18, borderwidth=0, wrap="word", undo=True, padx=8, pady=6)
        scroll = _Scrollbar(editor_frame, style=_scrollbar_style(editor_frame), orient="vertical", command=editor.yview)
        editor.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", padx=(0, 2), pady=2)
        editor.pack(fill="both", expand=True, padx=(2, 0), pady=2)
        def style_editor(_event=None) -> None:
            bg = editor_frame._apply_appearance_mode(GENERAL_CARD)
            fg = editor_frame._apply_appearance_mode(("#0F172A", "#F8FAFC"))
            editor.configure(bg=bg, fg=fg, insertbackground=fg,
                             font=("Consolas", -round(12 * editor_frame._get_widget_scaling())))
        style_editor()
        editor_frame.style_copy = style_editor
        editor.insert("1.0", "\n".join(f"{key} = {value}" for key, value in original_glossary.items()))
        editor.edit_modified(False)
        def sync_glossary(_event: tk.Event) -> None:
            nonlocal glossary_draft
            if editor.edit_modified():
                glossary_draft = editor.get("1.0", "end-1c")
                editor.edit_modified(False)
        editor.bind("<<Modified>>", sync_glossary)

    builders: dict[str, Callable[[], None]] = {
        "general": build_general,
        "performance": build_performance,
        "appearance": build_appearance,
        "models": build_models,
        "integrations": build_integrations,
        "glossary": build_glossary,
    }
    request_page("general")
