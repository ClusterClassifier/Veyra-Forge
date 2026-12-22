"""Pre-flight environment verifier for Veyra Forge API + Frontend."""

from __future__ import annotations

import importlib
import os
import shutil
import socket
import sys
from pathlib import Path

REQUIRED_PY_MODULES = ["numpy", "yaml", "fastapi", "uvicorn", "pydantic", "veyra_forge"]
OPTIONAL_PY_MODULES = ["paho.mqtt.client", "httpx", "pytest"]


def check_port(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) != 0


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    ok = True

    print(f"Python: {sys.version.split()[0]} (require >= 3.11)")
    if sys.version_info < (3, 11):
        print("  [FAIL] Python 3.11+ required")
        ok = False

    for mod in REQUIRED_PY_MODULES:
        try:
            importlib.import_module(mod)
            print(f"  [OK] module '{mod}'")
        except Exception as exc:
            print(f"  [FAIL] module '{mod}': {exc}")
            ok = False

    for mod in OPTIONAL_PY_MODULES:
        try:
            importlib.import_module(mod)
            print(f"  [OK] optional '{mod}'")
        except Exception:
            print(f"  [WARN] optional '{mod}' not installed")

    for cmd in ("node", "npm"):
        path = shutil.which(cmd)
        print(f"  [{'OK' if path else 'WARN'}] {cmd}: {path or 'not found'}")

    node_modules = root / "frontend" / "node_modules"
    print(f"  [{'OK' if node_modules.exists() else 'WARN'}] frontend/node_modules")

    for sub in ("archives", "checkpoints", "journals", "logs"):
        d = root / "data" / sub
        d.mkdir(parents=True, exist_ok=True)
        writable = os.access(d, os.W_OK)
        print(f"  [{'OK' if writable else 'FAIL'}] writable {d}")
        if not writable:
            ok = False

    for port in (8000, 5173):
        free = check_port("127.0.0.1", port)
        print(f"  [{'OK' if free else 'WARN'}] port {port} {'available' if free else 'in use'}")

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
