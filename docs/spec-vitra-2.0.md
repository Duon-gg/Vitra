# Spec dự án Vitra 2.0 — Công cụ dịch Việt ↔ Anh offline cho Windows

> Phạm vi: toàn bộ dự án hiện tại. Ngôn ngữ: tiếng Việt. Nguồn tổng hợp từ `README.md`, `README.vi.md`, `main.py`, `core/`, `ui/`, `utils/`, `browser_extension/`, `config.example.json`, `pyproject.toml`.

## Problem Statement

Người dùng Việt Nam làm việc với tài liệu, web, app song ngữ Việt ↔ Anh trên Windows gặp các vấn đề sau, từ góc nhìn người dùng:

1. Đang đọc/soạn văn bản, muốn dịch nhanh đoạn bôi đen mà không phải mở Google Translate, copy qua lại, làm gián đoạn mạch làm việc.
2. Nhiều website chặn bôi đen / copy / chuột phải / phím tắt, popup, iframe khiến cách copy thủ công thất bại.
3. Nhiều nội dung nằm trong ảnh, canvas, PDF scan, ứng dụng không cho copy text thông thường.
4. Muốn dịch offline vì lý do riêng tư, tốc độ, không phụ thuộc mạng, nhưng các model offline thường nặng, nạp chậm, tốn RAM.
5. Sợ công cụ dịch tự động thay sai chỗ: paste nhầm sang cửa sổ khác khi vừa chuyển app, ghi đè clipboard đang dùng, hoặc để lại ký tự rác `...` khi dịch lỗi.
6. Tiếng Việt không dấu, thuật ngữ chuyên ngành, URL / email / code / placeholder dễ bị dịch sai nếu không được bảo vệ.
7. Muốn thao tác hoàn toàn bằng bàn phím: một hotkey nhớ được, ép chiều khi cần, dịch vùng màn hình khi cần.

## Solution

Vitra 2.0 là app Windows chạy thường trú (tray), offline-first:

- Bôi đen nội dung → nhấn hotkey → Vitra tự lấy text qua pipeline **Browser DOM → UI Automation → Clipboard → OCR**, tự nhận diện chiều dịch, dịch bằng Argos cục bộ, rồi:
  - Thay trực tiếp tại chỗ nếu ô đích sửa được và focus vẫn an toàn, hoặc
  - Copy âm thầm vào clipboard + hiện cửa sổ nổi Floating HUD nếu thay trực tiếp không an toàn.
- Hotkey mặc định:
  - `F2`: tự động nhận diện chiều.
  - `Ctrl+F2`: ép Việt → Anh.
  - `Shift+F2`: ép Anh → Việt.
  - `Alt+F2`: chụp nhanh vùng màn hình để OCR + dịch.
- Extension Manifest V3 cho Chrome/Edge xử lý trang anti-copy, popup, iframe, giao tiếp với app desktop qua WebSocket bridge xác thực, chỉ bind `127.0.0.1`.
- OCR offline bằng RapidOCR/ONNX Runtime cho ảnh, canvas, PDF scan, kèm giao diện chọn vùng màn hình.
- Engine thread-safe, preload nền, 3 chế độ hiệu năng (giữ RAM / cân bằng / tiết kiệm RAM), tùy chọn CPU/CUDA/INT8.
- Glossary người dùng + bảo vệ URL, email, code inline, placeholder `{name}`, `{{value}}`, `%s`.
- Phục hồi dấu cho từ phổ biến tiếng Việt không dấu (tùy chọn).
- Config/log trong `%LOCALAPPDATA%\Vitra`, single-instance, âm thanh phản hồi, Settings đầy đủ, build PyInstaller onedir, kiểm thử tự động.

## User Stories

1. Là người đọc tài liệu tiếng Anh, tôi muốn bôi đen đoạn text và nhấn `F2` để nhận bản dịch tiếng Việt ngay tại chỗ, nhằm không gián đoạn mạch đọc.
2. Là người soạn email tiếng Anh, tôi muốn bôi đen câu tiếng Việt và nhấn `Ctrl+F2` để ép dịch Việt → Anh, nhằm kiểm soát chắc chắn chiều dịch.
3. Là người đọc web tiếng Việt, tôi muốn nhấn `Shift+F2` để ép dịch Anh → Việt khi auto-detect mơ hồ, nhằm tránh dịch ngược.
4. Là người dùng trang anti-copy, tôi muốn Vitra tự lấy text qua extension trình duyệt mà không cần copy thủ công, nhằm dịch được nội dung bị chặn bôi đen/chuột phải.
5. Là người dùng popup/iframe, tôi muốn extension vẫn bắt được selection trong frame con, nhằm dịch nội dung nhúng.
6. Là người dùng app desktop (Word, Excel, PDF reader, IDE), tôi muốn Vitra lấy selection qua UI Automation TextPattern khi clipboard không khả dụng, nhằm dịch trong app native.
7. Là người dùng clipboard truyền thống, tôi muốn fallback Ctrl+C an toàn khi Browser và UIA đều thất bại, nhằm luôn dịch được bằng cách cổ điển.
8. Là người xem ảnh/canvas/PDF scan, tôi muốn nhấn `Alt+F2`, kéo chọn vùng màn hình và nhận bản dịch OCR, nhằm dịch nội dung không phải text.
9. Là người dùng đa nhiệm, tôi muốn Vitra kiểm tra foreground-window và focused-control trước khi paste, nhằm không bao giờ paste nhầm sang app khác.
10. Là người dùng clipboard nặng, tôi muốn Vitra giữ nhiều format clipboard và không ghi đè clipboard mới của tôi, nhằm không mất dữ liệu copy.
11. Là người dùng, tôi muốn không bao giờ thấy placeholder `...` rồi Backspace, nội dung chỉ thay đổi sau khi dịch thành công, nhằm tránh rác văn bản.
12. Là người dùng tài liệu chỉ đọc, tôi muốn nhận Floating HUD + clipboard thay vì bị thay text bừa, nhằm đọc bản dịch an toàn.
13. Là người viết tiếng Việt không dấu, tôi muốn Vitra nhận diện tốt text không dấu và phục hồi dấu từ phổ biến, nhằm dịch chính xác hơn.
14. Là biên dịch viên, tôi muốn định nghĩa glossary `thuật ngữ = bản dịch`, nhằm giữ nhất quán thuật ngữ chuyên ngành.
15. Là lập trình viên, tôi muốn URL, email, code inline, placeholder được giữ nguyên khi dịch, nhằm không hỏng link/code/mẫu câu.
16. Là người dùng laptop yếu, tôi muốn chế độ Tiết kiệm RAM chỉ nạp model khi cần, nhằm không tốn ~500MB thường trực.
17. Là người dùng máy mạnh, tôi muốn chế độ Hiệu năng giữ model trong RAM, nhằm dịch tức thì.
18. Là người dùng cân bằng, tôi muốn chế độ Cân bằng preload nền và auto-unload sau N phút, nhằm vừa nhanh vừa nhẹ.
19. Là chủ máy NVIDIA, tôi muốn thử `device=cuda` và `compute_type=int8`, nhằm tăng tốc nếu tương thích.
20. Là người dùng mới, tôi muốn lần đầu mở app mà thiếu model thì Settings tự mở và hướng dẫn tải đủ model VI↔EN, nhằm không kẹt ở trạng thái không dịch được.
21. Là người dùng, tôi muốn nghe tiếng `ting` tinh tế khi dịch xong, nhằm biết hoàn tất mà không cần nhìn.
22. Là người dùng tray, tôi muốn bật/tắt nhanh, mở Settings, gọi OCR vùng, thoát app từ menu chuột phải, nhằm điều khiển không cần hotkey.
23. Là người dùng, tôi muốn đổi hotkey gốc và hotkey OCR trong Settings, nhằm tránh xung đột với app khác.
24. Là người dùng extension, tôi muốn nhập bridge token/port từ Settings desktop vào trang Options extension một lần là chạy, nhằm kết nối an toàn, đơn giản.
25. Là người dùng quan tâm riêng tư, tôi muốn mọi dịch thuật chạy cục bộ, log không ghi nội dung dịch, bridge chỉ nghe `127.0.0.1`, nhằm yên tâm dữ liệu không ra ngoài.
26. Là người dùng file URL, tôi muốn được hướng dẫn bật `Allow access to file URLs` để test trang anti-copy cục bộ, nhằm kiểm chứng extension.
27. Là người quản trị máy, tôi muốn config/log nằm chuẩn ở `%LOCALAPPDATA%\Vitra`, ghi atomic và xoay vòng log, nhằm dễ backup và chẩn đoán.
28. Là người dùng nâng cấp, tôi muốn config cũ cạnh app được tự migrate, nhằm không mất cài đặt.
29. Là người dùng kỹ tính, tôi muốn tinh chỉnh timeout bridge, restore delay, clipboard timeout, ngưỡng confidence OCR trong Settings, nhằm hợp máy yếu/mạnh.
30. Là người đóng gói, tôi muốn `build.bat` và `build.bat --offline` cho ra thư mục chạy được kèm extension và license, nhằm phân phối dễ.

## Implementation Decisions

- Kiến trúc tổng: app desktop Python thường trú, luồng chính Tk (ẩn) + tray + hotkey listener + worker thread dịch + bridge WebSocket nền + engine Argos + OCR service. Single-instance bằng mutex hệ thống, thoát sạch hotkey/bridge/engine/HUD/tray.
- Pipeline lấy text theo thứ tự ưu tiên, dừng ở bước đầu thành công:
  1. Browser DOM qua bridge: app hỏi extension selection đang có, extension trả text + trạng thái editable + định danh tab/frame. Áp dụng dịch ngược vào DOM nếu editable và an toàn, ngược lại copy + HUD.
  2. UI Automation: đọc selection qua TextPattern, chụp focus-context trước khi suy luận model (vì dịch lạnh mất vài giây), sau dịch kiểm tra lại focus rồi mới paste.
  3. Clipboard transaction: mô phỏng Ctrl+C, dịch, kiểm tra thay đổi rồi Ctrl+V, có snapshot/restore nhiều format, guard cửa sổ/control.
  4. OCR vùng màn hình: chỉ kích hoạt tường minh (hotkey OCR, menu tray, hoặc fallback khi pipeline text thất bại và OCR đang bật).
- Nguyên tắc an toàn thay thế: không placeholder, không ghi trước. Chỉ paste khi foreground-window + focused-control trùng snapshot và nội dung dịch khác text gốc. Sai điều kiện → copy âm thầm + HUD, không popup lỗi ồn ào.
- Engine dịch: wrapper thread-safe quanh Argos Translate, lazy-load theo chiều, preload bất đồng bộ khi khởi động, unload theo chế độ hiệu năng và hẹn giờ. Máy trạng thái gồm unloaded/loading/ready/translating/installing/error, callback trạng thái cập nhật tray. Tự nhận diện chiều bằng heuristic dấu tiếng Việt + từ phổ biến + tỷ lệ ký tự, cho phép ép chiều qua hotkey.
- Tiền/xử lý ngôn ngữ: chuẩn hóa whitespace giữ đầu/cuối, tách câu, bảo vệ glossary/URL/email/code/placeholder bằng đặt chỗ rồi khôi phục sau dịch, tùy chọn chuẩn hóa tiếng Việt không dấu và phục hồi dấu từ phổ biến.
- Browser bridge: WebSocket server localhost, xác thực token + kiểm Origin extension, hàng đợi yêu cầu theo cặp request-id, timeout trích xuất cấu hình được, start/stop theo Settings. Extension chạy `document_start`, bao phủ popup không toolbar và iframe hợp lệ, từ chối kết nối ngoài `127.0.0.1`.
- UI Automation reader: dùng TextPattern khi có, trả selection kèm handle focus để đối chiếu sau dịch, tôn trọng cờ bật/tắt trong config.
- Clipboard an toàn: snapshot nhiều format dữ liệu phổ biến, dùng native handle khi có pywin32, tránh restore khi phát hiện clipboard đã bị người dùng thay đổi trong lúc dịch, timeout chờ clipboard cấu hình được.
- OCR: RapidOCR/ONNX Runtime chạy cục bộ, service lazy-load, ngưỡng confidence tối thiểu lọc dòng rác, chọn vùng bằng overlay toàn màn hình, kết quả OCR → dịch → copy + HUD tại vị trí gần bbox, không tự thay text gốc vì vị trí đích không xác định.
- UI: Floating HUD cửa sổ nổi luôn trên cùng, tự ẩn, hiển thị tiêu đề nguồn (Trình duyệt / Vitra / Vitra OCR); Settings (CustomTkinter) gồm các tab phím tắt, HUD, âm thanh, hiệu năng, model, bridge, OCR, glossary; Tray hiển thị trạng thái enabled/translating/engine, menu bật/tắt, Settings, OCR, Thoát; Âm thanh hệ thống tinh tế có thể tắt.
- Config: JSON trong LocalAppData, ghi atomic, migrate từ vị trí cũ cạnh app, khóa chính gồm hotkey, direction, performance_mode, auto_unload_minutes, restore_delay_seconds, clipboard_timeout_seconds, compute_type/device, bridge enabled/port/token/timeout, uiautomation_enabled, ocr_enabled/min_confidence, normalize_accentless_vietnamese, glossary map. Token sinh tự động lần đầu.
- Logging: rotating log, mức hợp lý, tuyệt đối không ghi nội dung dịch, log lỗi pipeline (browser/uia/clipboard/ocr) kèm stack khi cần, hook unhandled exception về logger.
- Đóng gói: PyInstaller onedir để giảm khởi động và giữ thư mục extension load trực tiếp; build chạy `pip check`, Ruff, mypy, pytest trước đóng gói, sau đó chép extension + license/notice runtime; biến thể `--offline` copy sẵn model Argos (~154MB hai chiều).
- Phụ thuộc runtime chính: Argos Translate + CTranslate2, keyboard, pyperclip, pywin32, uiautomation, websockets, rapidocr-onnxruntime, Pillow, pystray, customtkinter, darkdetect. Python 3.12, Windows 10/11.

## Testing Decisions

- Triết lý test: chỉ kiểm hành vi ngoài, không kiểm chi tiết cài đặt. Dịch thật chỉ assert tính chất (không rỗng, giữ placeholder/URL, chiều đúng) thay vì khớp từng chữ vì phụ thuộc model OPUS-MT.
- Vùng cần test:
  - Engine: detect chiều có/không dấu, glossary, bảo vệ URL/email/code/placeholder, thread-safety, load/unload/preload, trạng thái thiếu model.
  - Clipboard: strip thông minh, snapshot/restore nhiều format, không restore khi clipboard đổi, guard focus, timeout.
  - Bridge: xác thực token, từ chối Origin lạ, extract/apply round-trip, timeout, start/stop theo config, manifest extension hợp lệ.
  - UIA: trích selection, kiểm focus còn giữ sau suy luận lâu.
  - OCR: ngưỡng confidence, ảnh trống trả None, pipeline OCR→dịch→copy+HUD.
  - HUD/Settings/Tray/Sound: hiển thị/ẩn, lưu config, đổi hotkey, trạng thái engine, phát âm thanh không crash khi thiếu thiết bị.
  - Tích hợp anti-copy: trang test chặn copy/paste/cut/chuột phải/kéo thả/phím tắt + popup, chạy Chromium thật qua Playwright, đi qua extension → bridge → model thật.
- Prior art trong repo: `tests/` đã có các suite cho bridge, clipboard, config, engine, manifest, HUD, logging, OCR, settings UI, sound, accuracy; script `scripts/test_anti_copy_browser.py` cho E2E trình duyệt thật; `test_anti_copy.html` làm fixture.
- Cổng chất lượng: `pytest -q`, `ruff check`, `mypy`, `node --check` cho service-worker/content, và E2E Playwright trước khi release/build.

## Out of Scope

- Không hỗ trợ macOS/Linux; không phải app mobile hay web service.
- Không vượt đăng nhập, mã hóa, DRM, trang đặc quyền trình duyệt, profile khác, WebView không cài extension, canvas/DRM thuần hình ảnh ngoài khả năng OCR nhìn thấy.
- Không đảm bảo chất lượng dịch vượt quá model Argos/OPUS-MT đã cài; không sửa lỗi model bằng luật ngôn ngữ phức tạp ngoài glossary + phục hồi dấu cơ bản.
- Không lưu lịch sử dịch, không đồng bộ cloud, không thu thập nội dung người dùng.
- Không tự thay text cho kết quả OCR ở vị trí không xác định; chỉ copy + HUD.
- Không cam kết snapshot hoàn hảo mọi format clipboard native hiếm dùng handle đặc thù.
- Phân phối binary phải tự rà soát nghĩa vụ AGPL-3.0 do MiniSBD trong dependency runtime (xem THIRD_PARTY_NOTICES).

## Further Notes

- Model dịch ~154MB hai chiều, RAM ~500MB khi nạp cả hai; OCR và runtime Python làm bundle lớn hơn đáng kể.
- Hiệu năng mặc định `compute_type=auto`, `device=cpu`; thử `int8`/`cuda` cần benchmark trên máy đích trước khi đặt mặc định.
- Hotkey gốc cấu hình được; nếu hotkey chính đã là tổ hợp, hai hotkey ép chiều không tự đăng ký — cần đặt tường minh.
- Extension cần quyền đọc trang để lấy DOM; có thể tắt hoàn toàn bridge trong Settings desktop hoặc Options extension.
- Công cụ chỉ xử lý nội dung người dùng đã có quyền xem.
- Mã nguồn riêng của Vitra là MIT; attribution model OPUS-MT/CC BY 4.0 và notice dependency xem THIRD_PARTY_NOTICES.
