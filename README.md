# 🎓 Trạm Quản Lí Học Tập & Dự Án AI (Personal LMS & Project Hub)

Nền tảng Web quản lí học tập, lưu trữ & phát triển dự án cá nhân tất-cả-trong-một, tích hợp **Gemini AI Agent miễn phí**, **Kho Video đa nền tảng (tự tải lên + YouTube, Facebook, TikTok, Bilibili)**, **Kho lưu trữ File chuyên dụng (CAD, Inventor, 3ds Max, mô phỏng G-code CNC, PDF, Ảnh)** và **Thông báo bật lên trên thanh thông báo thiết bị**.

---

## ✨ Tính năng nổi bật

1. **📊 Bảng điều khiển Bento-grid (Dark / Light Mode)**
   - Theo dõi chuỗi ngày học (**Streak 🔥**), tiến độ phút học hôm nay, tỉ lệ hoàn thành tác vụ.
   - Biểu đồ nhiệt thói quen học tập 20 tuần (kiểu GitHub Heatmap).
   - **Đồng hồ Pomodoro** tích hợp + **Sổ ghi chú nhanh (Scratchpad)** tự động lưu.
2. **🗂️ Trung tâm Dự án (Project Hub)**
   - Gom toàn bộ dự án theo mảng: *CAD / Inventor*, *3ds Max / Nội thất*, *CNC / Gia công*, *Ngoại ngữ (Trung - Anh)*, *Lập trình & Công nghệ*...
   - Hỗ trợ **Lưu trữ (Archive)** dự án cũ và **Nhân bản lên phiên bản mới (`v2.0`)** để tiếp tục phát triển.
3. **✅ Quản lí Tác vụ, Kanban & Lịch nhắc**
   - Bảng Kanban 4 cột trực quan (*Cần làm → Đang thực hiện → Kiểm tra/Ôn tập → Hoàn thành*).
   - Tự động tính % tiến độ dự án và cảnh báo khi sắp tới hạn hoặc quá hạn.
4. **🎬 Kho Video Bài học Đa nền tảng**
   - **Tải trực tiếp file video từ máy** (`.mp4`, `.mkv`, `.mov`, `.webm`...) hỗ trợ tua mượt (HTTP Range 206), chỉnh tốc độ `0.75x - 2x`, nhớ vị trí đang xem dở.
   - **Lưu & phát link YouTube, Facebook, TikTok, Bilibili, Vimeo...** kèm tính năng **1 chạm tải video về ổ cứng xem Offline** bằng `yt-dlp`.
   - **Ghi chú theo mốc thời gian** (bấm vào mốc giờ để nhảy ngay tới đoạn đó) + **Tóm tắt bài học bằng Gemini AI**.
5. **📦 Kho Lưu trữ File Dự án**
   - Lưu trữ & quản lí phiên bản cho mọi định dạng: `.dwg`, `.dxf`, `.ipt`, `.iam`, `.max`, `.stl`, `.nc`, `.gcode`, `.pdf`, `.png`, `.xlsx`, `.lsp`, `.py`...
   - **Xem trước thông minh ngay trên Web:** Xem ảnh render, đọc PDF, xem code và **mô phỏng đường chạy dao CNC G-code 2D / Phối cảnh 3D trực tiếp trên Canvas**.
6. **🤖 Gemini AI Agent Miễn phí**
   - Kết nối trực tiếp khóa Gemini API miễn phí từ [Google AI Studio](https://aistudio.google.com/apikey) (`gemini-2.5-flash`, `gemini-2.5-flash-lite`, `gemini-2.0-flash`).
   - Có quyền **gọi công cụ (Tool Calling)** để thực sự tạo dự án, chia nhỏ lộ trình học tập thành các tác vụ, cập nhật tiến độ và đẩy thông báo cho bạn.
7. **🔔 Thông báo bật lên trên thanh thông báo thiết bị**
   - Hỗ trợ chuẩn **Web Notifications + PWA Service Worker** (hiển thị trên thanh thông báo trình duyệt/điện thoại) kết hợp **Windows Action Center Toast** trên máy tính Windows.

---

## 🚀 Hướng dẫn tải về & dùng ngay trên bất kỳ thiết bị nào

### Trên máy tính Windows
1. Tải kho lưu trữ này về máy (bấm **Code → Download ZIP** rồi giải nén, hoặc chạy `git clone <link-repo>`).
2. Nhấp đúp vào file **`Khoi_dong_Web_Hoc_Tap.bat`**.
   - Lần đầu tiên chạy, hệ thống sẽ tự động tạo môi trường ảo `.venv`, cài thư viện cần thiết và mở ngay trang web `http://localhost:8000` trên Chrome!

### Trên macOS / Linux
```bash
chmod +x run.sh
./run.sh
```

### Mở trên Điện thoại / Máy tính bảng cùng Wi-Fi
- Khi máy chủ đang chạy trên máy tính, vào mục **⚙️ Cài đặt & Sao lưu** trên web để xem địa chỉ mạng nội bộ (ví dụ `http://192.168.1.x:8000`).
- Mở địa chỉ đó trên điện thoại và chọn **"Thêm vào màn hình chính" (Install App)** để dùng như ứng dụng gốc.

---

## 🔑 Kích hoạt Gemini AI miễn phí (10 giây)
1. Truy cập [https://aistudio.google.com/apikey](https://aistudio.google.com/apikey) và bấm **Create API Key** (hoàn toàn miễn phí).
2. Mở web → vào mục **⚙️ Cài đặt & Sao lưu** → dán API Key vào ô và bấm **Lưu cài đặt**.
   *(Khóa API và dữ liệu cá nhân của bạn chỉ lưu cục bộ trong thư mục `data/`, đã được chặn trong `.gitignore` nên tuyệt đối không bị lộ lên GitHub).*

---

## 🧠 Tích hợp trực tiếp với Claude Desktop (MCP Server)

Dự án đã tích hợp sẵn máy chủ **Model Context Protocol (MCP)** chính thức để **Claude Desktop** có thể trực tiếp đọc/tối ưu giao diện, nâng cấp tính năng mã nguồn, đồng bộ GitHub và quản lí dự án/tác vụ giúp bạn:

1. Nhấp đúp file **`Ket_Noi_Claude_Desktop.bat`** (tự động cấu hình `claude_desktop_config.json` và khởi động Claude Desktop).
2. Mở file **`CLAUDE_DESKTOP_PROMPT.md`**, copy đoạn Prompt mẫu dán vào Claude Desktop để Claude tự động phân tích và nâng cấp sản phẩm trực tiếp trên ổ cứng!

---

## 📚 Nguồn tham khảo kiến trúc mã nguồn mở
- [LearnHouse](https://github.com/learnhouse/learnhouse) & [WebDevSimplified Course Platform](https://github.com/WebDevSimplified/course-platform) — Tư duy tổ chức khóa học & không gian học tập mô-đun.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — Thư viện mã nguồn mở sạch tải & trích xuất metadata video đa nền tảng.
- [FastAPI](https://github.com/fastapi/fastapi) — Khung Web API hiệu năng cao, gọn sạch trên Python.
