"""Tests FastAPI lifespan startup, single-consumer event queue invariant, and clean shutdown."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

from api.application import create_app
from api.lifecycle import APIConfig


class TestAPILifecycle(unittest.TestCase):
    def test_lifespan_starts_workers_without_terminal_session_and_shuts_down_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = APIConfig(data_dir=tmp)
            app = create_app(cfg)
            with TestClient(app) as client:
                container = app.state.container
                # Terminal session event thread must NOT be started in API mode
                self.assertIsNone(container.vf_app.terminal_session._event_thread)
                res = client.get("/api/v1/health")
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.json()["status"], "ONLINE")
            # After context exit, VeyraForgeApp must be cleanly shut down
            self.assertTrue(app.state.container.vf_app._is_shut_down)
