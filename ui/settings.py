"""Modern Windows 11 Fluent Design Settings Window for Vitra.

Engineered with pixel-perfect 2-column grid alignment, instant zero-flicker
page switching via tkraise, and custom action setting cards.
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import clipboard, engine, ocr
from utils import config

APP_VERSION = "3.0.0"

settings_window: ctk.CTkToplevel | None = None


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

    settings_window = ctk.CTkToplevel(root)
    settings_window.title("Cài đặt Vitra")
    settings_window.geometry("860x700")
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
    hud_timeout_var = tk.DoubleVar(value=float(config.config.get("floating_hud_timeout_seconds", 6.0)))

    bridge_enabled_var = tk.BooleanVar(value=bool(config.config.get("browser_bridge_enabled", True)))
    bridge_port_var = tk.StringVar(value=str(config.config.get("browser_bridge_port", 8765)))
    token_var = tk.StringVar(value=str(config.config.get("browser_bridge_token", "")))
    uia_var = tk.BooleanVar(value=bool(config.config.get("uiautomation_enabled", True)))
    ocr_var = tk.BooleanVar(value=bool(config.config.get("ocr_enabled", True)))
    ocr_hotkey_var = tk.StringVar(value=str(config.config.get("ocr_hotkey", "alt+f2")).upper())
    ocr_confidence_var = tk.StringVar(value=str(config.config.get("ocr_min_confidence", 0.45)))

    # ==================== MAIN 2-PANE ARCHITECTURE ====================
    # Left Navigation Sidebar
    sidebar = ctk.CTkFrame(
        settings_window,
        width=230,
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
        fg_color=("#F1F5F9", "#0F172A"),
    )
    content_viewport.pack(side="right", fill="both", expand=True)

    # --- Sidebar Header ---
    brand_header = ctk.CTkFrame(sidebar, fg_color="transparent")
    brand_header.pack(fill="x", padx=18, pady=(20, 14))

    ctk.CTkLabel(
        brand_header,
        text="✦ Vitra",
        font=("Segoe UI", 20, "bold"),
        text_color=("#0284C7", "#38BDF8"),
        anchor="w",
    ).pack(fill="x")

    ctk.CTkLabel(
        brand_header,
        text=f"v{APP_VERSION} • Offline Translator",
        font=("Segoe UI", 10),
        text_color=("gray45", "gray65"),
        anchor="w",
    ).pack(fill="x", pady=(1, 6))

    status_badge = ctk.CTkFrame(
        brand_header,
        fg_color=("#E0F2FE", "#1E293B"),
        corner_radius=6,
        border_width=1,
        border_color=("#BAE6FD", "#334155"),
    )
    status_badge.pack(fill="x", pady=(2, 0))
    ctk.CTkLabel(
        status_badge,
        text="● 100% Offline Ready",
        font=("Segoe UI", 10, "bold"),
        text_color=("#0369A1", "#38BDF8"),
        pady=3,
    ).pack()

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

        target.pack(fill="both", expand=True, padx=24, pady=20)
        current_page_name = name

        for btn_key, btn in nav_buttons.items():
            if btn_key == name:
                btn.configure(
                    fg_color=("#E0F2FE", "#1E293B"),
                    text_color=("#0284C7", "#38BDF8"),
                    border_width=1,
                    border_color=("#BAE6FD", "#38BDF8"),
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    text_color=("gray25", "gray85"),
                    border_width=0,
                )

    categories = [
        ("general", "⚙  Cài đặt chung"),
        ("performance", "⚡  Hiệu năng & RAM"),
        ("appearance", "🎨  Giao diện & HUD"),
        ("models", "📦  Mô hình dịch AI"),
        ("integrations", "🔌  Browser & OCR"),
        ("glossary", "📖  Từ điển Glossary"),
    ]

    nav_menu = ctk.CTkFrame(sidebar, fg_color="transparent")
    nav_menu.pack(fill="x", padx=12, pady=(6, 0))

    for key, label in categories:
        btn = ctk.CTkButton(
            nav_menu,
            text=label,
            font=("Segoe UI", 12, "bold"),
            anchor="w",
            height=38,
            corner_radius=8,
            fg_color="transparent",
            hover_color=("#E2E8F0", "#1E293B"),
            command=lambda k=key: switch_page(k),
        )
        btn.pack(fill="x", pady=2)
        nav_buttons[key] = btn

    # --- Sidebar Footer ---
    sidebar_footer = ctk.CTkFrame(sidebar, fg_color="transparent")
    sidebar_footer.pack(side="bottom", fill="x", padx=14, pady=16)

    def on_theme_change(choice: str) -> None:
        mode = "Dark" if "Tối" in choice else "Light"
        ctk.set_appearance_mode(mode)
        config.config["theme"] = mode.lower()

    theme_segmented = ctk.CTkSegmentedButton(
        sidebar_footer,
        values=["☀️ Sáng", "🌙 Tối"],
        command=on_theme_change,
        font=("Segoe UI", 11, "bold"),
        height=32,
    )
    theme_segmented.set("🌙 Tối" if current_theme == "dark" else "☀️ Sáng")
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

            config.config.update(
                {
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
            )
            config.save_config()
            if not config.set_startup(config.config["startup"]):
                raise RuntimeError("Không thể thay đổi cấu hình khởi động cùng Windows")

            # Visual confirmation feedback
            save_btn.configure(text="✓ Đã lưu cài đặt!", fg_color="#10B981")
            on_save_callback()
            settings_window.after(600, settings_window.destroy)
        except (ValueError, RuntimeError, OSError) as exc:
            messagebox.showerror("Cấu hình không hợp lệ", str(exc), parent=settings_window)

    save_btn = ctk.CTkButton(
        sidebar_footer,
        text="Lưu cài đặt",
        font=("Segoe UI", 12, "bold"),
        fg_color="#0284C7",
        hover_color="#0369A1",
        height=36,
        corner_radius=8,
        command=save,
    )
    save_btn.pack(fill="x", pady=(0, 6))

    close_btn = ctk.CTkButton(
        sidebar_footer,
        text="Đóng",
        font=("Segoe UI", 11),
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
            font=("Segoe UI", 19, "bold"),
            text_color=("#0F172A", "#F8FAFC"),
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            header,
            text=subtitle,
            font=("Segoe UI", 11),
            text_color=("gray50", "gray65"),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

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
        left_group.grid(row=0, column=0, sticky="w", padx=(16, 12), pady=12)

        icon_frame = ctk.CTkFrame(
            left_group,
            width=36,
            height=36,
            corner_radius=8,
            fg_color=("#E0F2FE", "#0F172A"),
            border_width=1,
            border_color=("#BAE6FD", "#334155"),
        )
        icon_frame.pack(side="left", padx=(0, 12))
        icon_frame.pack_propagate(False)

        ctk.CTkLabel(
            icon_frame,
            text=icon,
            font=("Segoe UI Emoji", 14),
            text_color=("#0284C7", "#38BDF8"),
        ).place(relx=0.5, rely=0.5, anchor="center")

        text_col = ctk.CTkFrame(left_group, fg_color="transparent")
        text_col.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(
            text_col,
            text=title,
            font=("Segoe UI", 12, "bold"),
            text_color=("#0F172A", "#F8FAFC"),
            anchor="w",
        ).pack(fill="x")

        if description:
            ctk.CTkLabel(
                text_col,
                text=description,
                font=("Segoe UI", 10),
                text_color=("gray50", "gray65"),
                anchor="w",
                justify="left",
            ).pack(fill="x", pady=(2, 0))

        # Right: Fixed Anchor Control Container
        control_container = ctk.CTkFrame(card, fg_color="transparent")
        control_container.grid(row=0, column=1, sticky="e", padx=(0, 18), pady=12)
        control_builder(control_container)

        return card

    # ==================== PAGE 1: GENERAL ====================
    p_gen = create_page(
        "general",
        "⚙ Cài đặt chung",
        "Tùy chỉnh phím tắt dịch toàn hệ thống, hướng dịch và khởi động.",
    )

    def build_hotkey_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkEntry(
            box,
            textvariable=hotkey_var,
            width=100,
            height=32,
            font=("Segoe UI", 12, "bold"),
            justify="center",
            corner_radius=6,
            fg_color=("#F8FAFC", "#0F172A"),
            border_width=1,
            border_color=("#CBD5E1", "#475569"),
        )

    add_action_card(
        p_gen,
        "⌨",
        "Phím tắt toàn hệ thống (Hotkey)",
        "Bôi đen văn bản ở bất kỳ ứng dụng nào và nhấn phím tắt để dịch tức thì.",
        lambda box: build_hotkey_control(box).pack(side="right"),
    )

    def build_dir_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkOptionMenu(
            box,
            variable=direction_var,
            values=list(direction_labels),
            width=150,
            height=32,
            corner_radius=6,
            fg_color=("#F1F5F9", "#0F172A"),
            button_color=("#0284C7", "#0284C7"),
            text_color=("gray10", "gray95"),
        )

    add_action_card(
        p_gen,
        "🌐",
        "Chiều dịch mặc định",
        "Tự động nhận diện ngôn ngữ nguồn hoặc cố định một chiều dịch duy nhất.",
        lambda box: build_dir_control(box).pack(side="right"),
    )

    def build_accent_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=normalize_accentless_var,
            progress_color="#0284C7",
            width=46,
        )

    add_action_card(
        p_gen,
        "✓",
        "Tự chuẩn hóa tiếng Việt không dấu",
        "Khôi phục dấu câu chuẩn trước khi dịch (ví dụ: 'toi dang hoc' → 'tôi đang học').",
        lambda box: build_accent_switch(box).pack(side="right"),
    )

    def build_startup_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=startup_var,
            progress_color="#0284C7",
            width=46,
        )

    add_action_card(
        p_gen,
        "🪟",
        "Khởi động cùng Windows",
        "Tự động chạy ngầm Vitra vào khay hệ thống khi bạn đăng nhập máy tính.",
        lambda box: build_startup_switch(box).pack(side="right"),
    )

    # ==================== PAGE 2: PERFORMANCE ====================
    p_perf = create_page(
        "performance",
        "⚡ Hiệu năng & RAM",
        "Cấu hình cách nạp và giải phóng mô hình dịch thuật để tối ưu RAM máy.",
    )

    def build_perf_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkOptionMenu(
            box,
            variable=performance_var,
            values=list(performance_labels),
            width=190,
            height=32,
            corner_radius=6,
            fg_color=("#F1F5F9", "#0F172A"),
            button_color=("#0284C7", "#0284C7"),
            text_color=("gray10", "gray95"),
        )

    add_action_card(
        p_perf,
        "⚡",
        "Chế độ hiệu năng & RAM",
        "Cân bằng tự giải phóng khi rảnh; Hiệu năng giữ model trong RAM để dịch tức thì.",
        lambda box: build_perf_control(box).pack(side="right"),
    )

    def build_unload_box(box: ctk.CTkFrame) -> None:
        ctk.CTkLabel(box, text="phút", font=("Segoe UI", 11)).pack(side="right", padx=(4, 0))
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
        "⏱",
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
            fg_color=("#F1F5F9", "#0F172A"),
            button_color=("#0284C7", "#0284C7"),
            text_color=("gray10", "gray95"),
        )

    add_action_card(
        p_perf,
        "⚙",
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
            fg_color=("#F1F5F9", "#0F172A"),
            button_color=("#0284C7", "#0284C7"),
            text_color=("gray10", "gray95"),
        )

    add_action_card(
        p_perf,
        "🖥",
        "Thiết bị tính toán (Device)",
        "Sử dụng CPU máy hoặc GPU CUDA nếu máy tính có card đồ họa rời NVIDIA.",
        lambda box: build_device_control(box).pack(side="right"),
    )

    # ==================== PAGE 3: APPEARANCE & HUD ====================
    p_app = create_page(
        "appearance",
        "🎨 Giao diện & HUD",
        "Cấu hình bong bóng dịch nổi (Floating HUD) và âm thanh phản hồi.",
    )

    def build_hud_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=hud_var,
            progress_color="#0284C7",
            width=46,
        )

    add_action_card(
        p_app,
        "🪟",
        "Cửa sổ dịch nổi (Floating HUD)",
        "Bật bong bóng nổi cạnh con trỏ khi không thể thay thế trực tiếp (PDF, Web, ảnh).",
        lambda box: build_hud_switch(box).pack(side="right"),
    )

    def build_slider_box(box: ctk.CTkFrame) -> None:
        sec_lbl = ctk.CTkLabel(
            box,
            text=f"{int(hud_timeout_var.get())}s",
            font=("Segoe UI", 11, "bold"),
            width=28,
        )
        slider = ctk.CTkSlider(
            box,
            from_=2,
            to=30,
            number_of_steps=28,
            width=120,
            progress_color="#0284C7",
            variable=hud_timeout_var,
            command=lambda val: sec_lbl.configure(text=f"{int(val)}s"),
        )
        sec_lbl.pack(side="right", padx=(6, 0))
        slider.pack(side="right")

    add_action_card(
        p_app,
        "⏳",
        "Thời gian tự đóng cửa sổ nổi",
        "Số giây cửa sổ HUD tự biến mất (sẽ tạm dừng đếm ngược khi bạn rê chuột vào).",
        build_slider_box,
    )

    def build_sound_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=sound_var,
            progress_color="#0284C7",
            width=46,
        )

    add_action_card(
        p_app,
        "🔔",
        "Âm thanh thông báo nhẹ (Ting)",
        "Phát âm thanh nhẹ nhàng sau khi hoàn tất dịch thuật hoặc nhận diện chữ OCR.",
        lambda box: build_sound_switch(box).pack(side="right"),
    )

    def build_restore_box(box: ctk.CTkFrame) -> None:
        ctk.CTkLabel(box, text="giây", font=("Segoe UI", 11)).pack(side="right", padx=(4, 0))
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
        "📋",
        "Độ trễ khôi phục bộ nhớ tạm",
        "Thời gian chờ trước khi khôi phục nội dung clipboard gốc của bạn sau khi dán.",
        build_restore_box,
    )

    # ==================== PAGE 4: MODELS ====================
    p_models = create_page(
        "models",
        "📦 Mô hình dịch AI (Argos)",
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
        font=("Segoe UI", 13, "bold"),
        text_color=("#0F172A", "#F8FAFC"),
        anchor="w",
    ).pack(fill="x")

    status_lbl = ctk.CTkLabel(
        s_inner,
        textvariable=model_status_var,
        font=("Segoe UI", 11),
        text_color=("#0284C7", "#38BDF8"),
        anchor="w",
    )
    status_lbl.pack(fill="x", pady=(4, 12))

    progress_bar = ctk.CTkProgressBar(s_inner, progress_color="#0284C7", corner_radius=6)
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
        font=("Segoe UI", 11, "bold"),
        fg_color="#0284C7",
        hover_color="#0369A1",
        height=32,
        corner_radius=6,
        command=download_models_action,
    )
    download_btn.pack(side="left", padx=(0, 8))

    local_btn = ctk.CTkButton(
        btn_row,
        text="Cài từ file…",
        font=("Segoe UI", 11),
        fg_color="transparent",
        hover_color=("#E2E8F0", "#334155"),
        border_width=1,
        border_color=("gray75", "gray40"),
        height=32,
        corner_radius=6,
        command=install_local_action,
    )
    local_btn.pack(side="left", padx=(0, 8))

    refresh_btn = ctk.CTkButton(
        btn_row,
        text="Làm mới",
        font=("Segoe UI", 11),
        fg_color="transparent",
        hover_color=("#E2E8F0", "#334155"),
        height=32,
        corner_radius=6,
        command=refresh_model_status,
    )
    refresh_btn.pack(side="left")

    refresh_model_status()

    # ==================== PAGE 5: INTEGRATIONS ====================
    p_int = create_page(
        "integrations",
        "🌐 Trình duyệt & OCR",
        "Cấu hình kết nối Extension (Chrome/Edge/Brave) và quét ảnh OCR.",
    )

    def build_bridge_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=bridge_enabled_var,
            progress_color="#0284C7",
            width=46,
        )

    add_action_card(
        p_int,
        "🌐",
        "Browser Extension Bridge",
        "Giao tiếp WebSocket localhost để dịch văn bản trực tiếp trên trình duyệt web.",
        lambda box: build_bridge_switch(box).pack(side="right"),
    )

    def build_port_control(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkEntry(
            box,
            textvariable=bridge_port_var,
            width=70,
            height=32,
            justify="center",
            corner_radius=6,
        )

    add_action_card(
        p_int,
        "🔌",
        "Cổng Port localhost",
        "Cổng lắng nghe nội bộ giữa ứng dụng Vitra và Extension trình duyệt.",
        lambda box: build_port_control(box).pack(side="right"),
    )

    def build_token_box(box: ctk.CTkFrame) -> None:
        ctk.CTkButton(
            box,
            text="Folder Ext",
            width=70,
            height=32,
            corner_radius=6,
            fg_color="transparent",
            border_width=1,
            border_color=("gray75", "gray40"),
            command=lambda: os.startfile(Path(config.APP_DIR) / "browser_extension"),
        ).pack(side="right")
        ctk.CTkButton(
            box,
            text="Copy",
            width=50,
            height=32,
            corner_radius=6,
            fg_color="#0284C7",
            command=lambda: clipboard.safe_copy(token_var.get()),
        ).pack(side="right", padx=(6, 6))
        ctk.CTkEntry(
            box,
            textvariable=token_var,
            width=130,
            height=32,
            state="readonly",
            corner_radius=6,
        ).pack(side="right")

    add_action_card(
        p_int,
        "🔑",
        "Mã bí mật kết nối Token",
        "Mã xác thực nội bộ để Extension kết nối an toàn với ứng dụng Vitra.",
        build_token_box,
    )

    def build_ocr_switch(box: ctk.CTkFrame) -> ctk.CTkBaseClass:
        return ctk.CTkSwitch(
            box,
            text="",
            variable=ocr_var,
            progress_color="#0284C7",
            width=46,
        )

    add_action_card(
        p_int,
        "📷",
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
            font=("Segoe UI", 12, "bold"),
            justify="center",
            corner_radius=6,
        )

    add_action_card(
        p_int,
        "⚡",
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
        "🎯",
        "Độ tin cậy OCR tối thiểu",
        "Ngưỡng tin cậy nhận diện chữ (0.0 đến 1.0) để lọc bỏ ký tự nhiễu.",
        lambda box: build_ocr_conf_control(box).pack(side="right"),
    )

    ocr_status_badge = ctk.CTkLabel(
        p_int,
        text=f"Trạng thái thư viện: {'● RapidOCR sẵn sàng' if ocr.SERVICE.available else '○ RapidOCR chưa cài đặt'}",
        font=("Segoe UI", 11),
        text_color=("#10B981" if ocr.SERVICE.available else "#EF4444"),
        anchor="w",
    )
    ocr_status_badge.pack(fill="x", padx=16, pady=(6, 0))

    # ==================== PAGE 6: GLOSSARY ====================
    p_gloss = create_page(
        "glossary",
        "📖 Từ điển thuật ngữ (Glossary)",
        "Thiết lập các thuật ngữ bắt buộc dịch theo ý bạn (khớp chính xác ranh giới từ).",
    )

    tip_card = ctk.CTkFrame(
        p_gloss,
        corner_radius=8,
        fg_color=("#E0F2FE", "#1E293B"),
        border_width=1,
        border_color=("#BAE6FD", "#334155"),
    )
    tip_card.pack(fill="x", pady=(0, 10))
    ctk.CTkLabel(
        tip_card,
        text="💡 Mỗi dòng một quy tắc:  thuật_ngữ_nguồn = bản_dịch_bắt_buộc\nVí dụ:  AI = Trí tuệ nhân tạo\n           CTranslate2 = CTranslate2",
        font=("Consolas", 11),
        text_color=("#0369A1", "#38BDF8"),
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
