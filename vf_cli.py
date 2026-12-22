"""Dedicated headless CLI client for the running Veyra Forge FastAPI server.

Modes:
    python vf_cli.py                       # Interactive REPL
    python vf_cli.py -c "sim status"       # One-shot command (scriptable)
    python vf_cli.py --file cmds.txt       # Batch file (one command per line)
    python vf_cli.py -c "sim status" --json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def send_raw(base_url: str, line: str, token: str | None = None, timeout: float = 15.0) -> tuple[int, dict]:
    url = f"{base_url.rstrip('/')}/api/v1/commands/raw"
    payload = json.dumps({"line": line}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"ok": False, "status": f"HTTP_{exc.code}", "message": body}
    except urllib.error.URLError as exc:
        return 0, {
            "ok": False,
            "status": "CONNECTION_ERROR",
            "message": f"Cannot reach {url}: {exc.reason}",
        }


def print_result(res: dict, as_json: bool = False) -> None:
    if as_json:
        print(json.dumps(res, indent=2))
        return
    status = res.get("status", "UNKNOWN")
    tick = res.get("tick")
    prefix = f"[{status}" + (f" | tick {tick}]" if tick is not None else "]")
    print(f"{prefix} {res.get('message', '')}")
    data = res.get("data")
    if data:
        print(json.dumps(data, indent=2))


def run_repl(base_url: str, token: str | None, as_json: bool) -> int:
    print(f"Veyra Forge Headless CLI -> {base_url}")
    print("Type 'help' for simulation commands, 'clear' to clear screen, 'exit' to quit.\n")
    while True:
        try:
            line = input("veyra> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        if not line:
            continue
        if line.lower() in ("exit", "quit"):
            return 0
        if line.lower() in ("clear", "cls"):
            os.system("cls" if os.name == "nt" else "clear")
            continue

        _, res = send_raw(base_url, line, token=token)
        print_result(res, as_json=as_json)


def main() -> int:
    parser = argparse.ArgumentParser(description="Headless CLI for Veyra Forge.")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Backend base URL")
    parser.add_argument("--token", default=os.getenv("VEYRA_API_TOKEN"), help="Optional LAN bearer token")
    parser.add_argument("-c", "--command", help="Run a single command and exit")
    parser.add_argument("--file", type=Path, help="Execute commands from a text file (one per line)")
    parser.add_argument("--json", action="store_true", help="Print raw JSON responses")
    args = parser.parse_args()

    if args.command:
        _, res = send_raw(args.url, args.command, token=args.token)
        print_result(res, as_json=args.json)
        return 0 if res.get("ok") else 1

    if args.file:
        if not args.file.exists():
            print(f"[ERROR] File not found: {args.file}", file=sys.stderr)
            return 2
        all_ok = True
        for raw in args.file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            print(f"veyra> {line}")
            _, res = send_raw(args.url, line, token=args.token)
            print_result(res, as_json=args.json)
            if not res.get("ok"):
                all_ok = False
        return 0 if all_ok else 1

    return run_repl(args.url, args.token, as_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
