import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
VIDEOS_DIR = DATA_DIR / "videos"
FILES_DIR = DATA_DIR / "files"
THUMBS_DIR = DATA_DIR / "thumbnails"
BACKUPS_DIR = DATA_DIR / "backups"
DB_PATH = DATA_DIR / "learning_hub.db"

for _d in (DATA_DIR, VIDEOS_DIR, FILES_DIR, THUMBS_DIR, BACKUPS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    return dict(row)


def rows_to_list(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                category TEXT DEFAULT 'Khác',
                status TEXT DEFAULT 'active',
                color TEXT DEFAULT '#6366f1',
                icon TEXT DEFAULT 'folder-kanban',
                progress INTEGER DEFAULT 0,
                deadline TEXT DEFAULT '',
                version_tag TEXT DEFAULT 'v1.0',
                parent_id INTEGER DEFAULT NULL,
                notes_md TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                status TEXT DEFAULT 'todo',
                priority TEXT DEFAULT 'medium',
                due_at TEXT DEFAULT '',
                remind_at TEXT DEFAULT '',
                notified INTEGER DEFAULT 0,
                overdue_notified INTEGER DEFAULT 0,
                estimated_minutes INTEGER DEFAULT 30,
                order_index INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                completed_at TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS videos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                source_type TEXT NOT NULL,
                platform TEXT DEFAULT 'local',
                source_url TEXT DEFAULT '',
                embed_url TEXT DEFAULT '',
                file_path TEXT DEFAULT '',
                file_size INTEGER DEFAULT 0,
                mime_type TEXT DEFAULT 'video/mp4',
                thumbnail_url TEXT DEFAULT '',
                duration_sec REAL DEFAULT 0,
                last_position_sec REAL DEFAULT 0,
                completed INTEGER DEFAULT 0,
                ai_summary TEXT DEFAULT '',
                tags TEXT DEFAULT '',
                download_status TEXT DEFAULT 'ready',
                download_progress REAL DEFAULT 100,
                download_error TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS video_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                timestamp_sec REAL DEFAULT 0,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
                name TEXT NOT NULL,
                original_name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_ext TEXT DEFAULT '',
                mime_type TEXT DEFAULT 'application/octet-stream',
                file_size INTEGER DEFAULT 0,
                category TEXT DEFAULT 'other',
                version_note TEXT DEFAULT 'v1.0',
                description TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS study_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
                log_date TEXT NOT NULL,
                minutes INTEGER NOT NULL DEFAULT 25,
                activity_type TEXT DEFAULT 'pomodoro',
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                level TEXT DEFAULT 'info',
                link_tab TEXT DEFAULT 'tasks',
                related_id INTEGER DEFAULT NULL,
                is_read INTEGER DEFAULT 0,
                pushed_os INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT DEFAULT 'default',
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                actions_json TEXT DEFAULT '[]',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        default_settings = {
            "gemini_api_key": os.getenv("GEMINI_API_KEY", ""),
            "gemini_model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            "daily_goal_minutes": "90",
            "notify_before_minutes": "30",
            "os_notifications_enabled": "true",
            "sound_enabled": "true",
            "scratchpad_content": "- Ghi chú nhanh trong lúc học:\n- Công thức / lệnh tắt AutoCAD & Inventor cần nhớ\n- Từ vựng tiếng Trung / tiếng Anh hôm nay",
            "user_display_name": "Nhà Thiết Kế & Học Tập",
        }
        for k, v in default_settings.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (k, str(v)),
            )

        # Seed starter sample data only on a brand new empty database
        proj_count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        seeded_flag = conn.execute(
            "SELECT value FROM settings WHERE key = 'initial_seeded'"
        ).fetchone()
        if proj_count == 0 and not seeded_flag:
            _seed_starter_data(conn)
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('initial_seeded', 'true')"
            )

        conn.commit()
    finally:
        conn.close()


def _seed_starter_data(conn: sqlite3.Connection) -> None:
    ts = now_iso()
    today = datetime.now()
    d_plus_2 = (today + timedelta(days=2)).strftime("%Y-%m-%d")
    d_plus_5 = (today + timedelta(days=5)).strftime("%Y-%m-%d")
    d_plus_14 = (today + timedelta(days=14)).strftime("%Y-%m-%d")

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO projects (title, description, category, status, color, icon, progress, deadline, version_tag, notes_md, created_at, updated_at)
        VALUES (?, ?, ?, 'active', '#3b82f6', 'compass', 50, ?, 'v1.2', ?, ?, ?)
        """,
        (
            "Thiết kế Nội thất Phòng làm việc Tối giản & Gần gũi Thiên nhiên",
            "Dựng mặt bằng AutoCAD, lên phối cảnh 3ds Max ánh sáng tự nhiên và bóc tách chi tiết gỗ CNC.",
            "3ds Max / Nội thất",
            d_plus_5,
            "## Ghi chú thiết kế\n- Ưu tiên vật liệu gỗ sồi sáng màu, cây xanh trong nhà.\n- Chiều cao mặt bàn tiêu chuẩn: `750mm`, kệ sách module lắp ghép CNC.",
            ts,
            ts,
        ),
    )
    p1_id = cur.lastrowid

    cur.execute(
        """
        INSERT INTO projects (title, description, category, status, color, icon, progress, deadline, version_tag, notes_md, created_at, updated_at)
        VALUES (?, ?, ?, 'active', '#f59e0b', 'cpu', 35, ?, 'v1.0', ?, ?, ?)
        """,
        (
            "Tối ưu hóa chương trình CNC & Thư viện đồ gá Inventor",
            "Chuẩn hóa thông số dao phay gỗ/nhôm, kiểm tra đường chạy dao G-code an toàn và đóng gói iPart trên Autodesk Inventor.",
            "CNC / Gia công",
            d_plus_2,
            "## Checklist an toàn G-code\n- Kiểm tra gốc tọa độ `G54` và chiều cao nhấc dao an toàn `Z15.0`.\n- Tốc độ trục chính `S18000`, bước tiến `F2500` cho ván MDF phủ Melamine.",
            ts,
            ts,
        ),
    )
    p2_id = cur.lastrowid

    cur.execute(
        """
        INSERT INTO projects (title, description, category, status, color, icon, progress, deadline, version_tag, notes_md, created_at, updated_at)
        VALUES (?, ?, ?, 'active', '#10b981', 'languages', 40, ?, 'HSK3-B1', ?, ?, ?)
        """,
        (
            "Song ngữ Tiếng Trung & Tiếng Anh chuyên ngành Kỹ thuật - Thiết kế",
            "Học từ vựng giao tiếp, đọc tài liệu kỹ thuật CAD/3D tiếng Anh và thuật ngữ vật liệu/CNC tiếng Trung mỗi ngày 45 phút.",
            "Ngoại ngữ (Trung - Anh)",
            d_plus_14,
            "## Từ vựng trọng tâm\n- **数控加工 (Shùkòng jiāgōng)**: Gia công CNC\n- **室内设计 (Shìnèi shèjì)**: Thiết kế nội thất\n- **Tolerance / Clearance**: Dung sai / Khe hở lắp ghép",
            ts,
            ts,
        ),
    )
    p3_id = cur.lastrowid

    # Sample Tasks
    due_soon = (today + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    due_tomorrow = (today + timedelta(days=1)).replace(hour=20, minute=0).strftime("%Y-%m-%dT%H:%M")
    sample_tasks = [
        (p1_id, "Hoàn thiện bản vẽ mặt bằng 2D trên AutoCAD", "Kiểm tra kích thước luồng di chuyển và ổ cắm điện", "done", "high", "", 45),
        (p1_id, "Thiết lập ánh sáng V-Ray/Corona tự nhiên cho góc cửa sổ 3ds Max", "Test HDRI buổi sáng và vật liệu gỗ", "in_progress", "high", due_tomorrow, 60),
        (p2_id, "Kiểm tra đường chạy dao file G-code mặt bàn làm việc", "Mở trong Kho File để xem mô phỏng đường cắt G0/G1", "todo", "urgent", due_soon, 30),
        (p2_id, "Tham số hóa mô hình bản lề & liên kết cam chốt trên Inventor", "Xuất bảng thông số Excel liên kết", "todo", "medium", due_tomorrow, 50),
        (p3_id, "Luyện nghe 1 video bài học & ghi chú 15 từ vựng theo mốc thời gian", "Ôn lại bằng Pomodoro 25 phút", "in_progress", "medium", due_soon, 25),
    ]
    for idx, (pid, title, desc, st, prio, due, est) in enumerate(sample_tasks):
        comp_at = ts if st == "done" else ""
        conn.execute(
            """
            INSERT INTO tasks (project_id, title, description, status, priority, due_at, remind_at, estimated_minutes, order_index, created_at, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (pid, title, desc, st, prio, due, due, est, idx, ts, comp_at),
        )

    # Create a real sample CNC G-code file in data/files so the user can test the built-in CNC G-code viewer immediately!
    sample_gcode_name = "sample_cnc_panel_pocket.nc"
    sample_gcode_path = FILES_DIR / sample_gcode_name
    if not sample_gcode_path.exists():
        gcode_content = """%
(CHUONG TRINH GIA CONG KHAY GO NOI THAT - DEMO KHO FILE)
(Vat lieu: Go Soi 18mm | Dao phay ngon D6mm)
G21 G90 G17 G54
M03 S18000
G00 Z15.000
(1. Phay vien ngoai bo goc)
G00 X10.000 Y10.000
G01 Z-4.000 F800
G01 X190.000 Y10.000 F2400
G01 X190.000 Y130.000
G01 X10.000 Y130.000
G01 X10.000 Y10.000
G00 Z15.000
(2. Phay hoc trong dung phu kien)
G00 X35.000 Y35.000
G01 Z-6.000 F800
G01 X165.000 Y35.000 F2200
G01 X165.000 Y105.000
G01 X35.000 Y105.000
G01 X35.000 Y35.000
(3. Ranh trang tri giua)
G00 Z15.000
G00 X55.000 Y70.000
G01 Z-3.000 F800
G01 X145.000 Y70.000 F1800
G00 Z20.000
M05
G00 X0.000 Y0.000
M30
%
"""
        sample_gcode_path.write_text(gcode_content, encoding="utf-8")
        conn.execute(
            """
            INSERT INTO files (project_id, name, original_name, file_path, file_ext, mime_type, file_size, category, version_note, description, created_at)
            VALUES (?, ?, ?, ?, '.nc', 'text/plain', ?, 'cnc', 'v1.0', ?, ?)
            """,
            (
                p2_id,
                "Khay gỗ nội thất - Đường dao phay mẫu (.nc)",
                sample_gcode_name,
                sample_gcode_name,
                sample_gcode_path.stat().st_size,
                "File G-code mẫu có thể bấm 'Xem trước' để mở trình mô phỏng đường chạy dao CNC ngay trên web.",
                ts,
            ),
        )

    # Seed recent 6 days of study logs for an active streak & heatmap preview
    for days_ago, mins, note in [
        (5, 45, "Dựng khối cơ bản Inventor"),
        (4, 60, "Luyện từ vựng tiếng Trung & tiếng Anh"),
        (3, 50, " Tối ưu thông số cắt CNC"),
        (2, 75, "Thiết lập vật liệu 3ds Max"),
        (1, 50, "Xem video bài học & ghi chú"),
        (0, 30, "Khởi động không gian học tập AI"),
    ]:
        d_str = (today - timedelta(days=days_ago)).strftime("%Y-%m-%d")
        conn.execute(
            """
            INSERT INTO study_logs (project_id, log_date, minutes, activity_type, note, created_at)
            VALUES (?, ?, ?, 'pomodoro', ?, ?)
            """,
            (p1_id, d_str, mins, note, ts),
        )

    conn.execute(
        """
        INSERT INTO notifications (title, body, level, link_tab, is_read, pushed_os, created_at)
        VALUES (?, ?, 'info', 'dashboard', 0, 1, ?)
        """,
        (
            "Chào mừng đến với Trạm Học Tập & Dự Án AI!",
            "Bạn có thể bật Thông báo Thiết bị ở góc trên và dán Gemini API Key miễn phí trong mục Cài đặt để kích hoạt AI Agent.",
            ts,
        ),
    )

    for pid in (p1_id, p2_id, p3_id):
        recalculate_project_progress(pid, conn=conn)


def recalculate_project_progress(
    project_id: Optional[int], conn: Optional[sqlite3.Connection] = None
) -> None:
    if not project_id:
        return
    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT status FROM tasks WHERE project_id = ?", (project_id,)
        ).fetchall()
        if rows:
            total = len(rows)
            score = 0.0
            for r in rows:
                st = r["status"]
                if st == "done":
                    score += 1.0
                elif st == "review":
                    score += 0.75
                elif st == "in_progress":
                    score += 0.35
            pct = int(round((score / total) * 100))
            conn.execute(
                "UPDATE projects SET progress = ?, updated_at = ? WHERE id = ?",
                (pct, now_iso(), project_id),
            )
            if own_conn:
                conn.commit()
    finally:
        if own_conn and conn:
            conn.close()


def get_setting(key: str, default: str = "") -> str:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else default
    finally:
        conn.close()


def set_setting(key: str, value: str) -> None:
    conn = get_conn()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (key, str(value)),
        )
        conn.commit()
    finally:
        conn.close()
