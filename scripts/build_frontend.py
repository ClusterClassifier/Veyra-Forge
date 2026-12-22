"""Type-check and build the React + TypeScript frontend into frontend/dist/."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    frontend_dir = root / "frontend"
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        print("ERROR: npm not found on PATH.", file=sys.stderr)
        return 1

    steps = [
        [npm, "run", "typecheck"],
        [npm, "run", "build"],
    ]
    for cmd in steps:
        print(f"Running: {' '.join(cmd)}")
        res = subprocess.run(cmd, cwd=str(frontend_dir))
        if res.returncode != 0:
            return res.returncode

    dist = frontend_dir / "dist"
    print(f"Frontend build complete: {dist}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
