from __future__ import annotations

from unittest.mock import Mock

from utils import config, sound


def test_play_sound_respects_sound_enabled(monkeypatch) -> None:
    play_mock = Mock()
    monkeypatch.setattr(sound, "winsound", Mock(PlaySound=play_mock, SND_ALIAS=1, SND_ASYNC=2, SND_NODEFAULT=4))

    # Disabled
    config.config["sound_enabled"] = False
    assert sound.play_success_sound() is False
    play_mock.assert_not_called()

    # Enabled
    config.config["sound_enabled"] = True
    assert sound.play_success_sound() is True
    play_mock.assert_called_once()


def test_play_sound_handles_missing_winsound(monkeypatch) -> None:
    monkeypatch.setattr(sound, "winsound", None)
    config.config["sound_enabled"] = True
    assert sound.play_success_sound() is False
    assert sound.play_notify_sound() is False
