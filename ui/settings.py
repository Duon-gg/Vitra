"""Modern Windows 11 Fluent Design Settings Window for Vitra.

Engineered with pixel-perfect 2-column grid alignment, instant zero-flicker
page switching via tkraise, and custom action setting cards.
"""

from __future__ import annotations

import ctypes
import os
import threading
import tkinter as tk
from collections.abc import Callable
from concurrent.futures import Future
from datetime import UTC, datetime, time, timedelta
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from core import clipboard, cloudflare, engine, ocr
from ui import tray
from ui.fluent_icons import icon as fluent_icon
from ui.motion_frames import FRAME_MS, QUOTA_EASE
from ui.typography import BODY, HEADING
from utils import config

APP_VERSION = "3.0.0"

settings_window: ctk.CTkToplevel | None = None


def _wrap_label(label: ctk.CTkLabel) -> ctk.CTkLabel:
    """Wrap to the allocated pixel width, converted to CTk logical units."""
    label.configure(justify="left")
    def resize(event: tk.Event) -> None:
        width = max(1, int(event.width / label._get_widget_scaling()) - 4)
        if label.cget("wraplength") != width:
            label.configure(wraplength=width)
    tk.Misc.bind(label, "<Configure>", resize, add="+")
    return label


def _flow_controls(box: ctk.CTkFrame, controls: list) -> None:
    """Keep a compact row when possible, otherwise stack inside the same column."""
    previous = False

    def arrange(event: tk.Event) -> None:
        nonlocal previous
        gap = round(6 * box._get_widget_scaling())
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


def open_settings_window(root: tk.Misc, on_save_callback: Callable[[], None]) -> None:
    global settings_window
    if settings_window and settings_window.winfo_exists():
        settings_window.deiconify()
        settings_window.lift()
        settings_window.focus_force()
        return

    # Sync appearance mode with configuration
    current_theme = str(config.config.get("theme", "light")).lower()
    ctk.set_appearance_mode("Dark" if current_theme == "dark" else "Light")
    ctk.set_default_color_theme("blue")
    ctk.ThemeManager.theme["CTkFont"]["family"] = BODY
    theme = ctk.ThemeManager.theme
    theme["CTkButton"].update(fg_color="#005BD3", hover_color="#004EB8",
                              text_color="#FFFFFF", text_color_disabled="#E2E8F0")
    theme["CTkSwitch"].update(fg_color=("#CBD5E1", "#475569"), border_width=0,
                              button_color=("#334155", "#F1F5F9"),
                              button_hover_color=("#1E293B", "#FFFFFF"),
                              progress_color=("#69B2FF", "#1768C4"))
    theme["CTkEntry"].update(border_color=("#718096", "#8393A8"),
                             placeholder_text_color=("#475569", "#CBD5E1"))
    theme["CTkProgressBar"]["fg_color"] = ("#DCE4ED", "#334155")
    theme["CTkSegmentedButton"].update(selected_color="#005BD3", selected_hover_color="#004EB8",
                                       unselected_color="#475569", unselected_hover_color="#334155",
                                       text_color="#FFFFFF")


    settings_window = ctk.CTkToplevel(root)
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
            settings_window.after(200, lambda: settings_window.iconbitmap(str(icon_path)))
    except Exception:
        pass

    # ==================== STATE VARIABLES ====================
    hotkey_var = tk.StringVar(value=str(config.config.get("hotkey", "f2")).upper())
    direction_labels = {
        "Tự nhận diện": "auto",
        "Việt → Anh": "vi_en",
        "Anh → Việt": "en_vi",
    }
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
    window = settings_window

    def remove_hud_binding(event: tk.Event) -> None:
        if event.widget is window:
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
    masthead = ctk.CTkFrame(settings_window, corner_radius=0, fg_color=("#F1F5FB", "#151E2F"))
    masthead.pack(fill="x")
    assets = tray.ICON_PATH.parent
    with Image.open(assets / "vitra-logo.png") as day, Image.open(assets / "vitra-logo-dark.png") as night:
        logo = ctk.CTkImage(light_image=day.copy(), dark_image=night.copy(), size=(132, 38))
    ctk.CTkLabel(masthead, text="", image=logo).pack(side="left", padx=24, pady=10)
    ctk.CTkFrame(settings_window, height=1, corner_radius=0, fg_color=("#D4DFEC", "#344053")).pack(fill="x")

    # Left Navigation Sidebar
    sidebar = ctk.CTkFrame(
        settings_window,
        width=212,
        corner_radius=0,
        fg_color=("#F8FAFC", "#0B1120"),
        border_width=1,
        border_color=("#E2E8F0", "#1E293B"),
    )
    sidebar.pack(side="left", fill="y")
    sidebar.pack_propagate(False)

    # Right Content Viewport
    content_viewport = ctk.CTkFrame(
        settings_window,
        corner_radius=0,
        fg_color=("#FCFDFF", "#0F172A"),
    )
    content_viewport.pack(side="right", fill="both", expand=True)

    # --- Sidebar Header ---
    brand_header = ctk.CTkFrame(sidebar, fg_color="transparent")
    brand_header.pack(side="bottom", fill="x", padx=18, pady=(0, 12))

    quota_summary = ctk.CTkLabel(
        brand_header, text="Đang đọc hạn mức AI…", font=(BODY, 12), anchor="w",
    )
    quota_summary.pack(fill="x", pady=(3, 0))

    # --- Navigation Items Definition ---
    nav_buttons: dict[str, ctk.CTkButton] = {}
    pages: dict[str, ctk.CTkScrollableFrame] = {}
    current_page_name: str | None = None

    def switch_page(name: str) -> None:
        nonlocal current_page_name
        target = pages.get(name)
        if target is None:
            return

        if current_page_name is not None and current_page_name in pages:
            pages[current_page_name].pack_forget()

        target.pack(fill="both", expand=True, padx=(28, 22), pady=(22, 14))
        current_page_name = name

        for btn_key, btn in nav_buttons.items():
            if btn_key == name:
                btn.configure(
                    fg_color=("#E3EDFE", "#1E293B"),
                    text_color=("#005BD3", "#38BDF8"),
                    border_width=1,
                    border_color=("#C9DBF9", "#38BDF8"),
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    text_color=("gray25", "gray85"),
                    border_width=0,
                )

    categories = [
        ("general", "Cài đặt"), ("performance", "Hiệu năng"),
        ("appearance", "Giao diện"), ("models", "Mô hình offline"),
        ("integrations", "Browser & OCR"), ("glossary", "Từ điển"),
    ]

    sidebar_footer = ctk.CTkFrame(sidebar, fg_color="transparent")
    sidebar_footer.pack(side="bottom", fill="x", padx=14, pady=10)
    nav_menu = ctk.CTkScrollableFrame(sidebar, fg_color="transparent", width=170)
    nav_menu.pack(fill="both", expand=True, padx=4, pady=(8, 0))

    nav_icons = {"general": "settings", "performance": "gauge", "appearance": "palette",
                 "models": "cpu", "integrations": "globe", "glossary": "book-open"}
    for key, label in categories:
        btn = ctk.CTkButton(
            nav_menu,
            text=label, image=fluent_icon(nav_icons[key], 24), compound="left", border_spacing=10,
            font=(HEADING, 17),
            anchor="w",
            height=46,
            corner_radius=8,
            fg_color="transparent",
            hover_color=("#E2E8F0", "#1E293B"),
            command=lambda k=key: switch_page(k),
        )
        btn.pack(fill="x", pady=2)
        nav_buttons[key] = btn

    # --- Sidebar Footer ---

    def on_theme_change(choice: str) -> None:
        mode = "Dark" if "Tối" in choice else "Light"
        ctk.set_appearance_mode(mode)
        config.config["theme"] = mode.lower()

    theme_segmented = ctk.CTkSegmentedButton(
        sidebar_footer,
        values=["Sáng", "Tối"],
        command=on_theme_change,
        font=(BODY, 11, "bold"),
        height=32,
    )
    theme_segmented.set("Tối" if current_theme == "dark" else "Sáng")
    theme_segmented.pack(fill="x", pady=(0, 10))

    def save() -> None:
        try:
            glossary_values: dict[str, str] = {}
            raw_text = glossary_textbox.get("1.0", "end-1c")
            for line_number, line in enumerate(raw_text.splitlines(), start=1):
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
                "direction": direction_labels[direction_var.get()],
                "startup": startup_var.get(),
                "sound_enabled": sound_var.get(),
                "floating_hud_enabled": hud_var.get(),
                "floating_hud_timeout_seconds": float(hud_timeout_var.get()),
                "theme": "dark" if "Tối" in theme_segmented.get() else "light",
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
            settings_window.after(600, settings_window.destroy)
        except (ValueError, RuntimeError, OSError) as exc:
            messagebox.showerror("Cấu hình không hợp lệ", str(exc), parent=settings_window)

    save_btn = ctk.CTkButton(
        sidebar_footer,
        text="Lưu cài đặt",
        image=fluent_icon("save", 16, on_accent=True), compound="left",
        font=(BODY, 12, "bold"),
        fg_color="#005BD3",
        hover_color="#004EB8",
        height=36,
        corner_radius=8,
        command=save,
    )
    save_btn.pack(fill="x", pady=(0, 6))

    close_btn = ctk.CTkButton(
        sidebar_footer,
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
    close_btn.pack(fill="x")

    # ==================== PIXEL-PERFECT ACTION CARD BUILDER ====================
    def create_page(key: str, title: str, subtitle: str) -> ctk.CTkScrollableFrame:
        page = ctk.CTkScrollableFrame(
            content_viewport,
            corner_radius=0,
            fg_color="transparent",
        )

        # Page Header Banner
        header = ctk.CTkFrame(page, fg_color="transparent")
        header.pack(fill="x", pady=(0, 16))
        ctk.CTkLabel(
            header,
            text=title,
            font=(HEADING, 36),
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
        return page

    def add_action_card(
        parent: ctk.CTkFrame,
        icon: str,
        title: str,
        description: str,
        control_builder: Callable[[ctk.CTkFrame], ctk.CTkBaseClass | None],
    ) -> ctk.CTkFrame:
        """Create a setting card with strict 2-column grid alignment."""
        card = ctk.CTkFrame(
            parent,
            corner_radius=10,
            border_width=1,
            border_color=("#E2E8F0", "#334155"),
            fg_color=("#FFFFFF", "#1E293B"),
        )
        card.pack(fill="x", pady=4)
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=0)

        # Left: Icon Badge + Text Group
        left_group = ctk.CTkFrame(card, fg_color="transparent")
        left_group.grid(row=0, column=0, sticky="ew", padx=(18, 10), pady=15)

        ctk.CTkLabel(left_group, text="", image=fluent_icon(icon, 27),
                     width=32).pack(side="left", padx=(0, 12))

        text_col = ctk.CTkFrame(left_group, fg_color="transparent")
        text_col.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(
            text_col,
            text=title,
            font=(HEADING, 18),
            text_color=("#0F172A", "#F8FAFC"),
            anchor="w",
        ).pack(fill="x")

        if description:
            ctk.CTkLabel(
                text_col,
                text=description,
                wraplength=275,
                font=(BODY, 12),
                text_color=("#475569", "#B6C2D2"),
                anchor="w",
                justify="left",
            ).pack(fill="x", pady=(2, 0))

        # Right: Fixed Anchor Control Container
        control_container = ctk.CTkFrame(card, fg_color="transparent")
        control_container.grid(row=0, column=1, sticky="e", padx=(0, 18), pady=12)
        control_builder(control_container)
        for label in text_col.winfo_children():
            if isinstance(label, ctk.CTkLabel):
                _wrap_label(label)

        stacked = False

        def reflow(event: tk.Event) -> None:
            nonlocal stacked
            scale = card._get_widget_scaling()
            # Reserve room for the icon, gutters and a readable text column.
            minimum = max(sum(ch.winfo_reqwidth() for ch in control_container.winfo_children()
                              if not isinstance(ch, tk.Canvas)), 220 * scale)
            narrow = event.width < minimum + 245 * scale
            if narrow == stacked:
                return
            stacked = narrow
            left_group.grid_configure(columnspan=2 if narrow else 1)
            control_container.grid_configure(row=int(narrow), column=0 if narrow else 1,
                                            columnspan=2 if narrow else 1,
                                            sticky="ew" if narrow else "e",
                                            padx=(18 if narrow else 0, 18), pady=(0, 12) if narrow else 12)
        tk.Misc.bind(card, "<Configure>", reflow, add="+")

        return card

    # ==================== PAGE 1: GENERAL ====================
    p_gen = create_page(
        "general",
        "Cài đặt",
        "Dịch văn bản đã chọn giữa tiếng Việt và tiếng Anh.",
    )

    def build_hotkey_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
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
        p_gen,
        "keyboard",
        "Phím dịch",
        "",
        lambda box: build_hotkey_control(box).pack(side="right"),
    )

    def model_value(value: str, box: ctk.CTkFrame) -> None:
        ctk.CTkLabel(box, text=value, width=166, height=36, corner_radius=6,
                     fg_color=("#EFF3FA", "#293648"), font=(BODY, 16)).pack(side="right")

    for icon, title, value in (("cloud", "Mô hình", "SEA-LION v4 27B"), ("layers", "Dự phòng", "Argos")):
        add_action_card(p_gen, icon, title, "", partial(model_value, value))

    add_action_card(p_gen, "app-window", "Cửa sổ dịch", "",
                    lambda box: ctk.CTkSwitch(box, text="", variable=hud_var, width=46,
                                              switch_width=42, switch_height=22, corner_radius=9).pack(side="right"))

    def build_dir_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkOptionMenu(
            box,
            variable=direction_var,
            values=list(direction_labels),
            width=150,
            height=32,
            corner_radius=6,
            fg_color=("#F6F8FC", "#0F172A"),
            button_color=("#DBEAFE", "#334155"),
            button_hover_color=("#BFDBFE", "#475569"),
            text_color=("gray10", "gray95"),
        )

    direction_card = add_action_card(
        p_gen,
        "languages",
        "Chiều dịch mặc định",
        "Tự động nhận diện ngôn ngữ nguồn hoặc cố định một chiều dịch duy nhất.",
        lambda box: build_dir_control(box).pack(side="right"),
    )

    def build_accent_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=normalize_accentless_var,
            switch_width=42, switch_height=22, corner_radius=9,
            width=46,
        )

    add_action_card(
        p_gen,
        "check",
        "Tự chuẩn hóa tiếng Việt không dấu",
        "Khôi phục dấu câu chuẩn trước khi dịch (ví dụ: 'toi dang hoc' → 'tôi đang học').",
        lambda box: build_accent_switch(box).pack(side="right"),
    )

    def build_startup_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=startup_var,
            switch_width=42, switch_height=22, corner_radius=9,
            width=46,
        )

    add_action_card(
        p_gen,
        "power",
        "Khởi động cùng Windows",
        "Tự động chạy ngầm Vitra vào khay hệ thống khi bạn đăng nhập máy tính.",
        lambda box: build_startup_switch(box).pack(side="right"),
    )

    # ==================== PAGE 2: PERFORMANCE ====================
    p_perf = create_page(
        "performance",
        "Hiệu năng & RAM",
        "Cấu hình cách nạp và giải phóng mô hình dịch thuật để tối ưu RAM máy.",
    )

    def build_perf_control(box: ctk.CTkFrame) -> None:
        choices = ctk.CTkFrame(box, fg_color=("#F1F5F9", "#273449"), corner_radius=8)
        choices.pack(side="right")
        for label in performance_labels:
            choice = ctk.CTkRadioButton(
                choices, text=label, variable=performance_var, value=label,
                height=28, font=(BODY, 13), radiobutton_width=16, radiobutton_height=16,
                border_width_unchecked=1, border_width_checked=5,
                border_color=("#64748B", "#94A3B8"), fg_color=("#005BD3", "#7DB8FF"),
                hover_color=("#004EB8", "#AFD4FF"),
            )
            choice.pack(anchor="w", padx=12, pady=2)

    add_action_card(
        p_perf,
        "gauge",
        "Chế độ hiệu năng & RAM",
        "Cân bằng tự giải phóng khi rảnh; Hiệu năng giữ model trong RAM để dịch tức thì.",
        build_perf_control,
    )

    def build_unload_box(box: ctk.CTkFrame) -> None:
        ctk.CTkLabel(box, text="phút", font=(BODY, 12)).pack(side="right", padx=(4, 0))
        ctk.CTkEntry(
            box,
            textvariable=unload_var,
            width=55,
            height=32,
            justify="center",
            corner_radius=6,
        ).pack(side="right")

    add_action_card(
        p_perf,
        "timer",
        "Thời gian tự giải phóng RAM",
        "Khoảng thời gian không dùng trước khi Vitra tự động giải phóng model khỏi RAM.",
        build_unload_box,
    )

    def build_compute_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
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
        lambda box: build_compute_control(box).pack(side="right"),
    )

    def build_device_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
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
        lambda box: build_device_control(box).pack(side="right"),
    )

    # ==================== PAGE 3: APPEARANCE & HUD ====================
    p_app = create_page(
        "appearance",
        "Giao diện & HUD",
        "Cấu hình bong bóng dịch nổi (Floating HUD) và âm thanh phản hồi.",
    )

    def build_hud_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=hud_var,
            switch_width=42, switch_height=22, corner_radius=9,
            width=46,
        )

    add_action_card(
        p_app,
        "app-window",
        "Cửa sổ dịch nổi (Floating HUD)",
        "Hiện bản dịch và hạn mức còn lại khi dùng SEA-LION.",
        lambda box: build_hud_switch(box).pack(side="right"),
    )

    def build_slider_box(box: ctk.CTkFrame) -> None:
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

    add_action_card(
        p_app,
        "hourglass",
        "Thời gian tự đóng cửa sổ nổi",
        "Số giây cửa sổ HUD tự biến mất (sẽ tạm dừng đếm ngược khi bạn rê chuột vào).",
        build_slider_box,
    )

    def build_sound_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=sound_var,
            switch_width=42, switch_height=22, corner_radius=9,
            width=46,
        )

    add_action_card(
        p_app,
        "bell",
        "Âm thanh thông báo nhẹ (Ting)",
        "Phát âm thanh nhẹ nhàng sau khi hoàn tất dịch thuật hoặc nhận diện chữ OCR.",
        lambda box: build_sound_switch(box).pack(side="right"),
    )

    def build_restore_box(box: ctk.CTkFrame) -> None:
        ctk.CTkLabel(box, text="giây", font=(BODY, 12)).pack(side="right", padx=(4, 0))
        ctk.CTkEntry(
            box,
            textvariable=restore_var,
            width=55,
            height=32,
            justify="center",
            corner_radius=6,
        ).pack(side="right")

    add_action_card(
        p_app,
        "clipboard",
        "Độ trễ khôi phục bộ nhớ tạm",
        "Thời gian chờ trước khi khôi phục nội dung clipboard gốc của bạn sau khi dán.",
        build_restore_box,
    )

    # ==================== PAGE 4: MODELS ====================
    p_models = create_page(
        "models",
        "Mô hình dịch AI (Argos)",
        "Quản lý gói mô hình dịch thuật offline được lưu trữ trên ổ đĩa máy tính.",
    )

    model_status_var = tk.StringVar(value="Đang kiểm tra…")
    status_card = ctk.CTkFrame(
        p_models,
        corner_radius=10,
        border_width=1,
        border_color=("#E2E8F0", "#334155"),
        fg_color=("#FFFFFF", "#1E293B"),
    )
    status_card.pack(fill="x", pady=4)
    s_inner = ctk.CTkFrame(status_card, fg_color="transparent")
    s_inner.pack(fill="x", padx=18, pady=16)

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

    btn_row = ctk.CTkFrame(s_inner, fg_color="transparent")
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

    download_btn = ctk.CTkButton(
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


    local_btn = ctk.CTkButton(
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

    # ==================== PAGE 5: INTEGRATIONS ====================
    p_int = create_page(
        "integrations",
        "Trình duyệt & OCR",
        "Cấu hình kết nối Extension (Chrome/Edge/Brave) và quét ảnh OCR.",
    )

    quota = ctk.CTkFrame(p_gen, corner_radius=10, fg_color=("#FFFFFF", "#1E293B"),
                         border_width=1, border_color=("#D7DFEB", "#334155"))
    quota.pack(fill="x", pady=4, before=direction_card)
    ctk.CTkLabel(quota, text="Hạn mức AI", image=fluent_icon("chart-pie", 28), compound="left", padx=8, font=(HEADING, 20)).grid(
        row=0, column=0, sticky="w", padx=14, pady=(8, 0)
    )
    quota.grid_columnconfigure(0, weight=1)
    usage_label = ctk.CTkLabel(quota, text="", anchor="w", font=(BODY, 14), justify="left")
    usage_label.grid(row=1, column=0, sticky="ew", padx=22, pady=(2, 6))
    percent_label = ctk.CTkLabel(quota, text="—", font=(HEADING, 28))
    percent_label.grid(row=0, column=1, sticky="e", padx=16, pady=(6, 0))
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
                f"Đã dùng {used:,.2f} / {limit:,} Neurons"
                f"\nĐặt lại lúc {reset:%H:%M · %d/%m} (giờ máy)"
            ))
            percent_label.configure(text=percent, text_color=("#92400E", "#FBBF24") if low else ("#075FE4", "#7DB8FF"))
            animate_bar(fraction)
            usage_bar.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 12))
            until_reset = (reset - datetime.now(UTC)).total_seconds()
            next_refresh = quota.after(max(100, min(60000, int(until_reset * 1000))), refresh_usage)

        threading.Thread(target=fetch, daemon=True, name="vitra-usage").start()
        quota.after(100, display)

    refresh_button = ctk.CTkButton(quota, text="Làm mới", image=fluent_icon("refresh-cw", 15, on_accent=True), compound="left", width=90, command=refresh_usage)
    refresh_button.grid(row=1, column=1, sticky="e", padx=14, pady=(8, 0))

    try:
        stored = cloudflare.credentials()
        saved_account = stored[0] if stored else ""
        token_hint = "Đã lưu token. Chỉ nhập khi muốn thay token." if stored else "Nhập API Token rồi lưu cài đặt."
        del stored
    except RuntimeError as exc:
        saved_account = ""
        token_hint = str(exc)
    cf_account = tk.StringVar(value=saved_account)
    cf_token = tk.StringVar()
    add_action_card(
        p_int, "cloud", "Cloudflare Account ID", "F2 gửi đoạn đang chọn tới SEA-LION. Mất kết nối sẽ dùng Argos.",
        lambda box: ctk.CTkEntry(box, width=150, textvariable=cf_account).pack(side="right"),
    )
    add_action_card(
        p_int, "key-round", "Workers AI API Token", token_hint,
        lambda box: ctk.CTkEntry(box, width=150, textvariable=cf_token, show="*").pack(side="right"),
    )

    def build_bridge_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=bridge_enabled_var,
            switch_width=42, switch_height=22, corner_radius=9,
            width=46,
        )

    add_action_card(
        p_int,
        "globe",
        "Browser Extension Bridge",
        "Giao tiếp WebSocket localhost để dịch văn bản trực tiếp trên trình duyệt web.",
        lambda box: build_bridge_switch(box).pack(side="right"),
    )

    def build_port_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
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
        lambda box: build_port_control(box).pack(side="right"),
    )

    def build_token_box(box: ctk.CTkFrame) -> None:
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

    add_action_card(
        p_int,
        "key-round",
        "Mã bí mật kết nối Token",
        "Mã xác thực nội bộ để Extension kết nối an toàn với ứng dụng Vitra.",
        build_token_box,
    )

    def build_ocr_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=ocr_var,
            switch_width=42, switch_height=22, corner_radius=9,
            width=46,
        )

    add_action_card(
        p_int,
        "scan-text",
        "Nhận diện chữ OCR Offline",
        "Cho phép quét chữ và dịch ảnh chụp màn hình khi không thể bôi đen văn bản.",
        lambda box: build_ocr_switch(box).pack(side="right"),
    )

    def build_ocr_hk_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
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
        lambda box: build_ocr_hk_control(box).pack(side="right"),
    )

    def build_ocr_conf_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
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
        lambda box: build_ocr_conf_control(box).pack(side="right"),
    )

    ocr_status_badge = ctk.CTkLabel(
        p_int,
        text=f"Trạng thái thư viện: {'RapidOCR sẵn sàng' if ocr.SERVICE.available else 'RapidOCR chưa cài đặt'}",
        font=(BODY, 12),
        text_color=("#166534", "#86EFAC") if ocr.SERVICE.available else ("#B91C1C", "#FCA5A5"),
        anchor="w",
    )
    ocr_status_badge.pack(fill="x", padx=16, pady=(6, 0))

    # ==================== PAGE 6: GLOSSARY ====================
    p_gloss = create_page(
        "glossary",
        "Từ điển thuật ngữ (Glossary)",
        "Thiết lập các thuật ngữ bắt buộc dịch theo ý bạn (khớp chính xác ranh giới từ).",
    )

    tip_card = ctk.CTkFrame(
        p_gloss,
        corner_radius=8,
        fg_color=("#E3EDFE", "#1E293B"),
        border_width=1,
        border_color=("#C9DBF9", "#334155"),
    )
    tip_card.pack(fill="x", pady=(0, 10))
    ctk.CTkLabel(
        tip_card,
        image=fluent_icon("lightbulb", 20), compound="left", text=" Mỗi dòng một quy tắc:  thuật_ngữ_nguồn = bản_dịch_bắt_buộc\nVí dụ:  AI = Trí tuệ nhân tạo\n           CTranslate2 = CTranslate2",
        font=("Consolas", 11),
        text_color=("#004EB8", "#38BDF8"),
        justify="left",
        anchor="w",
        padx=14,
        pady=10,
    ).pack(fill="x")

    glossary_textbox = ctk.CTkTextbox(
        p_gloss,
        font=("Consolas", 12),
        height=340,
        corner_radius=8,
        border_width=1,
        border_color=("#CBD5E1", "#334155"),
        fg_color=("#FFFFFF", "#1E293B"),
    )
    glossary_textbox.pack(fill="both", expand=True)

    existing_glossary = config.config.get("glossary", {})
    if isinstance(existing_glossary, dict):
        glossary_textbox.insert(
            "1.0",
            "\n".join(f"{source} = {target}" for source, target in existing_glossary.items()),
        )

    # Initial show of General page
    switch_page("general")
    refresh_usage()
