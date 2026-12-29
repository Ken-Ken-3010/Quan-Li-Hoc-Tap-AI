import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .database import (
    get_conn,
    get_setting,
    now_iso,
    recalculate_project_progress,
    rows_to_list,
)
from .notification_service import create_notification

FREE_GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
]

GEMINI_TOOLS = [
    {
        "functionDeclarations": [
            {
                "name": "create_project",
                "description": "Tạo một dự án học tập hoặc thiết kế mới cho người dùng.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "title": {"type": "STRING", "description": "Tên dự án"},
                        "category": {
                            "type": "STRING",
                            "description": "Nhóm dự án, ví dụ: 'CAD / Inventor', '3ds Max / Nội thất', 'CNC / Gia công', 'Ngoại ngữ (Trung - Anh)', 'Lập trình & Công nghệ'",
                        },
                        "description": {"type": "STRING", "description": "Mô tả mục tiêu dự án"},
                        "deadline": {"type": "STRING", "description": "Hạn hoàn thành dạng YYYY-MM-DD (nếu có)"},
                    },
                    "required": ["title"],
                },
            },
            {
                "name": "create_task",
                "description": "Tạo một tác vụ / công việc cần làm, có thể gắn vào dự án, đặt mức độ ưu tiên và thời hạn nhắc việc.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "title": {"type": "STRING", "description": "Tên tác vụ cần làm"},
                        "project_id": {"type": "INTEGER", "description": "ID dự án liên quan (nếu có)"},
                        "priority": {
                            "type": "STRING",
                            "description": "Mức ưu tiên: 'low', 'medium', 'high', hoặc 'urgent'",
                        },
                        "due_at": {
                            "type": "STRING",
                            "description": "Thời hạn dạng YYYY-MM-DDTHH:MM (ví dụ 2026-12-30T20:00)",
                        },
                        "estimated_minutes": {
                            "type": "INTEGER",
                            "description": "Thời lượng dự kiến tính bằng phút (mặc định 30)",
                        },
                        "description": {"type": "STRING", "description": "Ghi chú chi tiết"},
                    },
                    "required": ["title"],
                },
            },
            {
                "name": "batch_create_study_tasks",
                "description": "Chia nhỏ mục tiêu lớn thành danh sách nhiều tác vụ học tập / triển khai theo lộ trình.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "project_id": {"type": "INTEGER", "description": "ID dự án"},
                        "tasks": {
                            "type": "ARRAY",
                            "description": "Danh sách các tác vụ",
                            "items": {
                                "type": "OBJECT",
                                "properties": {
                                    "title": {"type": "STRING"},
                                    "priority": {"type": "STRING"},
                                    "due_at": {"type": "STRING"},
                                    "estimated_minutes": {"type": "INTEGER"},
                                },
                                "required": ["title"],
                            },
                        },
                    },
                    "required": ["tasks"],
                },
            },
            {
                "name": "update_task_status",
                "description": "Cập nhật trạng thái của một tác vụ theo ID ('todo', 'in_progress', 'review', 'done').",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "task_id": {"type": "INTEGER", "description": "ID tác vụ"},
                        "status": {
                            "type": "STRING",
                            "description": "Trạng thái mới: 'todo', 'in_progress', 'review', hoặc 'done'",
                        },
                    },
                    "required": ["task_id", "status"],
                },
            },
            {
                "name": "trigger_device_notification",
                "description": "Bắn thông báo bật lên trực tiếp trên thanh thông báo thiết bị cho việc quan trọng.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "title": {"type": "STRING", "description": "Tiêu đề thông báo ngắn gọn"},
                        "body": {"type": "STRING", "description": "Nội dung thông báo"},
                        "level": {
                            "type": "STRING",
                            "description": "Mức độ: 'info', 'warning', 'urgent', 'success'",
                        },
                    },
                    "required": ["title", "body"],
                },
            },
        ]
    }
]


def _build_workspace_context() -> str:
    conn = get_conn()
    try:
        projects = rows_to_list(
            conn.execute(
                "SELECT id, title, category, status, progress, deadline FROM projects WHERE status != 'archived' ORDER BY updated_at DESC LIMIT 15"
            ).fetchall()
        )
        tasks = rows_to_list(
            conn.execute(
                """
                SELECT t.id, t.title, t.status, t.priority, t.due_at, p.title AS project_title
                FROM tasks t
                LEFT JOIN projects p ON p.id = t.project_id
                WHERE t.status != 'done'
                ORDER BY CASE t.priority WHEN 'urgent' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END, t.due_at ASC
                LIMIT 20
                """
            ).fetchall()
        )
        videos = rows_to_list(
            conn.execute(
                "SELECT id, title, platform, completed FROM videos ORDER BY id DESC LIMIT 10"
            ).fetchall()
        )
        today_str = datetime.now().strftime("%Y-%m-%d")
        today_mins = conn.execute(
            "SELECT COALESCE(SUM(minutes), 0) FROM study_logs WHERE log_date = ?",
            (today_str,),
        ).fetchone()[0]
    finally:
        conn.close()

    goal = get_setting("daily_goal_minutes", "90")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M (%A)")
    return (
        f"Thời gian hiện tại: {now_str}\n"
        f"Tiến độ học hôm nay: {today_mins}/{goal} phút.\n"
        f"Danh sách Dự án đang mở ({len(projects)}): {json.dumps(projects, ensure_ascii=False)}\n"
        f"Danh sách Tác vụ chưa xong ({len(tasks)}): {json.dumps(tasks, ensure_ascii=False)}\n"
        f"Video bài học gần đây ({len(videos)}): {json.dumps(videos, ensure_ascii=False)}"
    )


def _execute_tool_call(name: str, args: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    ts = now_iso()
    conn = get_conn()
    try:
        if name == "create_project":
            title = (args.get("title") or "Dự án mới").strip()
            category = (args.get("category") or "Khác").strip()
            desc = (args.get("description") or "").strip()
            deadline = (args.get("deadline") or "").strip()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO projects (title, description, category, status, color, icon, progress, deadline, version_tag, created_at, updated_at)
                VALUES (?, ?, ?, 'active', '#6366f1', 'folder-kanban', 0, ?, 'v1.0', ?, ?)
                """,
                (title, desc, category, deadline, ts, ts),
            )
            pid = cur.lastrowid
            conn.commit()
            return (
                {"success": True, "project_id": pid, "title": title},
                f"Đã tạo dự án #{pid}: {title}",
            )

        if name == "create_task":
            title = (args.get("title") or "Tác vụ mới").strip()
            pid = args.get("project_id")
            prio = args.get("priority") or "medium"
            if prio not in ("low", "medium", "high", "urgent"):
                prio = "medium"
            due_at = (args.get("due_at") or "").strip()
            est = int(args.get("estimated_minutes") or 30)
            desc = (args.get("description") or "").strip()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO tasks (project_id, title, description, status, priority, due_at, remind_at, estimated_minutes, created_at)
                VALUES (?, ?, ?, 'todo', ?, ?, ?, ?, ?)
                """,
                (pid, title, desc, prio, due_at, due_at, est, ts),
            )
            tid = cur.lastrowid
            if pid:
                recalculate_project_progress(int(pid), conn=conn)
            conn.commit()
            return (
                {"success": True, "task_id": tid, "title": title},
                f"Đã thêm tác vụ #{tid}: {title}",
            )

        if name == "batch_create_study_tasks":
            pid = args.get("project_id")
            tasks_list = args.get("tasks") or []
            created_ids = []
            cur = conn.cursor()
            for idx, item in enumerate(tasks_list):
                t_title = (item.get("title") or "").strip()
                if not t_title:
                    continue
                prio = item.get("priority") or "medium"
                if prio not in ("low", "medium", "high", "urgent"):
                    prio = "medium"
                due_at = (item.get("due_at") or "").strip()
                est = int(item.get("estimated_minutes") or 30)
                cur.execute(
                    """
                    INSERT INTO tasks (project_id, title, status, priority, due_at, remind_at, estimated_minutes, order_index, created_at)
                    VALUES (?, ?, 'todo', ?, ?, ?, ?, ?, ?)
                    """,
                    (pid, t_title, prio, due_at, due_at, est, idx, ts),
                )
                created_ids.append(cur.lastrowid)
            if pid:
                recalculate_project_progress(int(pid), conn=conn)
            conn.commit()
            return (
                {"success": True, "count": len(created_ids), "task_ids": created_ids},
                f"Đã tạo lộ trình gồm {len(created_ids)} tác vụ",
            )

        if name == "update_task_status":
            tid = int(args.get("task_id", 0))
            st = args.get("status", "done")
            if st not in ("todo", "in_progress", "review", "done"):
                st = "done"
            comp_at = ts if st == "done" else ""
            row = conn.execute("SELECT project_id, title FROM tasks WHERE id = ?", (tid,)).fetchone()
            if not row:
                return ({"success": False, "error": "Không tìm thấy tác vụ"}, f"Không tìm thấy tác vụ #{tid}")
            conn.execute(
                "UPDATE tasks SET status = ?, completed_at = ? WHERE id = ?",
                (st, comp_at, tid),
            )
            if row["project_id"]:
                recalculate_project_progress(row["project_id"], conn=conn)
            conn.commit()
            return (
                {"success": True, "task_id": tid, "status": st},
                f"Đã chuyển tác vụ \"{row['title']}\" sang {st}",
            )

        if name == "trigger_device_notification":
            n_title = args.get("title") or "Thông báo từ AI Agent"
            n_body = args.get("body") or ""
            lvl = args.get("level") or "info"
            notif = create_notification(n_title, n_body, level=lvl, link_tab="dashboard")
            return (
                {"success": True, "notification_id": notif["id"]},
                f"Đã đẩy thông báo lên thiết bị: {n_title}",
            )

        return ({"success": False, "error": f"Unknown tool {name}"}, f"Công cụ không xác định: {name}")
    finally:
        conn.close()


def _offline_fallback_agent(user_message: str) -> Tuple[str, List[str]]:
    """
    Provides instant task management & workspace summary even before the user pastes their free Gemini API key.
    """
    msg = user_message.strip()
    lower = msg.lower()
    actions: List[str] = []

    if lower.startswith(("tạo dự án:", "tao du an:", "/duan ")):
        title = msg.split(":", 1)[-1].strip() if ":" in msg else msg[6:].strip()
        _, label = _execute_tool_call("create_project", {"title": title or "Dự án mới"})
        actions.append(label)
        return (f"Tôi đã tạo ngay cho bạn: **{title}**.\n\n*(Mẹo: Dán khóa Gemini API miễn phí trong mục **Cài đặt** để tôi có thể tự động lập lộ trình học, tóm tắt video và cố vấn CAD/CNC/Ngoại ngữ chuyên sâu!)*", actions)

    if lower.startswith(("thêm việc:", "them viec:", "tạo việc:", "/viec ")):
        title = msg.split(":", 1)[-1].strip() if ":" in msg else msg[6:].strip()
        due = (datetime.now() + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M")
        _, label = _execute_tool_call("create_task", {"title": title or "Tác vụ mới", "priority": "high", "due_at": due})
        actions.append(label)
        return (f"Đã thêm tác vụ ưu tiên cao: **{title}** (hạn {due.replace('T', ' ')}).", actions)

    if "thông báo" in lower and ("thử" in lower or "test" in lower):
        _, label = _execute_tool_call(
            "trigger_device_notification",
            {
                "title": "🔔 Kiểm tra thông báo từ AI Agent",
                "body": "Hệ thống thông báo trên thanh thiết bị đang hoạt động tốt!",
                "level": "success",
            },
        )
        actions.append(label)
        return ("Tôi vừa bắn một thông báo thử nghiệm lên thanh thông báo thiết bị của bạn!", actions)

    # Default smart overview
    conn = get_conn()
    try:
        p_count = conn.execute("SELECT COUNT(*) FROM projects WHERE status = 'active'").fetchone()[0]
        urgent_rows = rows_to_list(
            conn.execute(
                "SELECT title, priority, due_at FROM tasks WHERE status != 'done' ORDER BY CASE priority WHEN 'urgent' THEN 1 WHEN 'high' THEN 2 ELSE 3 END LIMIT 4"
            ).fetchall()
        )
    finally:
        conn.close()

    task_lines = "\n".join(
        f"- **[{r['priority'].upper()}]** {r['title']}" + (f" *(hạn: {r['due_at'].replace('T', ' ')})*" if r["due_at"] else "")
        for r in urgent_rows
    ) or "- Hiện không có tác vụ tồn đọng nào!"

    reply = (
        f"### Trạng thái học tập & dự án hiện tại\n"
        f"Bạn đang có **{p_count} dự án đang mở**. Các việc ưu tiên tiếp theo:\n"
        f"{task_lines}\n\n"
        f"---\n"
        f"🔑 **Chưa kết nối khóa Gemini API miễn phí:**\n"
        f"1. Bấm nút **Cài đặt (⚙️)** ở thanh bên trái → bấm link mở **Google AI Studio** để lấy API Key miễn phí trong 10 giây.\n"
        f"2. Dán khóa vào và bấm **Lưu**. Sau đó tôi có thể tự động chia nhỏ dự án, lên lịch nhắc việc, tóm tắt video bài học, giải đáp AutoCAD / Inventor / CNC / Tiếng Trung / Tiếng Anh & Lập trình!\n\n"
        f"*Ngay lúc này ở chế độ Offline, bạn vẫn có thể gõ nhanh: `Tạo dự án: Tên dự án`, `Thêm việc: Tên công việc`, hoặc `Gửi thông báo thử`.*"
    )
    return reply, actions


async def chat_with_gemini_agent(user_message: str, session_id: str = "default") -> Dict[str, Any]:
    api_key = (get_setting("gemini_api_key", "") or os.getenv("GEMINI_API_KEY", "")).strip()
    preferred_model = (get_setting("gemini_model", "gemini-2.5-flash") or "gemini-2.5-flash").strip()

    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO chat_messages (session_id, role, content, actions_json, created_at) VALUES (?, 'user', ?, '[]', ?)",
            (session_id, user_message, now_iso()),
        )
        conn.commit()
        recent_rows = rows_to_list(
            conn.execute(
                "SELECT role, content FROM chat_messages WHERE session_id = ? ORDER BY id DESC LIMIT 10",
                (session_id,),
            ).fetchall()
        )
    finally:
        conn.close()

    recent_rows.reverse()

    if not api_key:
        reply_text, actions = _offline_fallback_agent(user_message)
        _save_assistant_message(session_id, reply_text, actions)
        return {"reply": reply_text, "actions": actions, "mode": "offline"}

    system_instruction = (
        "Bạn là AI Agent Quản lí Học tập & Dự án cá nhân thông minh. "
        "Người dùng làm thiết kế kỹ thuật (AutoCAD, Autodesk Inventor, 3ds Max, nội thất), lập trình gia công CNC (G-code), "
        "đang học tiếng Trung, tiếng Anh và tự học lập trình. "
        "Hãy giao tiếp bằng tiếng Việt ngắn gọn, rõ ràng, thực tế, dễ hiểu. "
        "Khi người dùng yêu cầu tạo dự án, thêm việc, lên kế hoạch học, đánh dấu hoàn thành hoặc gửi thông báo, "
        "HÃY GỌI CÔNG CỤ (function call) tương ứng để thực thi trực tiếp vào hệ thống thay vì chỉ trả lời lý thuyết.\n\n"
        + _build_workspace_context()
    )

    contents: List[Dict[str, Any]] = []
    for r in recent_rows[:-1]:
        role = "user" if r["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": r["content"]}]})
    contents.append({"role": "user", "parts": [{"text": user_message}]})

    models_to_try = [preferred_model] + [m for m in FREE_GEMINI_MODELS if m != preferred_model]
    actions_taken: List[str] = []
    last_error = ""

    async with httpx.AsyncClient(timeout=35.0) as client:
        for model_name in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            working_contents = list(contents)
            try:
                for _round in range(3):
                    payload = {
                        "systemInstruction": {"parts": [{"text": system_instruction}]},
                        "contents": working_contents,
                        "tools": GEMINI_TOOLS,
                        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 2048},
                    }
                    resp = await client.post(url, params={"key": api_key}, json=payload)
                    if resp.status_code in (404, 429, 503):
                        last_error = f"Model {model_name} HTTP {resp.status_code}"
                        break
                    if resp.status_code != 200:
                        err_detail = resp.text[:250]
                        last_error = f"Lỗi Gemini API ({resp.status_code}): {err_detail}"
                        break

                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        last_error = "Gemini không trả về nội dung."
                        break

                    model_content = candidates[0].get("content") or {}
                    parts = model_content.get("parts") or []
                    fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]

                    if not fn_calls:
                        text_parts = [p.get("text", "") for p in parts if "text" in p]
                        final_reply = "\n".join(text_parts).strip() or "Đã hoàn tất yêu cầu của bạn."
                        _save_assistant_message(session_id, final_reply, actions_taken)
                        return {
                            "reply": final_reply,
                            "actions": actions_taken,
                            "mode": model_name,
                        }

                    # Execute tool calls and send functionResponse back to Gemini
                    working_contents.append({"role": "model", "parts": parts})
                    fn_response_parts = []
                    for fc in fn_calls:
                        fn_name = fc.get("name", "")
                        fn_args = fc.get("args") or {}
                        result_obj, action_label = _execute_tool_call(fn_name, fn_args)
                        actions_taken.append(action_label)
                        fn_response_parts.append(
                            {
                                "functionResponse": {
                                    "name": fn_name,
                                    "response": result_obj,
                                }
                            }
                        )
                    working_contents.append({"role": "user", "parts": fn_response_parts})
                else:
                    final_reply = "Tôi đã thực hiện các thao tác cập nhật vào hệ thống cho bạn."
                    _save_assistant_message(session_id, final_reply, actions_taken)
                    return {"reply": final_reply, "actions": actions_taken, "mode": model_name}
            except Exception as exc:
                last_error = str(exc)
                continue

    fallback_msg = (
        f"⚠️ Không thể kết nối tới Gemini API ({last_error}). "
        f"Bạn hãy kiểm tra lại API Key miễn phí trong mục **Cài đặt** hoặc kết nối mạng nhé."
    )
    _save_assistant_message(session_id, fallback_msg, actions_taken)
    return {"reply": fallback_msg, "actions": actions_taken, "mode": "error"}


async def summarize_video_with_gemini(video_id: int) -> str:
    conn = get_conn()
    try:
        video = conn.execute(
            """
            SELECT v.*, p.title AS project_title, p.category AS project_category
            FROM videos v
            LEFT JOIN projects p ON p.id = v.project_id
            WHERE v.id = ?
            """,
            (video_id,),
        ).fetchone()
        if not video:
            return "Không tìm thấy video."
        notes = rows_to_list(
            conn.execute(
                "SELECT timestamp_sec, content FROM video_notes WHERE video_id = ? ORDER BY timestamp_sec ASC",
                (video_id,),
            ).fetchall()
        )
    finally:
        conn.close()

    api_key = (get_setting("gemini_api_key", "") or os.getenv("GEMINI_API_KEY", "")).strip()
    notes_str = "\n".join(
        f"- [{int(n['timestamp_sec']//60):02d}:{int(n['timestamp_sec']%60):02d}] {n['content']}"
        for n in notes
    ) or "(Chưa có ghi chú mốc thời gian)"

    if not api_key:
        summary = (
            f"### Tóm tắt nhanh: {video['title']}\n"
            f"- **Dự án:** {video['project_title'] or 'Chung'}\n"
            f"- **Nguồn:** {video['platform'].upper()}\n"
            f"- **Các điểm đã ghi chú:**\n{notes_str}\n\n"
            f"*(Dán khóa Gemini API miễn phí trong Cài đặt để AI phân tích sâu và gợi ý bài tập thực hành tự động)*"
        )
    else:
        prompt = (
            f"Hãy tạo bản tóm tắt kiến thức trọng tâm, danh sách ý chính dễ ôn tập và 3 gợi ý thực hành ngắn gọn bằng tiếng Việt "
            f"cho bài học video sau:\n"
            f"- Tiêu đề video: {video['title']}\n"
            f"- Mô tả: {video['description'] or 'Không có'}\n"
            f"- Thuộc dự án: {video['project_title'] or 'Tự học'} ({video['project_category'] or 'Tổng hợp'})\n"
            f"- Nguồn: {video['source_url'] or 'Video tải lên'}\n"
            f"- Ghi chú theo mốc thời gian của người học:\n{notes_str}"
        )
        summary = ""
        model_name = get_setting("gemini_model", "gemini-2.5-flash") or "gemini-2.5-flash"
        async with httpx.AsyncClient(timeout=25.0) as client:
            for m in [model_name] + [x for x in FREE_GEMINI_MODELS if x != model_name]:
                try:
                    r = await client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                        params={"key": api_key},
                        json={"contents": [{"parts": [{"text": prompt}]}]},
                    )
                    if r.status_code == 200:
                        cands = r.json().get("candidates") or []
                        if cands:
                            parts = cands[0].get("content", {}).get("parts", [])
                            summary = "\n".join(p.get("text", "") for p in parts).strip()
                            if summary:
                                break
                except Exception:
                    continue
        if not summary:
            summary = "Chưa thể gọi Gemini API lúc này. Hãy kiểm tra lại khóa API trong Cài đặt."

    conn = get_conn()
    try:
        conn.execute("UPDATE videos SET ai_summary = ? WHERE id = ?", (summary, video_id))
        conn.commit()
    finally:
        conn.close()
    return summary


def _save_assistant_message(session_id: str, content: str, actions: List[str]) -> None:
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO chat_messages (session_id, role, content, actions_json, created_at) VALUES (?, 'assistant', ?, ?, ?)",
            (session_id, content, json.dumps(actions, ensure_ascii=False), now_iso()),
        )
        conn.commit()
    finally:
        conn.close()
