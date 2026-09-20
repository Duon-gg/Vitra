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
