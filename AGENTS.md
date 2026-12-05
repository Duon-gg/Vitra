# Vitra workspace instructions

Before changing a component, check its entries in [the Vitra Pitfall Log](docs/PITFALLS.md). When fixing a recurring bug, update the relevant entry with the cause, fix and regression check.

After updating Vitra, run the relevant checks, restart the local app from this checkout, and verify the new instance is running. Preserve focus and use the app's normal shutdown path.

## Quy ước UI/UX cho Vitra

### Nguồn thiết kế trong dự án

- Sáu trang Cài đặt Windows dùng chung create_page, settings_group, add_action_card và vùng cuộn trong ui/settings.py. Nội dung tối đa 900 px logic, tiêu đề HEADING 24, nhãn BODY 14, mô tả BODY 12. Dùng GENERAL_CARD và GENERAL_LINE cho nhóm bo 6 và đường phân cách hàng 1 px. Khi rê chuột qua hàng, chỉ đổi màu vạch 3 px trong lề trái để tránh vẽ lại các control. Nút chính dùng #005BD3, hover #004EB8. Thanh cuộn mảnh không mũi tên theo theme. Công tắc sáng dùng núm trắng trên nền #005BD3 khi bật, núm và viền #64748B trên nền hàng khi tắt. Theme tối dùng thanh xanh #4CC2FF và núm tối khi bật. Công tắc có nhãn Bật/Tắt bên trái. Giữ bộ vẽ khử răng cưa mặc định của CustomTkinter trên Windows cho nút. Vạch chọn sidebar nằm trong nền mục.
- Cửa sổ dịch F2 dùng Tkinter và `FloatingHUD.LIGHT_PALETTE`/`DARK_PALETTE`. OCR dùng Tk Canvas, khay hệ thống dùng pystray. Chữ desktop lấy BODY/HEADING từ `ui/typography.py` (Be Vietnam Pro, dự phòng Segoe UI).
- Popup và trang tùy chọn Vitra Bridge dùng HTML, CSS, JavaScript thuần và system-ui. Tái sử dụng style tại `browser_extension/popup.html` và `options.html`, gồm nút nền #38bdf8 với chữ #07111f. Kiểm tra theo nền tảng thực tế của từng màn.
- Giữ logo sách xanh, chữ Vitra – Tiếp nét và màu nhận diện đã duyệt. Icon chức năng dùng Lucide/Morphicons qua `ui/fluent_icons.py` trên desktop và `browser_extension/icons/controls.svg` trên web. Tôn trọng theme đã lưu và tùy chọn giảm chuyển động.

### Quy trình

1. Đọc yêu cầu, code, component và các giá trị thiết kế của màn liên quan.
2. Khi thiết kế mới hoặc đổi bố cục, trình brief nêu người dùng, mục đích, hành động chính, dữ liệu và component tái sử dụng. Chờ duyệt.
3. Trình 2–3 wireframe HTML hoặc ASCII, đánh số khối và nêu ưu, nhược điểm từng mẫu. Chờ chọn bố cục. Yêu cầu “dựng luôn” cho phép đi thẳng tới triển khai.
4. Triển khai phần đã duyệt. Với yêu cầu chỉ audit, chuyển từ bước 1 sang đo và báo cáo. Chỉ sửa những mục người dùng chọn sau đó.
5. Khi sửa UI, kiểm tra lại các khổ và trạng thái bên dưới, báo lỗi đã sửa, lỗi còn lại và phần logic cần nối. Chỉ kết luận UI đạt khi có số đo và đã xử lý hết lỗi Hỏng trong phạm vi được giao. Ghi “chưa kiểm thử” cho phần thiếu bằng chứng. Sau cập nhật ứng dụng, thực hiện quy tắc kiểm tra và khởi động lại ở đầu tệp.

### Luật đánh giá

- **R1** Nội dung và hành động phải truy cập được ở kích thước desktop tối thiểu. Với Bridge co giãn, kiểm tra cuộn ngang ở 375 CSS px.
- **R2** Điều hướng không rớt dòng, bị cắt hoặc che nút ở các tổ hợp kích thước và DPI của từng bề mặt.
- **R3** Bảng rộng có vùng cuộn riêng hoặc chuyển thành card ở khổ hẹp.
- **A1** Tỷ lệ tương phản chữ với nền thực tế ≥ 4,5:1, kể cả mô tả và placeholder. Ghi cặp màu và trạng thái khi báo lỗi.
- **A2** Khi dùng bàn phím phải thấy focus và kích hoạt được control. Với giao diện cảm ứng, vùng bấm tối thiểu 40 × 40 px.
- **A3** Input có nhãn và control có tên truy cập được. Web dùng label, alt hoặc aria-label phù hợp. Icon trang trí cạnh chữ dùng aria-hidden. Trên Windows kiểm tra tên mà công cụ trợ năng thực sự đọc được.
- **I1** Phân biệt được hover, nhấn, đang chọn và vô hiệu hóa ở control có các trạng thái này.
- **I2** Khối phụ thuộc dữ liệu thể hiện được đang tải, rỗng và lỗi khi các trạng thái đó có thể xảy ra.
- **I3** Mỗi vùng có tối đa một hành động chính. Hành động phụ dùng kiểu secondary hoặc ghost.
- **I4** Hành động xóa hoặc không thể hoàn tác cần xác nhận trước khi thực hiện.
- **M1** Dùng lại palette, font và khoảng cách của component cùng loại. Tra giá trị tại các nguồn trên trước khi thêm giá trị mới.
- **M2** Cùng loại component dùng nhất quán bán kính bo góc, viền và bóng.
- **M3** Ưu tiên viền 1 px thay cho bóng nặng.
- **M4** Canh các khối theo cùng lưới, ưu tiên bước 4/8 px cho khoảng cách mới. Đối chiếu với padding và khoảng cách thực tế của component hiện có.
- **M5** Tối đa hai họ chữ trên mỗi giao diện, phân cấp rõ tiêu đề trang, tiêu đề nhóm, nội dung và chú thích. Kiểm tra dấu tiếng Việt ở cỡ hiển thị thật.

### Bố cục desktop

**Bố cục Cài đặt (#1–#5).** Ghim footer Lưu/Đóng bên ngoài vùng cuộn và dành đủ chiều cao cho cả hai nút trước khi bố trí điều hướng. Trang mới dùng chung `add_action_card`. Cho cột nhãn co giãn, tính độ rộng xuống dòng theo không gian thực có sau khi đổi kích thước hoặc DPI, và để chiều cao hàng tăng theo chữ. Khi thiếu chiều ngang, chuyển cụm điều khiển xuống dưới nhãn và cho các nút xếp thành nhiều hàng. Đo lại toàn bộ ma trận bên dưới khi thay layout chung.

**Vị trí HUD (#7).** Ghi tọa độ con trỏ ngay khi nhận F2. Trước khi dịch, lấy hình chữ nhật bao tất cả các dòng được chọn từ UI Automation, hoặc dùng vùng người dùng khoanh với OCR. Khi thiếu tọa độ vùng chọn, tạo vùng ảo 300 × 20 px logic quanh vị trí con trỏ đã ghi.

- Dùng vùng làm việc và DPI của màn chứa vùng chọn. Quy đổi khoảng cách 8 px logic sang pixel của màn đó. Dành chỗ theo kích thước tối đa của HUD để kết quả dài thêm vẫn giữ nguyên điểm neo.
- Thử lần lượt dưới, trên, phải, trái. Khi đặt trên hoặc dưới, căn theo mép trái vùng chọn và chỉ dịch ngang vừa đủ để HUD nằm trong vùng làm việc.
- Chọn vị trí đầu tiên nằm trọn vùng làm việc và tránh được vùng đọc. Nếu cả bốn phía đều thiếu chỗ, xét các vị trí đã dịch vào màn cùng bốn góc, rồi chọn vị trí có diện tích giao với vùng đọc nhỏ nhất.
- Khi sửa thuật toán, chạy các ca bốn góc màn, chọn nhiều dòng, thiếu tọa độ, kết quả dài thêm và màn phụ khác DPI trong `tests/test_hud_position.py`.

### Đo và báo cáo

- Đo sáu trang Cài đặt ở 820×640 (tối thiểu), 1280×800 và phóng to tối đa trên màn 1920×1080. Ghi kích thước vùng khách thực tế sau phần dành cho thanh tác vụ và khung cửa sổ.
- Khi sửa giao diện Cài đặt, chạy `python -m scripts.check_settings_paint <thư_mục_ảnh>` trên Windows. Dùng dữ liệu thử cố định, đổi chủ đề bằng control thật, chuyển trang và lặp lại hai kích thước 820×640, 1280×800. Chờ hai khung hình liên tiếp giống nhau sau khi các cửa sổ con đã vẽ xong. So từng pixel với ảnh cùng trạng thái ở lượt trước. Đối chiếu ảnh cả sáu trang ở hai theme, mở PNG ở kích thước gốc để kiểm tra ô F2, công tắc, nhãn mô hình, thanh hạn mức và mép vùng cuộn trước khi gửi duyệt.
- Kiểm tra Windows scaling 100%, 125%, 150%, ưu tiên chữ bị cắt, nút tràn và icon mờ. Ghi riêng DPI hệ điều hành và hệ số render mô phỏng. Đo A1 ở cả theme sáng và tối.
- HUD F2 và lớp chọn OCR: đo trên màn 1366×768 và 1920×1080; kiểm tra vị trí gần mép, vùng cần đọc/chọn bị che và thứ tự nổi trên ứng dụng khác. Kiểm tra khay ở kích thước shell thực.
- Chỉ dùng 1440/1280/1024/768/375 CSS px cho bề mặt Bridge co giãn. Đo popup cố định ở kích thước do trình duyệt cấp. Ghi kết quả thực tế, trường hợp không áp dụng và phần chưa kiểm thử.
- Stress test bằng dữ liệu thử: bản dịch dài có dấu và chuỗi liền không có khoảng trắng, glossary rỗng và 500 dòng, hạn mức đang tải, còn 20%, ngay dưới 20%, 0% và lỗi mạng/quyền. Dùng cấu hình thử để bảo toàn token, glossary và thiết lập thật.
- Gom phát hiện theo trang, xếp **Hỏng** đầu mỗi nhóm và đánh số liên tục toàn báo cáo để người dùng chọn “sửa 1, 2, 5”. Mỗi mục ghi mã luật, mức, trang/component, điều kiện tái hiện, kết quả đo so với mong đợi và ảnh nếu có.
- **Hỏng** là lỗi đo hoặc tái hiện được và ảnh hưởng sử dụng. **Lệch chuẩn** là sai khác với quy ước của dự án, cần duyệt cách thống nhất. **Gu** là đề xuất thẩm mỹ để người dùng cân nhắc. Trong lượt audit chỉ lập báo cáo.
