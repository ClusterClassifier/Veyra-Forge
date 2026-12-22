# API & WebSocket Reference

- **REST Namespace:** `/api/v1/*`
- **WebSockets:** `/ws/events` (live event fan-out with per-client bounded queues) and `/ws/telemetry` (throttled snapshot stream).
- **OpenAPI Schema:** `GET /openapi.json` (used by `npm run gen:api-types` in `frontend/`).
- **LAN Auth:** When `lan_auth_enabled=true`, mutating endpoints and WebSockets require `Authorization: Bearer <token>` (or `?token=<token>` on WebSocket handshake). `GET /api/v1/health` remains open.
