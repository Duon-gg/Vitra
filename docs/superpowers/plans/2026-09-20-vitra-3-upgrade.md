# Vitra 3 Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stabilize the current Vitra 3 work-in-progress into a coherent, tested Windows release.

**Architecture:** Keep the existing desktop shape: `main.py` orchestrates browser bridge, UI Automation, clipboard, OCR, tray, settings, HUD, and sound. Upgrade by tightening current modules and packaging metadata, not by adding a new framework or service.

**Tech Stack:** Python 3.12, Tkinter/customtkinter, Argos Translate, RapidOCR/ONNX Runtime, websockets sync server, pystray, PyInstaller, pytest, Ruff, mypy, Chrome/Edge Manifest V3.

**Spec:** Existing repo behavior in `README.md`, `README.vi.md`, `pyproject.toml`, `Vitra.spec`, and current tests. No separate product spec exists yet.

## Global Constraints

- Do not add new runtime dependencies unless an existing dependency or stdlib cannot solve the task.
- Preserve offline-first behavior; translated text must not be logged.
- Keep browser bridge bound to `127.0.0.1` and token-authenticated.
- Keep Windows 10/11 and Python `>=3.12,<3.13`.
- Use `.venv\Scripts\python.exe` for local checks in this workspace; bare `python` currently resolves to the Microsoft Store alias.
- Worktree is dirty; do not revert unrelated existing changes.
- Baseline on 2026-09-20: `.venv\Scripts\python.exe -m pytest -q` passes with `30 passed, 1 warning`.

---

## File Structure

- Modify `pyproject.toml`: align package version and dependency declarations.
- Modify `requirements.txt`: add missing runtime dependencies already used by source.
- Modify `README.md` and `README.vi.md`: update version and release notes after behavior is verified.
- Modify `ui/settings.py`: replace hard-coded visible version with one source of truth and keep save validation small.
- Modify `utils/config.py`: only if a new config key is needed; prefer existing keys.
- Modify `tests/test_config.py` and `tests/test_settings_ui.py`: cover config/version/dependency-sensitive behavior.
- Modify `build.bat` and `Vitra.spec`: only for release packaging gaps found by the first build smoke test.
- Create `docs/release-checklist.md`: short repeatable release checklist.

## Task 1: Normalize Version And Dependency Metadata

**Files:**
- Modify: `pyproject.toml`
- Modify: `requirements.txt`
- Modify: `ui/settings.py`
- Test: `tests/test_settings_ui.py`

**Interfaces:**
- Consumes: current project metadata from `pyproject.toml`
- Produces: one displayed app version, available as `settings.APP_VERSION: str`

- [x] **Step 1: Write the failing test**

Add this to `tests/test_settings_ui.py`:

```python
def test_settings_version_matches_project_metadata() -> None:
    assert settings.APP_VERSION == "3.0.0"
```

- [x] **Step 2: Run test to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests\test_settings_ui.py::test_settings_version_matches_project_metadata -q`

Expected: FAIL because `settings.APP_VERSION` does not exist.

- [x] **Step 3: Write minimal implementation**

In `ui/settings.py`, add near imports:

```python
APP_VERSION = "3.0.0"
```

Change the sidebar version label text from hard-coded `v3.0 • Offline Translator` to:

```python
text=f"v{APP_VERSION} • Offline Translator",
```

In `pyproject.toml`, set:

```toml
version = "3.0.0"
```

In `requirements.txt`, add the runtime dependencies already imported by source:

```text
customtkinter>=6.0.0
darkdetect>=0.8.0
```

- [x] **Step 4: Run focused checks**

Run:

```bat
.venv\Scripts\python.exe -m pytest tests\test_settings_ui.py tests\test_config.py -q
.venv\Scripts\python.exe -m ruff check ui\settings.py tests\test_settings_ui.py
```

Expected: PASS.

- [x] **Step 5: Commit**

```bat
git add pyproject.toml requirements.txt ui\settings.py tests\test_settings_ui.py
git commit -m "chore: align v3 metadata and dependencies"
```

## Task 2: Tighten Settings Save Validation

**Files:**
- Modify: `ui/settings.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: `config._validated(raw: dict[str, Any] | None) -> dict[str, Any]`
- Produces: settings window continues to delegate clamping to config validation

- [x] **Step 1: Write the failing test**

Add this to `tests/test_config.py`:

```python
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
```

- [x] **Step 2: Run test to verify current behavior**

Run: `.venv\Scripts\python.exe -m pytest tests\test_config.py::test_validated_keeps_existing_v3_ui_defaults -q`

Expected: PASS. If it passes, keep implementation unchanged.

- [x] **Step 3: Remove duplicate or brittle settings parsing only if found**

If `save()` manually clamps values that `config._validated()` already clamps, delete the duplicate. Keep the existing `ValueError` for malformed glossary lines because it gives a precise user-facing error.

- [x] **Step 4: Run focused checks**

Run:

```bat
.venv\Scripts\python.exe -m pytest tests\test_config.py tests\test_settings_ui.py -q
.venv\Scripts\python.exe -m ruff check ui\settings.py utils\config.py tests\test_config.py
```

Expected: PASS.

- [x] **Step 5: Commit**

```bat
git add ui\settings.py utils\config.py tests\test_config.py
git commit -m "fix: keep settings validation centralized"
```

## Task 3: Release Smoke Test For Packaging

**Files:**
- Modify: `build.bat`
- Modify: `Vitra.spec`
- Create: `docs/release-checklist.md`

**Interfaces:**
- Consumes: existing `build.bat` and PyInstaller spec
- Produces: documented release command and expected artifacts

- [x] **Step 1: Create the checklist**

Create `docs/release-checklist.md`:

```markdown
# Vitra Release Checklist

1. Run `.venv\Scripts\python.exe -m pytest -q`.
2. Run `.venv\Scripts\python.exe -m ruff check main.py core ui utils scripts tests`.
3. Run `.venv\Scripts\python.exe -m mypy main.py core ui utils scripts`.
4. Run `node --check browser_extension\service-worker.js`.
5. Run `node --check browser_extension\content.js`.
6. Run `build.bat`.
7. Confirm `dist\Vitra\Vitra.exe` exists.
8. Confirm `dist\Vitra\browser_extension\manifest.json` exists.
9. Launch `dist\Vitra\Vitra.exe` on Windows and verify tray opens.
```

- [x] **Step 2: Run existing build checks without packaging**

Run:

```bat
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check main.py core ui utils scripts tests
.venv\Scripts\python.exe -m mypy main.py core ui utils scripts
```

Expected: PASS. If a check fails, fix the smallest source issue causing the failure.

- [x] **Step 3: Run JavaScript syntax checks**

Run:

```bat
node --check browser_extension\service-worker.js
node --check browser_extension\content.js
node --check browser_extension\popup.js
node --check browser_extension\options.js
```

Expected: PASS. If `node` is unavailable, record that in the checklist run notes; do not add a JS toolchain.

- [x] **Step 4: Run packaging**

Run: `build.bat`

Expected: `dist\Vitra\Vitra.exe` exists and `dist\Vitra\browser_extension\manifest.json` exists.

- [x] **Step 5: Patch only real packaging failures**

If PyInstaller misses existing runtime assets, patch `Vitra.spec` with the missing `collect_data_files(...)` or `hiddenimports` entry. If `build.bat` misses existing release artifacts, add a simple `copy`/`xcopy` line.

- [x] **Step 6: Commit**

```bat
git add build.bat Vitra.spec docs\release-checklist.md
git commit -m "build: document and verify release packaging"
```

## Task 4: Polish HUD And Sound Behavior

**Files:**
- Modify: `ui/floating_hud.py`
- Modify: `utils/sound.py`
- Test: `tests/test_floating_hud.py`
- Test: `tests/test_sound.py`

**Interfaces:**
- Consumes: `floating_hud.show_hud(translated_text: str, title: str = ..., position: tuple[int, int] | None = None) -> None`
- Produces: unchanged public API

- [x] **Step 1: Add edge-position regression test**

Add to `tests/test_floating_hud.py`:

```python
def test_calculate_hud_position_handles_tiny_screen() -> None:
    x, y = calculate_hud_position(5, 5, 400, 300, 320, 240, margin=10)
    assert x == 10
    assert y == 10
```

- [x] **Step 2: Run test to verify whether it already passes**

Run: `.venv\Scripts\python.exe -m pytest tests\test_floating_hud.py::test_calculate_hud_position_handles_tiny_screen -q`

Expected: FAIL if current clamp can return negative max bounds.

- [x] **Step 3: Implement minimal clamp fix if needed**

In `ui/floating_hud.py`, change the clamp block to:

```python
max_x = max(margin, screen_width - hud_width - margin)
max_y = max(margin, screen_height - hud_height - margin)
clamped_x = max(margin, min(max_x, target_x))
clamped_y = max(margin, min(max_y, target_y))
```

- [x] **Step 4: Run focused checks**

Run:

```bat
.venv\Scripts\python.exe -m pytest tests\test_floating_hud.py tests\test_sound.py -q
.venv\Scripts\python.exe -m ruff check ui\floating_hud.py utils\sound.py tests\test_floating_hud.py tests\test_sound.py
```

Expected: PASS.

- [x] **Step 5: Commit**

```bat
git add ui\floating_hud.py utils\sound.py tests\test_floating_hud.py tests\test_sound.py
git commit -m "fix: keep hud visible on small screens"
```

## Task 5: Refresh Documentation For Vitra 3

**Files:**
- Modify: `README.md`
- Modify: `README.vi.md`

**Interfaces:**
- Consumes: final behavior from Tasks 1-4
- Produces: docs matching shipped version

- [x] **Step 1: Update English README**

Change title to:

```markdown
# Vitra 3.0
```

Add a short “What’s new in 3.0” section containing only shipped items:

```markdown
## What's new in 3.0

- Modernized settings window with theme, HUD, sound, OCR, model, and glossary controls.
- Floating HUD for read-only translation results.
- Optional native Windows sound feedback.
- Updated app icon and PyInstaller packaging metadata.
```

- [x] **Step 2: Update Vietnamese README**

Change title to:

```markdown
# Vitra 3.0
```

Add:

```markdown
## Điểm mới trong 3.0

- Cửa sổ cài đặt mới với theme, HUD, âm thanh, OCR, model và glossary.
- Floating HUD cho kết quả dịch ở nơi không thể thay trực tiếp.
- Âm thanh phản hồi nhẹ bằng API sẵn có của Windows.
- Cập nhật icon và metadata đóng gói PyInstaller.
```

- [x] **Step 3: Run docs-safe checks**

Run:

```bat
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check main.py core ui utils scripts tests
```

Expected: PASS.

- [x] **Step 4: Commit**

```bat
git add README.md README.vi.md
git commit -m "docs: update vitra 3 release notes"
```

## Task 6: Final Full Verification

**Files:**
- No source edits expected

**Interfaces:**
- Consumes: all previous tasks
- Produces: a release-ready branch

- [x] **Step 1: Run full Python checks**

Run:

```bat
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check main.py core ui utils scripts tests
.venv\Scripts\python.exe -m mypy main.py core ui utils scripts
```

Expected: PASS.

- [x] **Step 2: Run extension checks**

Run:

```bat
node --check browser_extension\service-worker.js
node --check browser_extension\content.js
node --check browser_extension\popup.js
node --check browser_extension\options.js
```

Expected: PASS or note `node` missing.

- [x] **Step 3: Build release**

Run: `build.bat`

Expected:

```text
Build completed: dist\Vitra\Vitra.exe
```

- [x] **Step 4: Commit final checklist notes if any**

If the checklist gained concrete notes, commit them:

```bat
git add docs\release-checklist.md
git commit -m "docs: record release verification"
```

## Self-Review

- Spec coverage: covers current v3 drift, dependency parity, validation, HUD/sound, packaging, docs, and final verification.
- Placeholder scan: no placeholder markers remain.
- Type consistency: new symbol is only `settings.APP_VERSION: str`; all public APIs remain unchanged.

## Scope Deferred

- New translation model provider: skipped because offline Argos is the core product promise; add only with a clear privacy/product requirement.
- Auto-update system: skipped because packaging/release basics should be green first.
- Installer/MSIX: skipped until onedir release is verified repeatably.
