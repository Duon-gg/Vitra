# Vitra Pitfall Log

## Settings

| Symptom | Cause and fix | How to check |
| --- | --- | --- |
| Moving the pointer across Performance & RAM left duplicate labels, partial controls and bands of stale background. | The earlier hover optimization addressed lag, but the canvas background still left stale pixels. The full-row highlight still mapped and unmapped a native window behind the controls, and the user reported duplicate radio buttons again. Keep a narrow marker mapped in the empty gutter. On pointer crossings, change only its color. See `2e7dff3` and `c8c3fa7`. | Run `python -m scripts.check_settings_paint <output-directory>` on Windows. Move across rows in both directions. Compare the live pixels with a forced repaint. Queue rapid crossings before painting, then verify that entering a row changes only its gutter pixels. Exercise all six Settings pages, scrolling to controls below the fold. Compare against a completed Tk repaint so an unfinished reference frame cannot produce a false alarm. |
