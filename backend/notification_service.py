import asyncio
import os
import platform
import subprocess
import threading
from datetime import datetime, timedelta
from typing import Any, Dict, List

from .database import get_conn, get_setting, now_iso, rows_to_list


def send_windows_native_toast(title: str, body: str) -> None:
    """
    Fires a native Windows 10/11 Action Center Toast Notification in the background
    so the user sees popups on the Windows notification bar even if the browser is minimized.
    Safe no-op on non-Windows platforms or headless test runs.
    """
    if platform.system() != "Windows":
        return
    if os.getenv("DISABLE_NATIVE_TOAST", "") == "1":
        return
    if get_setting("os_notifications_enabled", "true").lower() != "true":
        return

    def _worker() -> None:
        safe_title = title.replace("'", "''").replace('"', "").replace("\n", " ")[:90]
        safe_body = body.replace("'", "''").replace('"', "").replace("\n", " ")[:180]
        ps_script = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
            "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null; "
            "$template = [Windows.UI.Notifications.ToastTemplateType]::ToastText02; "
            "$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent($template); "
            "$texts = $xml.GetElementsByTagName('text'); "
            f"$texts.Item(0).AppendChild($xml.CreateTextNode('{safe_title}')) > $null; "
            f"$texts.Item(1).AppendChild($xml.CreateTextNode('{safe_body}')) > $null; "
            "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Trạm Học Tập AI').Show($toast);"
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", ps_script],
                timeout=6,
                capture_output=True,
            )
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def create_notification(
    title: str,
    body: str,
    level: str = "info",
    link_tab: str = "tasks",
    related_id: int = 0,
    trigger_native_win: bool = True,
) -> Dict[str, Any]:
    conn = get_conn()
    try:
        ts = now_iso()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO notifications (title, body, level, link_tab, related_id, is_read, pushed_os, created_at)
            VALUES (?, ?, ?, ?, ?, 0, 0, ?)
            """,
            (title, body, level, link_tab, related_id or None, ts),
        )
        nid = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM notifications WHERE id = ?", (nid,)).fetchone()
        result = dict(row)
    finally:
        conn.close()

    if trigger_native_win:
        send_windows_native_toast(title, body)
    return result


def check_due_tasks_once() -> List[Dict[str, Any]]:
    """
    Checks tasks approaching due_at (within notify_before_minutes) or newly overdue,
    creating high-priority notifications that pop up on device notification bars.
    """
    created: List[Dict[str, Any]] = []
    try:
        before_mins = int(get_setting("notify_before_minutes", "30") or "30")
    except ValueError:
        before_mins = 30

    now = datetime.now()
    soon_cutoff = now + timedelta(minutes=before_mins)

    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT t.*, p.title AS project_title
            FROM tasks t
            LEFT JOIN projects p ON p.id = t.project_id
            WHERE t.status != 'done' AND t.due_at != '' AND t.due_at IS NOT NULL
            """
        ).fetchall()

        tasks = rows_to_list(rows)
        for t in tasks:
            due_str = t["due_at"].strip()
            due_dt = None
            for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    due_dt = datetime.strptime(due_str, fmt)
                    if fmt == "%Y-%m-%d":
                        due_dt = due_dt.replace(hour=20, minute=0)
                    break
                except ValueError:
                    continue
            if not due_dt:
                continue

            proj_label = f" [{t['project_title']}]" if t.get("project_title") else ""

            # 1. Overdue notification
            if due_dt < now and not t.get("overdue_notified"):
                conn.execute(
                    "UPDATE tasks SET overdue_notified = 1, notified = 1 WHERE id = ?",
                    (t["id"],),
                )
                conn.commit()
                notif = create_notification(
                    title=f"⚠️ Quá hạn tác vụ{proj_label}",
                    body=f"\"{t['title']}\" đã quá hạn ({due_dt.strftime('%H:%M %d/%m')}). Hãy kiểm tra hoặc cập nhật tiến độ!",
                    level="urgent",
                    link_tab="tasks",
                    related_id=t["id"],
                )
                created.append(notif)

            # 2. Approaching deadline notification
            elif now <= due_dt <= soon_cutoff and not t.get("notified"):
                mins_left = max(1, int((due_dt - now).total_seconds() // 60))
                conn.execute("UPDATE tasks SET notified = 1 WHERE id = ?", (t["id"],))
                conn.commit()
                notif = create_notification(
                    title=f"⏰ Sắp đến hạn ({mins_left} phút nữa){proj_label}",
                    body=f"Tác vụ quan trọng: \"{t['title']}\" đến hạn lúc {due_dt.strftime('%H:%M %d/%m')}.",
                    level="warning",
                    link_tab="tasks",
                    related_id=t["id"],
                )
                created.append(notif)
    finally:
        conn.close()

    return created


async def reminder_scheduler_loop() -> None:
    """Background asyncio task running every 30 seconds while server is active."""
    await asyncio.sleep(3)
    while True:
        try:
            check_due_tasks_once()
        except Exception:
            pass
        await asyncio.sleep(30)
