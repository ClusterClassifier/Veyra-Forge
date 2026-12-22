"""Top-level single-worker Uvicorn entry point for Veyra Forge FastAPI Server."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import uvicorn

# Ensure project root is importable
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.application import create_app
from api.lifecycle import APIConfig


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Veyra Forge FastAPI Server")
    parser.add_argument("--host", type=str, default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--sim-config", type=str, default=None)
    parser.add_argument("--restore", type=str, default=None)
    parser.add_argument("--serve-frontend", action="store_true")
    parser.add_argument("--frontend-dist", type=str, default=None)
    parser.add_argument("--auto-start", action="store_true")
    parser.add_argument("--log-level", type=str, default="info")
    parser.add_argument("--workers", type=int, default=1, help="Must remain 1 (single authoritative simulation process)")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.workers != 1:
        print("ERROR: Multi-worker mode is forbidden; Veyra Forge requires workers=1.", file=sys.stderr)
        return 2

    cfg = APIConfig.load()
    if args.host:
        cfg.host = args.host
    if args.port:
        cfg.port = args.port
    if args.sim_config:
        cfg.sim_config_path = args.sim_config
    if args.restore:
        cfg.restore_path = args.restore
    if args.serve_frontend:
        cfg.serve_frontend = True
    if args.frontend_dist:
        cfg.frontend_dist_dir = args.frontend_dist
    if args.auto_start:
        cfg.auto_start = True

    app = create_app(cfg)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level=args.log_level, workers=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
