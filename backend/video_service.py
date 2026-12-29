import mimetypes
import os
import re
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, Generator, Optional, Tuple
from urllib.parse import parse_qs, quote, urlparse

import httpx

from .database import VIDEOS_DIR, get_conn, now_iso

VIDEO_MIME_MAP = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".ogg": "video/ogg",
    ".ogv": "video/ogg",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".m4v": "video/mp4",
}


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-. ]+", "_", name, flags=re.UNICODE).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned[:120] or "video.mp4"


def guess_video_mime(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext in VIDEO_MIME_MAP:
        return VIDEO_MIME_MAP[ext]
    guessed, _ = mimetypes.guess_type(filename)
    return guessed or "video/mp4"


def _extract_youtube_id(url: str) -> Optional[str]:
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    path = parsed.path or ""
    if "youtu.be" in host:
        vid = path.strip("/").split("/")[0]
        return vid if vid else None
    if "youtube.com" in host or "youtube-nocookie.com" in host:
        if path.startswith("/watch"):
            qs = parse_qs(parsed.query)
            return qs.get("v", [None])[0]
        for prefix in ("/shorts/", "/embed/", "/live/", "/v/"):
            if path.startswith(prefix):
                return path[len(prefix) :].split("/")[0].split("?")[0]
    return None


def _extract_tiktok_id(url: str) -> Optional[str]:
    m = re.search(r"/video/(\d+)", url)
    if m:
        return m.group(1)
    return None


def _extract_bilibili_bvid(url: str) -> Optional[str]:
    m = re.search(r"(BV[0-9A-Za-z]{10})", url)
    return m.group(1) if m else None


def _extract_vimeo_id(url: str) -> Optional[str]:
    m = re.search(r"vimeo\.com/(?:video/)?(\d+)", url)
    return m.group(1) if m else None


async def parse_external_video_url(raw_url: str) -> Dict[str, Any]:
    """
    Detects platform (YouTube, Facebook, TikTok, Bilibili, Vimeo, or direct video link),
    resolves shortlinks when possible, builds embed URL, and fetches title/thumbnail via oEmbed.
    """
    url = raw_url.strip()
    resolved_url = url

    # Resolve short URLs for TikTok / Facebook / Bilibili
    lower_url = url.lower()
    if any(
        short_host in lower_url
        for short_host in ("vt.tiktok.com", "vm.tiktok.com", "fb.watch", "b23.tv", "facebook.com/share")
    ):
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=8.0,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0"},
            ) as client:
                resp = await client.get(url)
                resolved_url = str(resp.url)
        except Exception:
            resolved_url = url

    parsed = urlparse(resolved_url)
    host = (parsed.netloc or "").lower()
    platform = "external"
    source_type = "external"
    embed_url = ""
    thumbnail_url = ""
    fetched_title = ""

    # 1. YouTube
    yt_id = _extract_youtube_id(resolved_url)
    if yt_id:
        platform = "youtube"
        source_type = "youtube"
        embed_url = f"https://www.youtube.com/embed/{yt_id}?rel=0&modestbranding=1"
        thumbnail_url = f"https://img.youtube.com/vi/{yt_id}/hqdefault.jpg"
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                r = await client.get(
                    "https://www.youtube.com/oembed",
                    params={"url": f"https://www.youtube.com/watch?v={yt_id}", "format": "json"},
                )
                if r.status_code == 200:
                    data = r.json()
                    fetched_title = data.get("title", "")
                    thumbnail_url = data.get("thumbnail_url") or thumbnail_url
        except Exception:
            pass

    # 2. TikTok
    elif "tiktok.com" in host:
        platform = "tiktok"
        source_type = "tiktok"
        tt_id = _extract_tiktok_id(resolved_url)
        if tt_id:
            embed_url = f"https://www.tiktok.com/embed/v2/{tt_id}"
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                r = await client.get(
                    "https://www.tiktok.com/oembed",
                    params={"url": resolved_url},
                )
                if r.status_code == 200:
                    data = r.json()
                    fetched_title = data.get("title", "")[:140]
                    thumbnail_url = data.get("thumbnail_url", "")
                    if not tt_id and data.get("embed_product_id"):
                        embed_url = f"https://www.tiktok.com/embed/v2/{data['embed_product_id']}"
        except Exception:
            pass

    # 3. Facebook
    elif "facebook.com" in host or "fb.watch" in host or "fb.com" in host:
        platform = "facebook"
        source_type = "facebook"
        encoded = quote(resolved_url, safe="")
        embed_url = f"https://www.facebook.com/plugins/video.php?href={encoded}&show_text=false&width=720"

    # 4. Bilibili
    elif "bilibili.com" in host or "b23.tv" in host:
        platform = "bilibili"
        source_type = "bilibili"
        bvid = _extract_bilibili_bvid(resolved_url)
        if bvid:
            embed_url = f"https://player.bilibili.com/player.html?bvid={bvid}&high_quality=1&autoplay=0"

    # 5. Vimeo
    elif "vimeo.com" in host:
        platform = "vimeo"
        source_type = "vimeo"
        vm_id = _extract_vimeo_id(resolved_url)
        if vm_id:
            embed_url = f"https://player.vimeo.com/video/{vm_id}"

    # 6. Direct MP4/WebM URL
    elif any(parsed.path.lower().endswith(ext) for ext in (".mp4", ".webm", ".ogg", ".mov", ".m3u8")):
        platform = "direct_video"
        source_type = "external"
        embed_url = resolved_url

    return {
        "source_url": url,
        "resolved_url": resolved_url,
        "platform": platform,
        "source_type": source_type,
        "embed_url": embed_url,
        "thumbnail_url": thumbnail_url,
        "title": fetched_title,
    }


def _find_ffmpeg_dir() -> Optional[str]:
    """Finds ffmpeg binary folder (including WinGet package install path on Windows)."""
    which_ff = shutil.which("ffmpeg")
    if which_ff:
        return str(Path(which_ff).parent)
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        winget_pkgs = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.exists():
            for match in winget_pkgs.rglob("ffmpeg.exe"):
                return str(match.parent)
    return None


def start_ytdlp_download(video_id: int, url: str) -> None:
    """Downloads a YouTube / Facebook / TikTok / Bilibili / web video into data/videos/ in a background thread."""
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE videos SET download_status = 'downloading', download_progress = 1, download_error = '' WHERE id = ?",
            (video_id,),
        )
        conn.commit()
    finally:
        conn.close()

    thread = threading.Thread(
        target=_run_ytdlp_worker, args=(video_id, url), daemon=True
    )
    thread.start()


def _run_ytdlp_worker(video_id: int, url: str) -> None:
    try:
        import yt_dlp
    except ImportError:
        _mark_download_failed(
            video_id, "Chưa cài thư viện yt-dlp. Hãy chạy pip install yt-dlp."
        )
        return

    token = uuid.uuid4().hex[:10]
    out_template = str(VIDEOS_DIR / f"dl_{video_id}_{token}.%(ext)s")
    ffmpeg_dir = _find_ffmpeg_dir()

    last_reported = {"pct": 0.0}

    def progress_hook(d: Dict[str, Any]) -> None:
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            if total > 0:
                pct = round((downloaded / total) * 100, 1)
                if pct - last_reported["pct"] >= 3.0 or pct >= 99.0:
                    last_reported["pct"] = pct
                    c = get_conn()
                    try:
                        c.execute(
                            "UPDATE videos SET download_progress = ? WHERE id = ?",
                            (min(pct, 99.0), video_id),
                        )
                        c.commit()
                    finally:
                        c.close()

    ydl_opts: Dict[str, Any] = {
        "outtmpl": out_template,
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [progress_hook],
    }
    if ffmpeg_dir:
        ydl_opts["ffmpeg_location"] = ffmpeg_dir

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            downloaded_file: Optional[Path] = None
            for candidate in VIDEOS_DIR.glob(f"dl_{video_id}_{token}.*"):
                if candidate.suffix.lower() not in (".part", ".ytdl", ".temp"):
                    downloaded_file = candidate
                    break

            if not downloaded_file or not downloaded_file.exists():
                raise RuntimeError("Không tìm thấy file video sau khi tải.")

            fsize = downloaded_file.stat().st_size
            mime = guess_video_mime(downloaded_file.name)
            duration = float(info.get("duration") or 0)
            thumb = info.get("thumbnail") or ""
            ext_title = (info.get("title") or "").strip()

            c = get_conn()
            try:
                cur_row = c.execute(
                    "SELECT title, thumbnail_url FROM videos WHERE id = ?",
                    (video_id,),
                ).fetchone()
                final_title = cur_row["title"] if cur_row else ext_title
                if (
                    not final_title
                    or final_title.startswith("http")
                    or final_title == "Video từ liên kết"
                ) and ext_title:
                    final_title = ext_title[:160]
                final_thumb = (
                    (cur_row["thumbnail_url"] if cur_row else "") or thumb
                )
                c.execute(
                    """
                    UPDATE videos
                    SET file_path = ?, file_size = ?, mime_type = ?,
                        duration_sec = CASE WHEN duration_sec > 0 THEN duration_sec ELSE ? END,
                        thumbnail_url = ?, title = ?,
                        download_status = 'ready', download_progress = 100, download_error = ''
                    WHERE id = ?
                    """,
                    (
                        downloaded_file.name,
                        fsize,
                        mime,
                        duration,
                        final_thumb,
                        final_title or "Video đã tải về",
                        video_id,
                    ),
                )
                # Push notification so the user knows the download finished!
                c.execute(
                    """
                    INSERT INTO notifications (title, body, level, link_tab, related_id, is_read, pushed_os, created_at)
                    VALUES (?, ?, 'success', 'videos', ?, 0, 0, ?)
                    """,
                    (
                        "Đã tải xong video bài học!",
                        f"Video \"{final_title}\" đã được lưu vào ổ cứng và sẵn sàng xem offline.",
                        video_id,
                        now_iso(),
                    ),
                )
                c.commit()
            finally:
                c.close()
    except Exception as exc:
        _mark_download_failed(video_id, str(exc)[:300])


def _mark_download_failed(video_id: int, error_msg: str) -> None:
    c = get_conn()
    try:
        c.execute(
            "UPDATE videos SET download_status = 'failed', download_error = ? WHERE id = ?",
            (error_msg, video_id),
        )
        c.commit()
    finally:
        c.close()


def iter_video_range(
    file_path: Path, start: int, end: int, chunk_size: int = 65536
) -> Generator[bytes, None, None]:
    with open(file_path, "rb") as f:
        f.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            read_len = min(chunk_size, remaining)
            data = f.read(read_len)
            if not data:
                break
            remaining -= len(data)
            yield data


def parse_range_header(range_header: Optional[str], file_size: int) -> Tuple[int, int, bool]:
    if not range_header or not range_header.startswith("bytes="):
        return 0, file_size - 1, False
    try:
        ranges = range_header.replace("bytes=", "").split(",")[0].strip()
        start_str, end_str = ranges.split("-")
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1
        start = max(0, min(start, file_size - 1))
        end = max(start, min(end, file_size - 1))
        return start, end, True
    except Exception:
        return 0, file_size - 1, False
