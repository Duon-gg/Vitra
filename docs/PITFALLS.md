# Vitra Pitfall Log

## Settings

| Symptom | Cause and fix | How to check |
| --- | --- | --- |
| Moving the pointer across Performance & RAM left duplicate labels, partial controls and bands of stale background. | The earlier hover optimization addressed lag, but the canvas background still left stale pixels. The full-row highlight still mapped and unmapped a native window behind the controls, and the user reported duplicate radio buttons again. Keep a narrow marker mapped in the empty gutter. On pointer crossings, change only its color. See `2e7dff3` and `c8c3fa7`. | Run `python -m scripts.check_settings_paint <output-directory>` on Windows. Move across rows in both directions. Compare the live pixels with a forced repaint. Queue rapid crossings before painting, then verify that entering a row changes only its gutter pixels. Exercise all six Settings pages, scrolling to controls below the fold. Compare against a completed Tk repaint so an unfinished reference frame cannot produce a false alarm. |

## Translation fidelity

| Symptom | Cause and fix | How to check |
| --- | --- | --- |
| A command lost its negation while keeping its placeholder. | Compare polarity for recognizable actions in aligned clauses. Allow equivalent wording such as “remember” for “do not forget”. Indirect semantic reversals can still pass. | Compare “Đừng gửi {name}” with “Send {name}”. Also check the correct “Remember your wallet” for “Đừng quên ví”. Check “Tôi không đồng ý với đề xuất này” against “This proposal has my full support”. Compare explicit first-person positions on simple targets. Include valid translations that reject a withdrawal, support a person while opposing their plan, or reorder contrasting clauses. |
| Gang Gang changed a deadline from `17:30` to `5:30` without a time of day. | The output lost the distinction between morning and afternoon. Normalize supported clock expressions, including noon, midnight and spoken half hours, before comparing the times on each line. Check the day period as well as the minutes. | Translate `Gửi cho Linh trước 17:30 nhé.` after a separate sentence. Accept `17:30` and `5:30 PM`. Flag a bare `5:30` without afternoon context. |
