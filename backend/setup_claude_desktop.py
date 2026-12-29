"""
Tự động đăng ký MCP Server 'Tram-Quan-Li-Hoc-Tap-AI' vào cấu hình Claude Desktop
(Hỗ trợ cả bản cài chuẩn Win32 %APPDATA%\\Claude và bản MSIX/Winget/Microsoft Store %LOCALAPPDATA%\\Packages\\Claude_*).
Giữ nguyên 100% các MCP Server và cài đặt sẵn có khác của người dùng.
"""

import json
import os
from pathlib import Path
from typing import List

BASE_DIR = Path(__file__).resolve().parent.parent
PYTHON_EXE = BASE_DIR / ".venv" / "Scripts" / "python.exe"
MCP_SCRIPT = BASE_DIR / "backend" / "mcp_server.py"


def get_claude_config_targets() -> List[Path]:
    targets: List[Path] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        targets.append(Path(appdata) / "Claude" / "claude_desktop_config.json")

    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        pkgs_dir = Path(local_appdata) / "Packages"
        if pkgs_dir.exists():
            for pkg in pkgs_dir.glob("Claude_*"):
                targets.append(
                    pkg / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json"
                )
    return targets


def register_mcp_server() -> None:
    py_cmd = str(PYTHON_EXE if PYTHON_EXE.exists() else "python")
    server_entry = {
        "command": py_cmd,
        "args": [str(MCP_SCRIPT)],
        "env": {
            "PYTHONIOENCODING": "utf-8",
            "DATA_DIR": str(BASE_DIR / "data"),
        },
    }

    targets = get_claude_config_targets()
    for cfg_path in targets:
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        existing = {}
        if cfg_path.exists():
            try:
                raw = cfg_path.read_text(encoding="utf-8").strip()
                if raw:
                    existing = json.loads(raw)
            except Exception as exc:
                backup = cfg_path.with_suffix(".json.bak")
                cfg_path.rename(backup)
                print(f"[!] Đã sao lưu file cấu hình cũ bị lỗi JSON sang: {backup} ({exc})")
                existing = {}

        if not isinstance(existing, dict):
            existing = {}
        if "mcpServers" not in existing or not isinstance(existing["mcpServers"], dict):
            existing["mcpServers"] = {}

        existing["mcpServers"]["Tram-Quan-Li-Hoc-Tap-AI"] = server_entry
        cfg_path.write_text(
            json.dumps(existing, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"[OK] Đã ghi cấu hình MCP vào: {cfg_path}")


if __name__ == "__main__":
    register_mcp_server()
