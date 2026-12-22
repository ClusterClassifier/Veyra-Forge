"""Convenience launcher for api_server.py with dev or LAN presets."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Start Veyra Forge FastAPI Server")
    parser.add_argument("--lan", action="store_true", help="Bind 0.0.0.0:8000 and serve frontend/dist")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    cfg_path = root / "config" / "api.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}

    host = args.host or ("0.0.0.0" if args.lan else cfg.get("host", "127.0.0.1"))
    port = args.port or int(cfg.get("port", 8000))
    lan_auth = bool(cfg.get("lan_auth_enabled", False))

    if host == "0.0.0.0" and not lan_auth:
        print(
            "WARNING: Binding to 0.0.0.0 with lan_auth_enabled=false! "
            "Enable VEYRA_LAN_AUTH_ENABLED=true for untrusted networks."
        )

    cmd = [sys.executable, str(root / "api_server.py"), "--host", host, "--port", str(port)]
    if args.lan or cfg.get("serve_frontend", False):
        cmd.append("--serve-frontend")

    return subprocess.call(cmd, cwd=str(root))


if __name__ == "__main__":
    raise SystemExit(main())
