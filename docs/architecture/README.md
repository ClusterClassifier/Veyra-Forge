# Architecture Overview

- **Authoritative Core:** `veyra_forge/` runs in a single Python process with its 17-stage deterministic tick loop.
- **Zero Direct Mutation:** FastAPI routes validate payloads via Pydantic and submit commands through `CommandService -> CommandAdapter -> CommandParser & CommandDispatcher`.
- **Single-Consumer Event Queue:** In API mode, `VeyraForgeApp.start_background_workers()` runs without `TerminalSession`, leaving `api/websocket/broadcaster.py` (via `EventAdapter`) as the sole consumer of `EventBus.outbound_terminal_queue`.
- **Lock-Free Snapshots:** `GET /api/v1/state` reads `orchestrator.get_read_view()` once per request and returns a monotonic `snapshot_tick` watermark.
