"""Tests /api/v1/state snapshot consistency, explicit unit fields, and scoped read endpoints."""

from __future__ import annotations

import tempfile
import unittest
from fastapi.testclient import TestClient

from api.application import create_app
from api.lifecycle import APIConfig


class TestStateAPI(unittest.TestCase):
    def test_full_state_and_sub_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = APIConfig(data_dir=tmp)
            app = create_app(cfg)
            with TestClient(app) as client:
                res = client.get("/api/v1/state")
                self.assertEqual(res.status_code, 200)
                data = res.json()
                self.assertIn("meta", data)
                self.assertIn("snapshot_tick", data["meta"])
                self.assertGreaterEqual(len(data["infrastructure"]["rooms"]), 1)
                self.assertIn("temperature_c", data["infrastructure"]["rooms"][0])
                self.assertIn("nominal_voltage_v", data["electrical"]["supply"])

                for ep in [
                    "/api/v1/state/summary",
                    "/api/v1/infrastructure",
                    "/api/v1/appliances",
                    "/api/v1/appliances/plugins",
                    "/api/v1/sensors",
                    "/api/v1/actuators",
                    "/api/v1/faults",
                    "/api/v1/faults/catalog",
                    "/api/v1/electrical",
                    "/api/v1/diagnostics",
                ]:
                    r = client.get(ep)
                    self.assertEqual(r.status_code, 200, f"Failed on {ep}: {r.text}")
