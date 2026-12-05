"""Vitra desktop application entry point."""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
import tkinter as tk
from collections.abc import Callable
from functools import partial

import keyboard
import win32api
from PIL import ImageGrab

from utils import config

config.load_config()
config.configure_runtime_environment()

from core import browser_bridge, clipboard, cloudflare, engine, ocr, uiautomation_reader  # noqa: E402
from ui import floating_hud, ocr_selector, settings, tray  # noqa: E402
from utils import sound  # noqa: E402
from utils.logging_setup import configure_logging  # noqa: E402

LOGGER = configure_logging()


class VitraApplication:
    def __init__(self) -> None:
        self.root: tk.Tk | None = None
        self._mutex_handle = 0
        self._translation_lock = threading.Lock()
        self._quitting = False

    def acquire_single_instance(self) -> bool:
        kernel32 = ctypes.windll.kernel32
        self._mutex_handle = int(kernel32.CreateMutexW(None, False, "Vitra_Translator_Mutex_Lock"))
        return kernel32.GetLastError() != 183

    def apply_hotkeys(self) -> None:
        keyboard.unhook_all()
        if not tray.is_enabled:
            return
        hotkey = str(config.config.get("hotkey", "f2")).strip().lower()
        ocr_hotkey = str(config.config.get("ocr_hotkey", "alt+f2")).strip().lower()
        try:
            keyboard.add_hotkey(hotkey, lambda: self.translate_action(None), suppress=True)
            if "+" not in hotkey:
                keyboard.add_hotkey(f"ctrl+{hotkey}", lambda: self.translate_action("vi_en"), suppress=True)
                keyboard.add_hotkey(f"shift+{hotkey}", lambda: self.translate_action("en_vi"), suppress=True)
        except Exception as exc:
            LOGGER.exception("Unable to register hotkey %s", hotkey)
            tray.notify("Vitra", f"Hotkey không hợp lệ: {exc}")

        if ocr_hotkey and config.config.get("ocr_enabled", True):
            try:
                keyboard.add_hotkey(ocr_hotkey, self.request_ocr, suppress=True)
            except Exception as exc:
                LOGGER.exception("Unable to register OCR hotkey %s: %s", ocr_hotkey, exc)

    def toggle_enable(self, _enabled: bool) -> None:
        self.apply_hotkeys()

    def on_engine_status_change(self) -> None:
        if self.root:
            try:
                self.root.after(0, tray.update_tray_state)
            except tk.TclError:
                pass

    def open_settings(self, *_args) -> None:
        root = self.root
        if root:
            root.after(0, lambda: settings.open_settings_window(root, self.settings_saved))

    def settings_saved(self) -> None:
        self.apply_hotkeys()
        browser_bridge.BRIDGE.stop()
        browser_bridge.BRIDGE.start()
        engine.SERVICE.unload()
        engine.preload_async()
        tray.update_tray_state()

    @staticmethod
    def _translate_preserving_whitespace(text: str, direction: str | None) -> str:
        leading, body, trailing = clipboard.smart_strip(text)
        translated = engine.translate_text(body, direction)
        return leading + translated.strip() + trailing

    @staticmethod
    def _show_result(source: str, translated: str, direction: str | None,
                     title: str = "Bản dịch Vitra", position: tuple[int, int] | None = None,
                     bounds: tuple[int, int, int, int] | None = None, *, ai_result: bool = False,
                     style: str | None = None) -> None:
        resolved = engine.SERVICE.resolve_direction(source.strip(), direction)
        translate = partial(cloudflare.translate, source.strip(), resolved)
        floating_hud.show_hud(
            translated, title, position, retry=None if ai_result else translate, bounds=bounds, ai_result=ai_result,
            style_retry=translate if resolved == engine.Direction.VI_EN else None,
            style=style if ai_result else None,
        )

    @staticmethod
    def _selected_target() -> tuple[str, Callable[[str], bool], tuple[int, int, int, int] | None] | None:
        try:
            browser = browser_bridge.BRIDGE.extract_selection()
            if browser is not None:
                uia = uiautomation_reader.extract_selected_text()
                bounds = uia.bounds if uia and uia.text.strip() == browser.text.strip() else None
                return browser.text, partial(browser_bridge.BRIDGE.apply_translation, browser), bounds
        except Exception:
            LOGGER.exception("Browser selection failed")

        try:
            uia = uiautomation_reader.extract_selected_text()
            if uia is not None:
                original = clipboard.ClipboardSelection(uia.text, clipboard.FocusContext.capture())

                def paste_uia(text: str) -> bool:
                    assert uia is not None
                    return (uiautomation_reader.selection_is_still_focused(uia)
                            and clipboard.paste_translation(original, text))

                return uia.text, paste_uia, uia.bounds
        except Exception:
            LOGGER.exception("UI Automation selection failed")

        selection = clipboard.acquire_selected_text()
        if selection is None:
            return None
        return selection.text, partial(clipboard.paste_translation, selection), None

    def _translation_pipeline(self, direction: str | None, cursor: tuple[int, int]) -> bool:
        target = self._selected_target()
        if target is None:
            return False
        source, replace_selection, bounds = target
        leading, body, trailing = clipboard.smart_strip(source)
        resolved = engine.SERVICE.resolve_direction(body, direction)
        style = config.config.get("vi_en_style", config.TRANSLATION_STYLES[0])
        translated, used_ai = cloudflare.translate_selection(body, resolved, style)
        result = leading + translated.strip() + trailing
        if translated.strip() != body and translated.strip():
            try:
                applied = replace_selection(result)
            except Exception:
                LOGGER.exception("Unable to apply translation")
                applied = False
            if not applied:
                clipboard.safe_copy(result)
        if used_ai:
            self._show_result(source, result, resolved, "Bản dịch AI · SEA-LION", cursor, bounds, ai_result=True, style=style)
        else:
            self._show_result(source, result, resolved, "Bản dịch offline · Argos", cursor, bounds)
        sound.play_success_sound()
        return True

    def translate_action(self, direction: str | None) -> None:
        if not tray.is_enabled or not self._translation_lock.acquire(blocking=False):
            return
        cursor = win32api.GetCursorPos()
        tray.set_translating_state(True)

        def worker() -> None:
            success = False
            try:
                success = self._translation_pipeline(direction, cursor)
            except Exception as exc:
                LOGGER.exception("Translation pipeline failed")
                tray.notify("Vitra", f"Lỗi dịch: {str(exc)[:90]}")
                return
            finally:
                tray.set_translating_state(False)
                self._translation_lock.release()
            if not success and config.config.get("ocr_enabled", True):
                self.request_ocr()

        threading.Thread(target=worker, name="vitra-translation", daemon=True).start()

    def request_ocr(self, *_args) -> None:
        root = self.root
        if not root or not config.config.get("ocr_enabled", True):
            tray.notify("Vitra OCR", "OCR đang tắt trong Settings")
            return
        root.after(0, lambda: ocr_selector.select_screen_region(root, self._run_ocr_region))

    def _run_ocr_region(self, bbox: tuple[int, int, int, int]) -> None:
        def worker() -> None:
            try:
                image = ImageGrab.grab(bbox=bbox, all_screens=True)
                result = ocr.SERVICE.extract(image)
                if result is None:
                    tray.notify("Vitra OCR", "Không nhận diện được văn bản trong vùng đã chọn")
                    return
                translated = self._translate_preserving_whitespace(result.text, None)
                clipboard.safe_copy(translated)
                sound.play_notify_sound()
                self._show_result(result.text, translated, None, "Bản dịch Vitra (OCR)", bounds=bbox)
            except Exception as exc:
                LOGGER.exception("OCR flow failed")
                tray.notify("Vitra OCR", f"Lỗi OCR: {str(exc)[:90]}")

        threading.Thread(target=worker, name="vitra-ocr", daemon=True).start()

    def quit(self, *_args) -> None:
        if self._quitting:
            return
        self._quitting = True
        LOGGER.info("Vitra is shutting down")
        try:
            keyboard.unhook_all()
            browser_bridge.BRIDGE.stop()
            engine.shutdown()
            ocr.SERVICE.unload()
            floating_hud.close_hud()
            if tray.tray_icon:
                tray.tray_icon.stop()
        finally:
            if self._mutex_handle:
                ctypes.windll.kernel32.CloseHandle(self._mutex_handle)
                self._mutex_handle = 0
            if self.root:
                try:
                    self.root.quit()
                    self.root.destroy()
                except tk.TclError:
                    pass

    def run(self) -> int:
        if not self.acquire_single_instance():
            return 0

        LOGGER.info("Starting Vitra")
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.iconbitmap(default=str(tray.ICON_PATH))
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        floating_hud.init_hud(self.root)
        engine.set_status_callback(self.on_engine_status_change)
        tray.run_tray(self.toggle_enable, self.open_settings, self.request_ocr, self.quit)
        browser_bridge.BRIDGE.start()
        self.apply_hotkeys()

        models_ok = engine.check_models_installed_on_disk()
        if config.config.get("model_installed") != models_ok:
            config.config["model_installed"] = models_ok
            config.save_config()
        if models_ok:
            engine.preload_async()
            tray.notify("Vitra", f"Sẵn sàng — nhấn {str(config.config['hotkey']).upper()} để dịch")
        else:
            self.root.after(500, self.open_settings)

        try:
            self.root.mainloop()
        finally:
            self.quit()
        return 0


def main() -> int:
    app = VitraApplication()
    return app.run()


def _log_unhandled(exc_type, exc_value, exc_traceback) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    logging.getLogger("vitra").critical(
        "Unhandled exception",
        exc_info=(exc_type, exc_value, exc_traceback),
    )


if __name__ == "__main__":
    sys.excepthook = _log_unhandled
    raise SystemExit(main())
