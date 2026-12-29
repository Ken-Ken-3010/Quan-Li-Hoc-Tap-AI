"""
MCP Server chính thức cho Claude Desktop (Anthropic Model Context Protocol).
Cho phép Claude Desktop:
1. Đọc, phân tích và trực tiếp chỉnh sửa mã nguồn giao diện / tính năng trong F:\\Quan-Li-Hoc-Tap-AI.
2. Quản lí trực tiếp Dự án, Tác vụ, Video, Kho File và bắn thông báo thiết bị.
3. Kiểm tra trạng thái Git và đẩy bản tối ưu lên GitHub.
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP

from backend.database import (
    get_conn,
    init_db,
    now_iso,
    recalculate_project_progress,
    rows_to_list,
)
from backend.notification_service import create_notification

init_db()

mcp = FastMCP("Tram-Quan-Li-Hoc-Tap-AI")

ALLOWED_CODE_DIRS = {"backend", "static"}
ALLOWED_ROOT_FILES = {
    "README.md",
    "requirements.txt",
    ".gitignore",
    ".gitattributes",
    ".env.example",
    "Khoi_dong_Web_Hoc_Tap.bat",
    "Day_Len_GitHub.bat",
    "Ket_Noi_Claude_Desktop.bat",
    "run.sh",
    "CLAUDE_DESKTOP_PROMPT.md",
}


def _resolve_safe_path(rel_path: str) -> Path:
    clean = rel_path.replace("\\", "/").lstrip("/")
    target = (BASE_DIR / clean).resolve()
    if not str(target).startswith(str(BASE_DIR.resolve())):
        raise ValueError("Đường dẫn nằm ngoài phạm vi dự án.")
    parts = target.relative_to(BASE_DIR).parts
    if not parts:
        raise ValueError("Đường dẫn không hợp lệ.")
    if len(parts) == 1:
        if parts[0] not in ALLOWED_ROOT_FILES and not parts[0].endswith((".md", ".bat", ".sh", ".txt")):
            raise ValueError(f"Không cho phép chỉnh sửa file gốc nhạy cảm: {parts[0]}")
    else:
        if parts[0] not in ALLOWED_CODE_DIRS:
            raise ValueError(f"Chỉ cho phép đọc/sửa trong thư mục {ALLOWED_CODE_DIRS}")
    return target


# =========================================================================
# NHÓM 1: CÔNG CỤ ĐỂ CLAUDE DESKTOP TỐI ƯU GIAO DIỆN & TÍNH NĂNG MÃ NGUỒN
# =========================================================================
@mcp.tool()
def list_source_files() -> List[Dict[str, Any]]:
    """Liệt kê toàn bộ cấu trúc mã nguồn của Web Quản Lí Học Tập AI để Claude Desktop phân tích và tối ưu."""
    results: List[Dict[str, Any]] = []
    for f in sorted(BASE_DIR.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(BASE_DIR)
        top = rel.parts[0]
        if top in (".git", ".venv", "__pycache__", "data") or "__pycache__" in rel.parts:
            continue
        results.append(
            {
                "path": str(rel).replace("\\", "/"),
                "size_bytes": f.stat().st_size,
            }
        )
    return results


@mcp.tool()
def read_source_file(relative_path: str) -> str:
    """Đọc nội dung chi tiết của một file mã nguồn (ví dụ: 'static/index.html', 'static/css/styles.css', 'static/js/app.js', 'backend/main.py')."""
    target = _resolve_safe_path(relative_path)
    if not target.exists():
        return f"Lỗi: Không tìm thấy file {relative_path}"
    return target.read_text(encoding="utf-8")


@mcp.tool()
def write_source_file(relative_path: str, content: str) -> str:
    """Ghi hoặc cập nhật toàn bộ nội dung file mã nguồn để nâng cấp giao diện hoặc thêm tính năng mới."""
    target = _resolve_safe_path(relative_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Đã cập nhật thành công file: {relative_path} ({len(content)} ký tự)."


@mcp.tool()
def edit_source_snippet(relative_path: str, old_text: str, new_text: str) -> str:
    """Thay thế chính xác một đoạn code (old_text -> new_text) trong file mã nguồn mà không cần ghi lại cả file dài."""
    target = _resolve_safe_path(relative_path)
    if not target.exists():
        return f"Lỗi: File {relative_path} không tồn tại."
    full_text = target.read_text(encoding="utf-8")
    if old_text not in full_text:
        return f"Lỗi: Không tìm thấy đoạn old_text chính xác trong {relative_path}."
    updated = full_text.replace(old_text, new_text, 1)
    target.write_text(updated, encoding="utf-8")
    return f"Đã chỉnh sửa đoạn mã thành công trong {relative_path}."


@mcp.tool()
def verify_backend_health() -> str:
    """Kiểm tra cú pháp Python của toàn bộ thư mục backend sau khi Claude Desktop tối ưu code."""
    py_files = list((BASE_DIR / "backend").glob("*.py"))
    errors = []
    for pf in py_files:
        try:
            compile(pf.read_text(encoding="utf-8"), str(pf), "exec")
        except SyntaxError as exc:
            errors.append(f"{pf.name} dòng {exc.lineno}: {exc.msg}")
    if errors:
        return "Phát hiện lỗi cú pháp:\n" + "\n".join(errors)
    return f"OK: Toàn bộ {len(py_files)} file Python trong backend/ hợp lệ 100%, không có lỗi cú pháp."


@mcp.tool()
def git_commit_and_push(commit_message: str) -> str:
    """Lưu commit Git và đẩy bản tối ưu mới lên kho GitHub Ken-Ken-3010/Quan-Li-Hoc-Tap-AI."""
    git_exe = r"C:\Program Files\Git\cmd\git.exe"
    if not Path(git_exe).exists():
        git_exe = "git"
    try:
        subprocess.run([git_exe, "add", "."], cwd=str(BASE_DIR), check=True, capture_output=True, text=True)
        commit_proc = subprocess.run(
            [git_exe, "commit", "-m", commit_message],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
        )
        push_proc = subprocess.run(
            [git_exe, "push", "origin", "main"],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=30,
        )
        return f"Commit: {commit_proc.stdout.strip() or commit_proc.stderr.strip()}\nPush: {push_proc.stdout.strip() or push_proc.stderr.strip()}"
    except Exception as exc:
        return f"Lỗi Git: {exc}"


# =========================================================================
# NHÓM 2: CÔNG CỤ ĐỂ DÙNG CLAUDE DESKTOP QUẢN LÍ TRỰC TIẾP DỰ ÁN & TÁC VỤ
# =========================================================================
@mcp.tool()
def get_learning_hub_overview() -> str:
    """Đọc tổng quan dự án, tác vụ chưa xong, video và file lưu trữ hiện có của người dùng."""
    conn = get_conn()
    try:
        projects = rows_to_list(conn.execute("SELECT id, title, category, status, progress, deadline FROM projects").fetchall())
        tasks = rows_to_list(conn.execute("SELECT id, project_id, title, status, priority, due_at FROM tasks WHERE status != 'done'").fetchall())
        videos = rows_to_list(conn.execute("SELECT id, title, platform, completed FROM videos").fetchall())
        files = rows_to_list(conn.execute("SELECT id, name, category, file_ext FROM files").fetchall())
    finally:
        conn.close()
    return json.dumps(
        {"projects": projects, "open_tasks": tasks, "videos": videos, "files": files},
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
def claude_create_project_or_tasks(
    project_title: Optional[str] = None,
    category: str = "CAD / Inventor",
    description: str = "",
    project_id: Optional[int] = None,
    tasks: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Cho phép Claude Desktop tạo dự án mới và/hoặc thêm danh sách tác vụ học tập trực tiếp vào database."""
    ts = now_iso()
    conn = get_conn()
    try:
        cur = conn.cursor()
        pid = project_id
        if project_title:
            cur.execute(
                """
                INSERT INTO projects (title, description, category, status, color, icon, progress, version_tag, created_at, updated_at)
                VALUES (?, ?, ?, 'active', '#6366f1', 'folder-kanban', 0, 'v1.0', ?, ?)
                """,
                (project_title, description, category, ts, ts),
            )
            pid = cur.lastrowid

        added_tasks = 0
        for item in tasks or []:
            t_title = (item.get("title") or "").strip()
            if not t_title:
                continue
            prio = item.get("priority", "medium")
            due_at = item.get("due_at", "")
            est = int(item.get("estimated_minutes", 30))
            cur.execute(
                """
                INSERT INTO tasks (project_id, title, status, priority, due_at, remind_at, estimated_minutes, created_at)
                VALUES (?, ?, 'todo', ?, ?, ?, ?, ?)
                """,
                (pid, t_title, prio, due_at, due_at, est, ts),
            )
            added_tasks += 1

        if pid:
            recalculate_project_progress(pid, conn=conn)
        conn.commit()
        return f"Thành công: project_id={pid}, đã thêm {added_tasks} tác vụ."
    finally:
        conn.close()


@mcp.tool()
def claude_push_device_notification(title: str, body: str, level: str = "info") -> str:
    """Đẩy thông báo bật lên trực tiếp trên thanh thông báo Windows & trình duyệt từ Claude Desktop."""
    notif = create_notification(title=title, body=body, level=level, link_tab="dashboard")
    return f"Đã bắn thông báo #{notif['id']}: {title}"


if __name__ == "__main__":
    mcp.run()
