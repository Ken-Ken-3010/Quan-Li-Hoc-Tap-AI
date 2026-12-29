import mimetypes
import re
import struct
from pathlib import Path
from typing import Any, Dict, List

EXT_CATEGORY_MAP = {
    # CAD & Engineering Drawings
    ".dwg": "cad",
    ".dxf": "cad",
    ".ipt": "cad",
    ".iam": "cad",
    ".idw": "cad",
    ".ipn": "cad",
    ".step": "cad",
    ".stp": "cad",
    ".iges": "cad",
    ".igs": "cad",
    ".f3d": "cad",
    ".sat": "cad",
    # 3D & Interior Design
    ".max": "3d",
    ".fbx": "3d",
    ".obj": "3d",
    ".stl": "3d",
    ".glb": "3d",
    ".gltf": "3d",
    ".3ds": "3d",
    ".blend": "3d",
    ".skp": "3d",
    ".dae": "3d",
    # CNC & CAM G-code
    ".nc": "cnc",
    ".gcode": "cnc",
    ".tap": "cnc",
    ".cnc": "cnc",
    ".mpf": "cnc",
    ".ptp": "cnc",
    ".ngc": "cnc",
    ".iso": "cnc",
    # Images & Renders
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".gif": "image",
    ".svg": "image",
    ".bmp": "image",
    ".tif": "image",
    ".tiff": "image",
    # Office & Documents
    ".pdf": "document",
    ".doc": "document",
    ".docx": "document",
    ".xls": "document",
    ".xlsx": "document",
    ".ppt": "document",
    ".pptx": "document",
    ".csv": "document",
    ".odt": "document",
    ".rtf": "document",
    # Code, Scripts (including AutoLISP .lsp), Markdown & Notes
    ".txt": "code",
    ".md": "code",
    ".json": "code",
    ".yaml": "code",
    ".yml": "code",
    ".py": "code",
    ".js": "code",
    ".ts": "code",
    ".html": "code",
    ".css": "code",
    ".sql": "code",
    ".lsp": "code",
    ".bat": "code",
    ".sh": "code",
    ".ps1": "code",
    ".xml": "code",
    ".ini": "code",
}

TEXT_PREVIEWABLE_EXTS = {
    ".txt", ".md", ".json", ".yaml", ".yml", ".py", ".js", ".ts", ".html",
    ".css", ".sql", ".lsp", ".bat", ".sh", ".ps1", ".xml", ".ini", ".csv",
    ".nc", ".gcode", ".tap", ".cnc", ".mpf", ".ptp", ".ngc", ".iso", ".dxf", ".obj",
}


def detect_file_category(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    return EXT_CATEGORY_MAP.get(ext, "other")


def detect_mime_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return "application/pdf"
    if ext == ".svg":
        return "image/svg+xml"
    if ext == ".webp":
        return "image/webp"
    guessed, _ = mimetypes.guess_type(filename)
    return guessed or "application/octet-stream"


def sanitize_upload_name(filename: str) -> str:
    cleaned = re.sub(r"[^\w\-. ()]+", "_", filename, flags=re.UNICODE).strip()
    return cleaned[:140] or "file_du_an"


def parse_gcode_preview(text: str) -> Dict[str, Any]:
    """
    Parses CNC G-code (.nc, .gcode, .tap, etc.) to extract toolpath segments (G0 rapid, G1/G2/G3 cut),
    bounding box X/Y/Z, spindle speeds, and feed rates for interactive 2D/3D canvas visualization!
    """
    segments: List[Dict[str, Any]] = []
    cur_x, cur_y, cur_z = 0.0, 0.0, 0.0
    cur_mode = "G0"
    rapid_count = 0
    cut_count = 0
    max_spindle = 0
    max_feed = 0.0
    xs, ys, zs = [0.0], [0.0], [0.0]

    coord_pattern = re.compile(r"([GMXYZFS])\s*([-+]?\d*\.?\d+)", re.IGNORECASE)

    for raw_line in text.splitlines()[:12000]:
        # Remove comments (...) or ;...
        line = re.sub(r"\(.*?\)", "", raw_line)
        line = line.split(";")[0].strip()
        if not line:
            continue

        matches = coord_pattern.findall(line)
        if not matches:
            continue

        nx, ny, nz = cur_x, cur_y, cur_z
        moved = False
        for letter, val_str in matches:
            u = letter.upper()
            try:
                val = float(val_str)
            except ValueError:
                continue
            if u == "G":
                g_int = int(val)
                if g_int in (0, 1, 2, 3):
                    cur_mode = "G0" if g_int == 0 else f"G{g_int}"
            elif u == "X":
                nx = val
                moved = True
            elif u == "Y":
                ny = val
                moved = True
            elif u == "Z":
                nz = val
                moved = True
            elif u == "S":
                max_spindle = max(max_spindle, int(val))
            elif u == "F":
                max_feed = max(max_feed, val)

        if moved:
            is_rapid = cur_mode == "G0"
            if is_rapid:
                rapid_count += 1
            else:
                cut_count += 1
            if len(segments) < 6000:
                segments.append(
                    {
                        "x1": round(cur_x, 3),
                        "y1": round(cur_y, 3),
                        "z1": round(cur_z, 3),
                        "x2": round(nx, 3),
                        "y2": round(ny, 3),
                        "z2": round(nz, 3),
                        "rapid": is_rapid,
                    }
                )
            cur_x, cur_y, cur_z = nx, ny, nz
            xs.append(nx)
            ys.append(ny)
            zs.append(nz)

    return {
        "rapid_moves": rapid_count,
        "cut_moves": cut_count,
        "max_spindle_rpm": max_spindle,
        "max_feed_rate": max_feed,
        "bounds": {
            "min_x": round(min(xs), 2),
            "max_x": round(max(xs), 2),
            "min_y": round(min(ys), 2),
            "max_y": round(max(ys), 2),
            "min_z": round(min(zs), 2),
            "max_z": round(max(zs), 2),
        },
        "segments": segments,
    }


def inspect_stl_metadata(file_path: Path) -> Dict[str, Any]:
    """Quickly reads triangle count & bounding box from binary or ASCII .stl 3D files."""
    try:
        data = file_path.read_bytes()
        if len(data) > 84 and not data[:6].lower().startswith(b"solid "):
            tri_count = struct.unpack("<I", data[80:84])[0]
            if 84 + tri_count * 50 <= len(data) + 64:
                return {"format": "Binary STL", "triangles": tri_count}
        text_head = data[:200000].decode("utf-8", errors="ignore")
        tri_count = text_head.lower().count("facet normal")
        return {"format": "ASCII STL", "triangles": tri_count}
    except Exception:
        return {"format": "STL 3D Mesh", "triangles": 0}


def build_file_preview(file_path: Path, file_ext: str, category: str) -> Dict[str, Any]:
    ext = file_ext.lower()
    if not file_path.exists():
        return {"preview_type": "missing", "message": "Không tìm thấy file trên ổ đĩa."}

    fsize = file_path.stat().st_size

    if category == "image":
        return {"preview_type": "image"}

    if ext == ".pdf":
        return {"preview_type": "pdf"}

    if ext == ".stl":
        return {"preview_type": "stl_meta", "stl_info": inspect_stl_metadata(file_path)}

    if category == "cnc" or ext in TEXT_PREVIEWABLE_EXTS:
        raw_bytes = file_path.read_bytes()[:400_000]
        text = ""
        for enc in ("utf-8", "utf-8-sig", "utf-16", "cp1258", "latin-1"):
            try:
                text = raw_bytes.decode(enc)
                break
            except Exception:
                continue
        truncated = fsize > 400_000
        result: Dict[str, Any] = {
            "preview_type": "cnc" if category == "cnc" else "text",
            "content": text,
            "truncated": truncated,
            "line_count": len(text.splitlines()),
        }
        if category == "cnc":
            result["gcode_analysis"] = parse_gcode_preview(text)
        return result

    return {
        "preview_type": "metadata_only",
        "message": (
            "File thiết kế chuyên dụng (AutoCAD / Inventor / 3ds Max / Office). "
            "Bạn có thể tải về hoặc mở trực tiếp bằng phần mềm trên máy."
        ),
    }
