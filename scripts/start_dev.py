"""Launch FastAPI backend (:8000) and Vite dev server (:5173) concurrently."""

from __future__ import annotations

import shutil
import signal
import subprocess
import sys
import threading
from pathlib import Path


def _pipe(proc: subprocess.Popen, prefix: str) -> None:
    assert proc.stdout is not None
    for line in proc.stdout:
        sys.stdout.write(f"[{prefix}] {line}")
        sys.stdout.flush()


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        print("ERROR: npm not found on PATH.", file=sys.stderr)
        return 1

    backend = subprocess.Popen(
        [sys.executable, str(root / "api_server.py"), "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(root),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    frontend = subprocess.Popen(
        [npm, "run", "dev"],
        cwd=str(root / "frontend"),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    t1 = threading.Thread(target=_pipe, args=(backend, "API"), daemon=True)
    t2 = threading.Thread(target=_pipe, args=(frontend, "WEB"), daemon=True)
    t1.start()
    t2.start()

    def _shutdown(_signum=None, _frame=None):
        for p in (frontend, backend):
            if p.poll() is None:
                p.terminate()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        while backend.poll() is None and frontend.poll() is None:
            backend.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        pass
    except KeyboardInterrupt:
        pass
    finally:
        _shutdown()
        for p in (frontend, backend):
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
