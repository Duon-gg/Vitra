<p align="center">
  <img src="assets/github-banner.png" alt="Vitra 3.0 Banner" width="100%">
</p>

# Vitra 3.0

[![CI](https://github.com/Duon-gg/Vitra/actions/workflows/ci.yml/badge.svg)](https://github.com/Duon-gg/Vitra/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/release/python-3120/)
[![Platform Windows](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6.svg)](https://www.microsoft.com/windows)
[![License MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**English | [Tiếng Việt](README.vi.md)**

A Vietnamese ↔ English Windows translator. Select text, press a hotkey, and Vitra translates it in place when the target can be edited; otherwise it silently copies the translation to the clipboard.

## AI translation with offline fallback

F2 sends the selected text and matching glossary terms to Cloudflare. To enable SEA-LION v4 27B, create a token using the [Cloudflare Workers AI setup guide](https://developers.cloudflare.com/workers-ai/get-started/rest-api/). Enter the account ID and API token under **Cài đặt → Browser & OCR** and save. Vitra stores the credentials in Windows Credential Manager under `Vitra/CloudflareWorkersAI`.

F2 uses SEA-LION by default and falls back to local Argos models on connection failure or timeout. Each new selection tries SEA-LION again. The HUD shows the translation provider and the remaining daily allowance for AI results. The dedicated OCR shortcut remains offline with optional AI retranslation.

## What's new in 3.0

- Modernized settings window with theme, HUD, sound, OCR, model, and glossary controls.
- Floating HUD for read-only translation results.
- Optional native Windows sound feedback.
- Updated app icon and PyInstaller packaging metadata.

## Highlights

- Extraction pipeline: **Browser DOM → UI Automation → Clipboard → OCR**.
- No placeholder/Backspace workflow; content changes only after translation succeeds.
- Foreground-window and focused-control guards prevent pasting into the wrong app; fallback results are copied to the clipboard without a result popup.
- Thread-safe Argos engine with background preload, automatic unload, CPU/CUDA and INT8 options.
- Improved accentless Vietnamese detection and optional common-word diacritic restoration.
- User glossary plus protection for URLs, email, code, and placeholders.
- Manifest V3 Chrome/Edge extension for popup windows, frames, and anti-copy pages.
- RapidOCR/ONNX Runtime screen-region translation.
- LocalAppData config, rotating logs, automated tests, linting, typing, CI, and PyInstaller packaging.

## Source installation

```bat
git clone https://github.com/Duon-gg/Vitra.git
cd Vitra
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

Install both Argos VI↔EN models from the Settings window on first launch.

## Hotkeys

- `F2`: automatic direction.
- `Ctrl+F2`: force Vietnamese → English.
- `Shift+F2`: force English → Vietnamese.
- Tray → **Translate screen region (OCR)** for images, canvas, and scanned PDFs. OCR results are copied to the clipboard.

The base hotkey is configurable.

## Browser extension

1. Open `chrome://extensions` or `edge://extensions`.
2. Enable Developer mode.
3. Load the `browser_extension` directory as an unpacked extension.
4. Copy the bridge token and port from Vitra Settings into the extension Options page.
5. Enable **Allow access to file URLs** to test `test_anti_copy.html`.

The extension runs at `document_start` in matching frames and connects only to an authenticated WebSocket bound to `127.0.0.1`.

## Quality checks

```bat
python -m pytest -q
python -m ruff check main.py core ui utils scripts tests
python -m mypy main.py core ui utils scripts
```

Real-browser anti-copy E2E test:

```bat
python -m playwright install chromium
python scripts\test_anti_copy_browser.py
```

## Build

```bat
build.bat
build.bat --offline
```

The default build produces `dist\Vitra\`, including the extension and runtime dependency license texts; `--offline` also copies installed translation models.

## Data and limitations

- Argos and RapidOCR run locally; translated text isn't written to logs.
- Configuration and logs live under `%LOCALAPPDATA%\Vitra`.
- Translation quality is limited by the installed Argos models.
- When in-place replacement is unsafe or unsupported, Vitra copies the translation to the clipboard instead of showing a result window.
- Browser privileged pages, separate profiles, unsupported WebViews, DRM, and canvas may require OCR or may remain inaccessible.
- The tool processes content the user is already authorized to view; it doesn't bypass authentication, encryption, or DRM.

## License

Vitra's own source is MIT. The runtime dependency set includes MiniSBD under AGPL-3.0, so review distribution obligations before publishing a bundled binary. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for details and OPUS-MT model attribution.
