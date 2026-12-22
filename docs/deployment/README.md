# Deployment Guide

## Development Mode
Run `python scripts/start_dev.py`. Vite (`:5173`) proxies `/api` and `/ws` to FastAPI (`:8000`).

## LAN Production Mode
1. Build the static frontend: `python scripts/build_frontend.py`
2. Set `VEYRA_LAN_AUTH_ENABLED=true` and a strong `VEYRA_API_TOKEN`.
3. Launch with single worker (`workers=1` is strictly enforced):
   `python api_server.py --host 0.0.0.0 --port 8000 --serve-frontend`
