import asyncio
import io
import json
import os
import shutil
import socket
import uuid
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiofiles
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .ai_agent import FREE_GEMINI_MODELS, chat_with_gemini_agent, summarize_video_with_gemini
from .database import (
    BACKUPS_DIR,
    BASE_DIR,
    DATA_DIR,
    DB_PATH,
    FILES_DIR,
    VIDEOS_DIR,
    get_conn,
    get_setting,
    init_db,
    now_iso,
    recalculate_project_progress,
    row_to_dict,
    rows_to_list,
    set_setting,
)
from .file_service import (
    build_file_preview,
    detect_file_category,
    detect_mime_type,
    sanitize_upload_name,
)
from .notification_service import (
    check_due_tasks_once,
    create_notification,
    reminder_scheduler_loop,
)
from .video_service import (
    guess_video_mime,
    iter_video_range,
    parse_external_video_url,
    parse_range_header,
    sanitize_filename,
    start_ytdlp_download,
)

STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler_task = asyncio.create_task(reminder_scheduler_loop())
    try:
        yield
    finally:
        scheduler_task.cancel()


app = FastAPI(
    title="Trạm Quản Lí Học Tập & Dự Án AI",
    version="1.0.0",
    lifespan=lifespan,
)


# -------------------------
# Pydantic Request Schemas
# -------------------------
class ProjectPayload(BaseModel):
    title: str
    description: str = ""
    category: str = "CAD / Inventor"
    status: str = "active"
    color: str = "#6366f1"
    icon: str = "folder-kanban"
    progress: int = 0
    deadline: str = ""
    version_tag: str = "v1.0"
    notes_md: str = ""


class TaskPayload(BaseModel):
    project_id: Optional[int] = None
    title: str
    description: str = ""
    status: str = "todo"
    priority: str = "medium"
    due_at: str = ""
    remind_at: str = ""
    estimated_minutes: int = 30


class VideoLinkPayload(BaseModel):
    url: str
    title: str = ""
    description: str = ""
    project_id: Optional[int] = None
    tags: str = ""
    download_offline: bool = False


class VideoUpdatePayload(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    project_id: Optional[int] = None
    last_position_sec: Optional[float] = None
    duration_sec: Optional[float] = None
    completed: Optional[int] = None
    tags: Optional[str] = None
    ai_summary: Optional[str] = None


class VideoNotePayload(BaseModel):
    timestamp_sec: float = 0.0
    content: str


class FileUpdatePayload(BaseModel):
    name: Optional[str] = None
    project_id: Optional[int] = None
    version_note: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None


class StudyLogPayload(BaseModel):
    project_id: Optional[int] = None
    minutes: int = 25
    activity_type: str = "pomodoro"
    note: str = ""


class ChatPayload(BaseModel):
    message: str
    session_id: str = "default"


class SettingsUpdatePayload(BaseModel):
    settings: Dict[str, Any]


# -------------------------
# Root, PWA & System Info
# -------------------------
@app.get("/", include_in_schema=False)
async def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/sw.js", include_in_schema=False)
async def serve_service_worker():
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@app.get("/manifest.json", include_in_schema=False)
async def serve_manifest():
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


def _get_lan_ips() -> List[str]:
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            ips.append(ip)
    except Exception:
        pass
    return ips


@app.get("/api/system-info")
async def get_system_info(request: Request):
    api_key = (get_setting("gemini_api_key", "") or os.getenv("GEMINI_API_KEY", "")).strip()
    has_ytdlp = True
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        has_ytdlp = False

    videos_bytes = sum(f.stat().st_size for f in VIDEOS_DIR.glob("*") if f.is_file() and f.name != ".gitkeep")
    files_bytes = sum(f.stat().st_size for f in FILES_DIR.glob("*") if f.is_file() and f.name != ".gitkeep")
    port = request.url.port or 8000
    lan_urls = [f"http://{ip}:{port}" for ip in _get_lan_ips()]

    return {
        "data_dir": str(DATA_DIR),
        "videos_size_mb": round(videos_bytes / (1024 * 1024), 2),
        "files_size_mb": round(files_bytes / (1024 * 1024), 2),
        "has_gemini_key": bool(api_key),
        "gemini_model": get_setting("gemini_model", "gemini-2.5-flash"),
        "available_gemini_models": FREE_GEMINI_MODELS,
        "has_ytdlp": has_ytdlp,
        "lan_urls": lan_urls,
    }


# -------------------------
# Dashboard Overview & KPIs
# -------------------------
@app.get("/api/dashboard")
async def get_dashboard():
    check_due_tasks_once()
    conn = get_conn()
    try:
        today = datetime.now().date()
        today_str = today.strftime("%Y-%m-%d")

        # Study minutes today & total
        today_mins = conn.execute(
            "SELECT COALESCE(SUM(minutes), 0) FROM study_logs WHERE log_date = ?",
            (today_str,),
        ).fetchone()[0]
        total_mins = conn.execute(
            "SELECT COALESCE(SUM(minutes), 0) FROM study_logs"
        ).fetchone()[0]

        # Heatmap last 140 days (20 weeks) & streak calculation
        log_rows = conn.execute(
            "SELECT log_date, SUM(minutes) AS mins FROM study_logs GROUP BY log_date ORDER BY log_date DESC"
        ).fetchall()
        mins_by_date = {r["log_date"]: int(r["mins"]) for r in log_rows}

        streak = 0
        cursor_day = today
        if mins_by_date.get(cursor_day.strftime("%Y-%m-%d"), 0) == 0:
            yesterday = today - timedelta(days=1)
            if mins_by_date.get(yesterday.strftime("%Y-%m-%d"), 0) > 0:
                cursor_day = yesterday
        while mins_by_date.get(cursor_day.strftime("%Y-%m-%d"), 0) > 0:
            streak += 1
            cursor_day -= timedelta(days=1)

        heatmap = []
        for i in range(139, -1, -1):
            d = today - timedelta(days=i)
            ds = d.strftime("%Y-%m-%d")
            heatmap.append({"date": ds, "minutes": mins_by_date.get(ds, 0)})

        # Tasks & projects counts
        active_projects = rows_to_list(
            conn.execute(
                """
                SELECT p.*,
                       (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id) AS total_tasks,
                       (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = 'done') AS done_tasks,
                       (SELECT COUNT(*) FROM videos v WHERE v.project_id = p.id) AS video_count,
                       (SELECT COUNT(*) FROM files f WHERE f.project_id = p.id) AS file_count
                FROM projects p
                WHERE p.status != 'archived'
                ORDER BY p.updated_at DESC
                """
            ).fetchall()
        )

        total_tasks_cnt = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        done_tasks_cnt = conn.execute("SELECT COUNT(*) FROM tasks WHERE status = 'done'").fetchone()[0]
        completion_rate = int(round((done_tasks_cnt / total_tasks_cnt) * 100)) if total_tasks_cnt else 0

        priority_tasks = rows_to_list(
            conn.execute(
                """
                SELECT t.*, p.title AS project_title, p.color AS project_color
                FROM tasks t
                LEFT JOIN projects p ON p.id = t.project_id
                WHERE t.status != 'done'
                ORDER BY
                    CASE t.priority WHEN 'urgent' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END,
                    CASE WHEN t.due_at = '' OR t.due_at IS NULL THEN 1 ELSE 0 END,
                    t.due_at ASC
                LIMIT 8
                """
            ).fetchall()
        )

        resume_videos = rows_to_list(
            conn.execute(
                """
                SELECT v.*, p.title AS project_title
                FROM videos v
                LEFT JOIN projects p ON p.id = v.project_id
                WHERE v.completed = 0
                ORDER BY v.last_position_sec DESC, v.id DESC
                LIMIT 4
                """
            ).fetchall()
        )

        unread_notifs = conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE is_read = 0"
        ).fetchone()[0]

        video_count = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        file_count = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    finally:
        conn.close()

    daily_goal = int(get_setting("daily_goal_minutes", "90") or "90")
    return {
        "kpis": {
            "streak_days": streak,
            "today_minutes": today_mins,
            "daily_goal_minutes": daily_goal,
            "total_hours": round(total_mins / 60.0, 1),
            "completion_rate": completion_rate,
            "done_tasks": done_tasks_cnt,
            "total_tasks": total_tasks_cnt,
            "active_projects": len(active_projects),
            "total_videos": video_count,
            "total_files": file_count,
            "unread_notifications": unread_notifs,
        },
        "heatmap": heatmap,
        "projects": active_projects[:6],
        "priority_tasks": priority_tasks,
        "resume_videos": resume_videos,
        "scratchpad": get_setting("scratchpad_content", ""),
    }


# -------------------------
# Projects Hub Endpoints
# -------------------------
@app.get("/api/projects")
async def list_projects(
    status: str = Query("all"),
    category: str = Query("all"),
    search: str = Query(""),
):
    conn = get_conn()
    try:
        sql = """
            SELECT p.*,
                   (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id) AS total_tasks,
                   (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = 'done') AS done_tasks,
                   (SELECT COUNT(*) FROM videos v WHERE v.project_id = p.id) AS video_count,
                   (SELECT COUNT(*) FROM files f WHERE f.project_id = p.id) AS file_count
            FROM projects p
            WHERE 1=1
        """
        params: List[Any] = []
        if status == "active_only":
            sql += " AND p.status != 'archived'"
        elif status != "all":
            sql += " AND p.status = ?"
            params.append(status)
        if category != "all":
            sql += " AND p.category = ?"
            params.append(category)
        if search.strip():
            q = f"%{search.strip()}%"
            sql += " AND (p.title LIKE ? OR p.description LIKE ? OR p.notes_md LIKE ?)"
            params.extend([q, q, q])
        sql += " ORDER BY CASE p.status WHEN 'active' THEN 1 WHEN 'paused' THEN 2 WHEN 'completed' THEN 3 ELSE 4 END, p.updated_at DESC"
        return rows_to_list(conn.execute(sql, params).fetchall())
    finally:
        conn.close()


@app.post("/api/projects")
async def create_project(payload: ProjectPayload):
    ts = now_iso()
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO projects (title, description, category, status, color, icon, progress, deadline, version_tag, notes_md, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.title.strip(),
                payload.description,
                payload.category,
                payload.status,
                payload.color,
                payload.icon,
                payload.progress,
                payload.deadline,
                payload.version_tag or "v1.0",
                payload.notes_md,
                ts,
                ts,
            ),
        )
        pid = cur.lastrowid
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone())
    finally:
        conn.close()


@app.get("/api/projects/{project_id}")
async def get_project_detail(project_id: int):
    conn = get_conn()
    try:
        proj = row_to_dict(
            conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        )
        if not proj:
            raise HTTPException(status_code=404, detail="Không tìm thấy dự án")
        proj["tasks"] = rows_to_list(
            conn.execute(
                "SELECT * FROM tasks WHERE project_id = ? ORDER BY order_index ASC, id DESC",
                (project_id,),
            ).fetchall()
        )
        proj["videos"] = rows_to_list(
            conn.execute(
                "SELECT * FROM videos WHERE project_id = ? ORDER BY id DESC",
                (project_id,),
            ).fetchall()
        )
        proj["files"] = rows_to_list(
            conn.execute(
                "SELECT * FROM files WHERE project_id = ? ORDER BY id DESC",
                (project_id,),
            ).fetchall()
        )
        return proj
    finally:
        conn.close()


@app.put("/api/projects/{project_id}")
async def update_project(project_id: int, payload: ProjectPayload):
    ts = now_iso()
    conn = get_conn()
    try:
        existing = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Không tìm thấy dự án")
        conn.execute(
            """
            UPDATE projects
            SET title = ?, description = ?, category = ?, status = ?, color = ?,
                icon = ?, progress = ?, deadline = ?, version_tag = ?, notes_md = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload.title.strip(),
                payload.description,
                payload.category,
                payload.status,
                payload.color,
                payload.icon,
                payload.progress,
                payload.deadline,
                payload.version_tag,
                payload.notes_md,
                ts,
                project_id,
            ),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
    finally:
        conn.close()


@app.post("/api/projects/{project_id}/archive")
async def toggle_archive_project(project_id: int):
    conn = get_conn()
    try:
        row = conn.execute("SELECT status FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy dự án")
        new_status = "active" if row["status"] == "archived" else "archived"
        conn.execute(
            "UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
            (new_status, now_iso(), project_id),
        )
        conn.commit()
        return {"id": project_id, "status": new_status}
    finally:
        conn.close()


@app.post("/api/projects/{project_id}/clone")
async def clone_evolve_project(project_id: int):
    """Creates a next-version evolution of an existing project, copying its task checklist structure & notes."""
    ts = now_iso()
    conn = get_conn()
    try:
        proj = row_to_dict(
            conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        )
        if not proj:
            raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

        old_ver = proj.get("version_tag") or "v1.0"
        new_ver = "v2.0"
        if old_ver.lower().startswith("v"):
            try:
                major = int(old_ver[1:].split(".")[0]) + 1
                new_ver = f"v{major}.0"
            except ValueError:
                new_ver = f"{old_ver}-tiep"

        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO projects (title, description, category, status, color, icon, progress, deadline, version_tag, parent_id, notes_md, created_at, updated_at)
            VALUES (?, ?, ?, 'active', ?, ?, 0, '', ?, ?, ?, ?, ?)
            """,
            (
                f"{proj['title']} ({new_ver})",
                proj["description"],
                proj["category"],
                proj["color"],
                proj["icon"],
                new_ver,
                project_id,
                proj["notes_md"],
                ts,
                ts,
            ),
        )
        new_pid = cur.lastrowid

        tasks = conn.execute(
            "SELECT title, description, priority, estimated_minutes, order_index FROM tasks WHERE project_id = ?",
            (project_id,),
        ).fetchall()
        for t in tasks:
            conn.execute(
                """
                INSERT INTO tasks (project_id, title, description, status, priority, estimated_minutes, order_index, created_at)
                VALUES (?, ?, ?, 'todo', ?, ?, ?, ?)
                """,
                (new_pid, t["title"], t["description"], t["priority"], t["estimated_minutes"], t["order_index"], ts),
            )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (new_pid,)).fetchone())
    finally:
        conn.close()


@app.delete("/api/projects/{project_id}")
async def delete_project(project_id: int):
    conn = get_conn()
    try:
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
        return {"deleted": True}
    finally:
        conn.close()


# -------------------------
# Tasks & Kanban Endpoints
# -------------------------
@app.get("/api/tasks")
async def list_tasks(
    project_id: Optional[int] = Query(None),
    status: str = Query("all"),
    priority: str = Query("all"),
):
    conn = get_conn()
    try:
        sql = """
            SELECT t.*, p.title AS project_title, p.color AS project_color
            FROM tasks t
            LEFT JOIN projects p ON p.id = t.project_id
            WHERE 1=1
        """
        params: List[Any] = []
        if project_id is not None:
            sql += " AND t.project_id = ?"
            params.append(project_id)
        if status != "all":
            sql += " AND t.status = ?"
            params.append(status)
        if priority != "all":
            sql += " AND t.priority = ?"
            params.append(priority)
        sql += """
            ORDER BY
                CASE t.status WHEN 'in_progress' THEN 1 WHEN 'todo' THEN 2 WHEN 'review' THEN 3 ELSE 4 END,
                CASE t.priority WHEN 'urgent' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END,
                t.id DESC
        """
        return rows_to_list(conn.execute(sql, params).fetchall())
    finally:
        conn.close()


@app.post("/api/tasks")
async def create_task_endpoint(payload: TaskPayload):
    ts = now_iso()
    conn = get_conn()
    try:
        cur = conn.cursor()
        comp_at = ts if payload.status == "done" else ""
        cur.execute(
            """
            INSERT INTO tasks (project_id, title, description, status, priority, due_at, remind_at, estimated_minutes, created_at, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.project_id,
                payload.title.strip(),
                payload.description,
                payload.status,
                payload.priority,
                payload.due_at,
                payload.remind_at or payload.due_at,
                payload.estimated_minutes,
                ts,
                comp_at,
            ),
        )
        tid = cur.lastrowid
        if payload.project_id:
            recalculate_project_progress(payload.project_id, conn=conn)
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (tid,)).fetchone())
    finally:
        conn.close()


@app.put("/api/tasks/{task_id}")
async def update_task_endpoint(task_id: int, payload: TaskPayload):
    ts = now_iso()
    conn = get_conn()
    try:
        old = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not old:
            raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ")
        comp_at = old["completed_at"]
        if payload.status == "done" and not comp_at:
            comp_at = ts
        elif payload.status != "done":
            comp_at = ""

        reset_notified = 0 if payload.due_at != old["due_at"] else old["notified"]
        reset_overdue = 0 if payload.due_at != old["due_at"] else old["overdue_notified"]

        conn.execute(
            """
            UPDATE tasks
            SET project_id = ?, title = ?, description = ?, status = ?, priority = ?,
                due_at = ?, remind_at = ?, notified = ?, overdue_notified = ?,
                estimated_minutes = ?, completed_at = ?
            WHERE id = ?
            """,
            (
                payload.project_id,
                payload.title.strip(),
                payload.description,
                payload.status,
                payload.priority,
                payload.due_at,
                payload.remind_at or payload.due_at,
                reset_notified,
                reset_overdue,
                payload.estimated_minutes,
                comp_at,
                task_id,
            ),
        )
        if old["project_id"]:
            recalculate_project_progress(old["project_id"], conn=conn)
        if payload.project_id and payload.project_id != old["project_id"]:
            recalculate_project_progress(payload.project_id, conn=conn)
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())
    finally:
        conn.close()


@app.delete("/api/tasks/{task_id}")
async def delete_task_endpoint(task_id: int):
    conn = get_conn()
    try:
        old = conn.execute("SELECT project_id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        if old and old["project_id"]:
            recalculate_project_progress(old["project_id"], conn=conn)
        conn.commit()
        return {"deleted": True}
    finally:
        conn.close()


# -------------------------
# Video Vault Endpoints
# -------------------------
@app.get("/api/videos")
async def list_videos(
    project_id: Optional[int] = Query(None),
    platform: str = Query("all"),
    search: str = Query(""),
):
    conn = get_conn()
    try:
        sql = """
            SELECT v.*, p.title AS project_title, p.color AS project_color,
                   (SELECT COUNT(*) FROM video_notes vn WHERE vn.video_id = v.id) AS note_count
            FROM videos v
            LEFT JOIN projects p ON p.id = v.project_id
            WHERE 1=1
        """
        params: List[Any] = []
        if project_id is not None:
            sql += " AND v.project_id = ?"
            params.append(project_id)
        if platform == "local":
            sql += " AND v.file_path != ''"
        elif platform != "all":
            sql += " AND v.platform = ?"
            params.append(platform)
        if search.strip():
            q = f"%{search.strip()}%"
            sql += " AND (v.title LIKE ? OR v.description LIKE ? OR v.tags LIKE ? OR v.ai_summary LIKE ?)"
            params.extend([q, q, q, q])
        sql += " ORDER BY v.id DESC"
        return rows_to_list(conn.execute(sql, params).fetchall())
    finally:
        conn.close()


@app.post("/api/videos/upload")
async def upload_video_file(
    file: UploadFile = File(...),
    title: str = Form(""),
    description: str = Form(""),
    project_id: Optional[str] = Form(None),
    tags: str = Form(""),
):
    orig_name = file.filename or "bai_hoc.mp4"
    safe_name = f"{uuid.uuid4().hex[:10]}_{sanitize_filename(orig_name)}"
    dest_path = VIDEOS_DIR / safe_name

    total_bytes = 0
    async with aiofiles.open(dest_path, "wb") as out_f:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total_bytes += len(chunk)
            await out_f.write(chunk)

    pid = int(project_id) if project_id and project_id.isdigit() else None
    final_title = title.strip() or Path(orig_name).stem
    mime = guess_video_mime(orig_name)

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO videos (project_id, title, description, source_type, platform, file_path, file_size, mime_type, tags, download_status, download_progress, created_at)
            VALUES (?, ?, ?, 'upload', 'local', ?, ?, ?, ?, 'ready', 100, ?)
            """,
            (pid, final_title, description, safe_name, total_bytes, mime, tags, now_iso()),
        )
        vid_id = cur.lastrowid
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM videos WHERE id = ?", (vid_id,)).fetchone())
    finally:
        conn.close()


@app.post("/api/videos/link")
async def add_external_video_link(payload: VideoLinkPayload):
    parsed = await parse_external_video_url(payload.url)
    final_title = (
        payload.title.strip()
        or parsed["title"]
        or f"Video {parsed['platform'].capitalize()}"
    )

    conn = get_conn()
    try:
        cur = conn.cursor()
        dl_status = "downloading" if payload.download_offline else "ready"
        dl_prog = 0.0 if payload.download_offline else 100.0
        cur.execute(
            """
            INSERT INTO videos (
                project_id, title, description, source_type, platform,
                source_url, embed_url, thumbnail_url, tags,
                download_status, download_progress, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.project_id,
                final_title,
                payload.description,
                parsed["source_type"],
                parsed["platform"],
                parsed["source_url"],
                parsed["embed_url"],
                parsed["thumbnail_url"],
                payload.tags,
                dl_status,
                dl_prog,
                now_iso(),
            ),
        )
        vid_id = cur.lastrowid
        conn.commit()
        record = row_to_dict(conn.execute("SELECT * FROM videos WHERE id = ?", (vid_id,)).fetchone())
    finally:
        conn.close()

    if payload.download_offline:
        start_ytdlp_download(vid_id, parsed["resolved_url"] or payload.url)

    return record


@app.post("/api/videos/{video_id}/download-offline")
async def trigger_offline_download(video_id: int):
    conn = get_conn()
    try:
        row = conn.execute("SELECT source_url FROM videos WHERE id = ?", (video_id,)).fetchone()
        if not row or not row["source_url"]:
            raise HTTPException(status_code=400, detail="Video này không có đường dẫn nguồn để tải.")
        url = row["source_url"]
    finally:
        conn.close()

    start_ytdlp_download(video_id, url)
    return {"started": True, "video_id": video_id}


@app.get("/api/videos/{video_id}")
async def get_video_detail(video_id: int):
    conn = get_conn()
    try:
        vid = row_to_dict(
            conn.execute(
                """
                SELECT v.*, p.title AS project_title
                FROM videos v
                LEFT JOIN projects p ON p.id = v.project_id
                WHERE v.id = ?
                """,
                (video_id,),
            ).fetchone()
        )
        if not vid:
            raise HTTPException(status_code=404, detail="Không tìm thấy video")
        vid["notes"] = rows_to_list(
            conn.execute(
                "SELECT * FROM video_notes WHERE video_id = ? ORDER BY timestamp_sec ASC, id ASC",
                (video_id,),
            ).fetchall()
        )
        return vid
    finally:
        conn.close()


@app.put("/api/videos/{video_id}")
async def update_video(video_id: int, payload: VideoUpdatePayload):
    conn = get_conn()
    try:
        cur_row = row_to_dict(
            conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
        )
        if not cur_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy video")

        updated = {
            "title": payload.title if payload.title is not None else cur_row["title"],
            "description": payload.description if payload.description is not None else cur_row["description"],
            "project_id": payload.project_id if payload.project_id is not None else cur_row["project_id"],
            "last_position_sec": payload.last_position_sec if payload.last_position_sec is not None else cur_row["last_position_sec"],
            "duration_sec": payload.duration_sec if payload.duration_sec is not None else cur_row["duration_sec"],
            "completed": payload.completed if payload.completed is not None else cur_row["completed"],
            "tags": payload.tags if payload.tags is not None else cur_row["tags"],
            "ai_summary": payload.ai_summary if payload.ai_summary is not None else cur_row["ai_summary"],
        }
        conn.execute(
            """
            UPDATE videos
            SET title = ?, description = ?, project_id = ?, last_position_sec = ?,
                duration_sec = ?, completed = ?, tags = ?, ai_summary = ?
            WHERE id = ?
            """,
            (
                updated["title"],
                updated["description"],
                updated["project_id"],
                updated["last_position_sec"],
                updated["duration_sec"],
                updated["completed"],
                updated["tags"],
                updated["ai_summary"],
                video_id,
            ),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone())
    finally:
        conn.close()


@app.get("/api/videos/{video_id}/stream")
async def stream_local_video(video_id: int, request: Request):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT file_path, mime_type FROM videos WHERE id = ?", (video_id,)
        ).fetchone()
    finally:
        conn.close()

    if not row or not row["file_path"]:
        raise HTTPException(status_code=404, detail="Video chưa có file lưu trữ trên ổ cứng.")
    fpath = VIDEOS_DIR / row["file_path"]
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy file video trên ổ đĩa.")

    file_size = fpath.stat().st_size
    range_header = request.headers.get("range")
    start, end, is_partial = parse_range_header(range_header, file_size)
    content_length = end - start + 1
    mime = row["mime_type"] or "video/mp4"

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
    }
    if is_partial:
        headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
        return StreamingResponse(
            iter_video_range(fpath, start, end),
            status_code=206,
            media_type=mime,
            headers=headers,
        )
    return StreamingResponse(
        iter_video_range(fpath, 0, file_size - 1),
        status_code=200,
        media_type=mime,
        headers=headers,
    )


@app.get("/api/videos/{video_id}/file")
async def download_video_attachment(video_id: int):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT title, file_path, mime_type FROM videos WHERE id = ?", (video_id,)
        ).fetchone()
    finally:
        conn.close()
    if not row or not row["file_path"]:
        raise HTTPException(status_code=404, detail="Video chưa có file offline.")
    fpath = VIDEOS_DIR / row["file_path"]
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="File không tồn tại.")
    ext = fpath.suffix or ".mp4"
    dl_name = sanitize_filename(row["title"]) + ext
    return FileResponse(fpath, media_type=row["mime_type"] or "video/mp4", filename=dl_name)


@app.post("/api/videos/{video_id}/notes")
async def add_video_note(video_id: int, payload: VideoNotePayload):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO video_notes (video_id, timestamp_sec, content, created_at) VALUES (?, ?, ?, ?)",
            (video_id, max(0.0, payload.timestamp_sec), payload.content.strip(), now_iso()),
        )
        nid = cur.lastrowid
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM video_notes WHERE id = ?", (nid,)).fetchone())
    finally:
        conn.close()


@app.delete("/api/video-notes/{note_id}")
async def delete_video_note(note_id: int):
    conn = get_conn()
    try:
        conn.execute("DELETE FROM video_notes WHERE id = ?", (note_id,))
        conn.commit()
        return {"deleted": True}
    finally:
        conn.close()


@app.post("/api/videos/{video_id}/ai-summarize")
async def ai_summarize_video(video_id: int):
    summary = await summarize_video_with_gemini(video_id)
    return {"video_id": video_id, "ai_summary": summary}


@app.delete("/api/videos/{video_id}")
async def delete_video(video_id: int):
    conn = get_conn()
    try:
        row = conn.execute("SELECT file_path FROM videos WHERE id = ?", (video_id,)).fetchone()
        conn.execute("DELETE FROM videos WHERE id = ?", (video_id,))
        conn.commit()
    finally:
        conn.close()

    if row and row["file_path"]:
        fpath = VIDEOS_DIR / row["file_path"]
        if fpath.exists():
            try:
                fpath.unlink()
            except Exception:
                pass
    return {"deleted": True}


# -------------------------
# File Vault Endpoints
# -------------------------
@app.get("/api/files")
async def list_files(
    project_id: Optional[int] = Query(None),
    category: str = Query("all"),
    search: str = Query(""),
):
    conn = get_conn()
    try:
        sql = """
            SELECT f.*, p.title AS project_title, p.color AS project_color
            FROM files f
            LEFT JOIN projects p ON p.id = f.project_id
            WHERE 1=1
        """
        params: List[Any] = []
        if project_id is not None:
            sql += " AND f.project_id = ?"
            params.append(project_id)
        if category != "all":
            sql += " AND f.category = ?"
            params.append(category)
        if search.strip():
            q = f"%{search.strip()}%"
            sql += " AND (f.name LIKE ? OR f.original_name LIKE ? OR f.description LIKE ? OR f.file_ext LIKE ?)"
            params.extend([q, q, q, q])
        sql += " ORDER BY f.id DESC"
        return rows_to_list(conn.execute(sql, params).fetchall())
    finally:
        conn.close()


@app.post("/api/files/upload")
async def upload_project_file(
    file: UploadFile = File(...),
    name: str = Form(""),
    project_id: Optional[str] = Form(None),
    version_note: str = Form("v1.0"),
    description: str = Form(""),
):
    orig_name = file.filename or "tai_lieu"
    ext = Path(orig_name).suffix.lower()
    safe_stored = f"{uuid.uuid4().hex[:10]}_{sanitize_upload_name(orig_name)}"
    dest_path = FILES_DIR / safe_stored

    total_bytes = 0
    async with aiofiles.open(dest_path, "wb") as out_f:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total_bytes += len(chunk)
            await out_f.write(chunk)

    cat = detect_file_category(orig_name)
    mime = detect_mime_type(orig_name)
    display_name = name.strip() or orig_name
    pid = int(project_id) if project_id and project_id.isdigit() else None

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO files (project_id, name, original_name, file_path, file_ext, mime_type, file_size, category, version_note, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pid,
                display_name,
                orig_name,
                safe_stored,
                ext,
                mime,
                total_bytes,
                cat,
                version_note or "v1.0",
                description,
                now_iso(),
            ),
        )
        fid = cur.lastrowid
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM files WHERE id = ?", (fid,)).fetchone())
    finally:
        conn.close()


@app.get("/api/files/{file_id}/preview")
async def preview_project_file(file_id: int):
    conn = get_conn()
    try:
        row = row_to_dict(conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone())
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy file")
    fpath = FILES_DIR / row["file_path"]
    preview_data = build_file_preview(fpath, row["file_ext"], row["category"])
    return {"file": row, "preview": preview_data}


@app.get("/api/files/{file_id}/raw")
async def serve_raw_file(file_id: int, download: bool = Query(False)):
    conn = get_conn()
    try:
        row = row_to_dict(conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone())
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy file")
    fpath = FILES_DIR / row["file_path"]
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="File không tồn tại trên ổ đĩa")

    if download:
        return FileResponse(
            fpath,
            media_type="application/octet-stream",
            filename=row["original_name"],
        )
    return FileResponse(fpath, media_type=row["mime_type"] or "application/octet-stream")


@app.put("/api/files/{file_id}")
async def update_file_metadata(file_id: int, payload: FileUpdatePayload):
    conn = get_conn()
    try:
        cur_row = row_to_dict(conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone())
        if not cur_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy file")
        conn.execute(
            """
            UPDATE files
            SET name = ?, project_id = ?, version_note = ?, description = ?, category = ?
            WHERE id = ?
            """,
            (
                payload.name if payload.name is not None else cur_row["name"],
                payload.project_id if payload.project_id is not None else cur_row["project_id"],
                payload.version_note if payload.version_note is not None else cur_row["version_note"],
                payload.description if payload.description is not None else cur_row["description"],
                payload.category if payload.category is not None else cur_row["category"],
                file_id,
            ),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone())
    finally:
        conn.close()


@app.delete("/api/files/{file_id}")
async def delete_project_file(file_id: int):
    conn = get_conn()
    try:
        row = conn.execute("SELECT file_path FROM files WHERE id = ?", (file_id,)).fetchone()
        conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
        conn.commit()
    finally:
        conn.close()
    if row and row["file_path"]:
        fpath = FILES_DIR / row["file_path"]
        if fpath.exists():
            try:
                fpath.unlink()
            except Exception:
                pass
    return {"deleted": True}


# -------------------------
# Study Logs & Pomodoro
# -------------------------
@app.post("/api/study-logs")
async def log_study_session(payload: StudyLogPayload):
    conn = get_conn()
    try:
        today_str = datetime.now().strftime("%Y-%m-%d")
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO study_logs (project_id, log_date, minutes, activity_type, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (payload.project_id, today_str, max(1, payload.minutes), payload.activity_type, payload.note, now_iso()),
        )
        lid = cur.lastrowid
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM study_logs WHERE id = ?", (lid,)).fetchone())
    finally:
        conn.close()


# -------------------------
# Notifications & Device Push
# -------------------------
@app.get("/api/notifications")
async def list_notifications():
    conn = get_conn()
    try:
        return rows_to_list(
            conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT 50").fetchall()
        )
    finally:
        conn.close()


@app.get("/api/notifications/pending-os")
async def poll_pending_os_notifications():
    """Returns newly created notifications not yet displayed on the browser/PWA OS notification bar."""
    check_due_tasks_once()
    conn = get_conn()
    try:
        rows = rows_to_list(
            conn.execute(
                "SELECT * FROM notifications WHERE pushed_os = 0 ORDER BY id ASC LIMIT 10"
            ).fetchall()
        )
        if rows:
            ids = [r["id"] for r in rows]
            placeholders = ",".join("?" for _ in ids)
            conn.execute(
                f"UPDATE notifications SET pushed_os = 1 WHERE id IN ({placeholders})",
                ids,
            )
            conn.commit()
        return rows
    finally:
        conn.close()


@app.post("/api/notifications/test")
async def trigger_test_notification():
    notif = create_notification(
        title="🔔 Thông báo từ Trạm Học Tập AI",
        body="Tuyệt vời! Thông báo bật lên trên thanh thông báo thiết bị đã hoạt động.",
        level="success",
        link_tab="dashboard",
    )
    return notif


@app.post("/api/notifications/read-all")
async def mark_all_notifications_read():
    conn = get_conn()
    try:
        conn.execute("UPDATE notifications SET is_read = 1")
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.post("/api/notifications/{notif_id}/read")
async def mark_notification_read(notif_id: int):
    conn = get_conn()
    try:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


# -------------------------
# Gemini AI Agent Endpoints
# -------------------------
@app.get("/api/ai/history")
async def get_ai_chat_history(session_id: str = Query("default")):
    conn = get_conn()
    try:
        rows = rows_to_list(
            conn.execute(
                "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY id ASC LIMIT 100",
                (session_id,),
            ).fetchall()
        )
        for r in rows:
            try:
                r["actions"] = json.loads(r.get("actions_json") or "[]")
            except Exception:
                r["actions"] = []
        return rows
    finally:
        conn.close()


@app.post("/api/ai/chat")
async def ai_agent_chat(payload: ChatPayload):
    if not payload.message.strip():
        raise HTTPException(status_code=400, detail="Tin nhắn trống")
    return await chat_with_gemini_agent(payload.message, payload.session_id)


@app.delete("/api/ai/history")
async def clear_ai_chat_history(session_id: str = Query("default")):
    conn = get_conn()
    try:
        conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
        conn.commit()
        return {"cleared": True}
    finally:
        conn.close()


# -------------------------
# Settings & Portable Backup
# -------------------------
@app.get("/api/settings")
async def get_all_settings():
    conn = get_conn()
    try:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        data = {r["key"]: r["value"] for r in rows}
    finally:
        conn.close()

    raw_key = data.get("gemini_api_key", "")
    data["has_gemini_key"] = bool(raw_key.strip())
    if raw_key and len(raw_key) > 8:
        data["gemini_api_key_masked"] = f"{raw_key[:4]}...{raw_key[-4:]}"
    else:
        data["gemini_api_key_masked"] = ""
    # Do not leak full raw key over GET
    data["gemini_api_key"] = ""
    return data


@app.put("/api/settings")
async def update_settings_endpoint(payload: SettingsUpdatePayload):
    for k, v in payload.settings.items():
        if k == "gemini_api_key" and (v is None or str(v).strip() == ""):
            # Only clear key if explicitly passed "__CLEAR__"
            continue
        if k == "gemini_api_key" and str(v).strip() == "__CLEAR__":
            set_setting("gemini_api_key", "")
            continue
        set_setting(k, str(v))
    return {"saved": True}


@app.get("/api/backup/export")
async def export_portable_backup():
    """Exports the SQLite database & JSON snapshot as a portable ZIP for transferring to other devices."""
    buf = io.BytesIO()
    ts_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if DB_PATH.exists():
            zf.write(DB_PATH, arcname="learning_hub.db")
        # Include uploaded non-video project files under 50MB total for quick portability
        total_added = 0
        for f in FILES_DIR.glob("*"):
            if f.is_file() and f.name != ".gitkeep":
                sz = f.stat().st_size
                if total_added + sz <= 50 * 1024 * 1024:
                    zf.write(f, arcname=f"files/{f.name}")
                    total_added += sz

    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="Sao_Luu_Hoc_Tap_AI_{ts_str}.zip"'
        },
    )


@app.post("/api/backup/import")
async def import_portable_backup(file: UploadFile = File(...)):
    raw = await file.read()
    try:
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            names = zf.namelist()
            if "learning_hub.db" not in names:
                raise HTTPException(status_code=400, detail="File ZIP không chứa cơ sở dữ liệu learning_hub.db")
            backup_copy = BACKUPS_DIR / f"pre_import_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            if DB_PATH.exists():
                shutil.copy2(DB_PATH, backup_copy)
            with open(DB_PATH, "wb") as out_db:
                out_db.write(zf.read("learning_hub.db"))
            for item in names:
                if item.startswith("files/") and not item.endswith("/"):
                    fname = Path(item).name
                    (FILES_DIR / fname).write_bytes(zf.read(item))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="File tải lên không phải định dạng ZIP hợp lệ.")
    return {"imported": True}


@app.post("/api/backup/reset-data")
async def reset_all_workspace_data():
    conn = get_conn()
    try:
        conn.executescript(
            """
            DELETE FROM video_notes;
            DELETE FROM videos;
            DELETE FROM files;
            DELETE FROM tasks;
            DELETE FROM projects;
            DELETE FROM study_logs;
            DELETE FROM notifications;
            DELETE FROM chat_messages;
            """
        )
        conn.commit()
    finally:
        conn.close()
    return {"reset": True}


# Mount static assets
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
