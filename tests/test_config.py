from __future__ import annotations

import json

from utils import config


def test_validation_clamps_and_generates_token() -> None:
    result = config._validated(
        {
            "direction": "invalid",
            "auto_unload_minutes": -10,
            "restore_delay_seconds": -4,
            "browser_bridge_port": 99999,
            "browser_bridge_token": "short",
            "glossary": {" hotkey ": " phím tắt ", "": "ignored"},
            "ocr_hotkey": "  ALT+F3  ",
            "sound_enabled": "true",
            "floating_hud_enabled": 1,
            "floating_hud_timeout_seconds": 999,
        }
    )
    assert result["direction"] == "auto"
    assert result["auto_unload_minutes"] == 1
    assert result["restore_delay_seconds"] == 0.05
    assert result["browser_bridge_port"] == 65535
    assert len(result["browser_bridge_token"]) >= 24
    assert result["glossary"] == {"hotkey": "phím tắt"}
    assert result["ocr_hotkey"] == "alt+f3"
    assert result["sound_enabled"] is True
    assert result["floating_hud_enabled"] is True
    assert result["floating_hud_timeout_seconds"] == 30.0
    assert result["theme"] == "light"


def test_atomic_save_and_reload(tmp_path, monkeypatch) -> None:
    config_file = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_FILE", config_file)
    monkeypatch.setattr(config, "LEGACY_CONFIG_FILE", tmp_path / "legacy.json")
    config.config = config._validated({"hotkey": "ctrl+alt+t", "direction": "vi_en"})
    config.save_config()

    parsed = json.loads(config_file.read_text(encoding="utf-8"))
    assert parsed["hotkey"] == "ctrl+alt+t"
    config.config = {}
    assert config.load_config()["direction"] == "vi_en"


def test_validated_keeps_existing_v3_ui_defaults() -> None:
    result = config._validated(
        {
            "theme": "dark",
            "sound_enabled": True,
            "floating_hud_enabled": True,
            "floating_hud_timeout_seconds": 6,
            "ocr_hotkey": "ALT+F2",
        }
    )
    assert result["theme"] == "dark"
    assert result["sound_enabled"] is True
    assert result["floating_hud_enabled"] is True
    assert result["floating_hud_timeout_seconds"] == 6.0
    assert result["ocr_hotkey"] == "alt+f2"
