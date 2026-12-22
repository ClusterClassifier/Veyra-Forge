"""Tests simulation controls, commands, fault injection, MCB actions, LAN auth, and infra restart."""

from __future__ import annotations

import tempfile
import unittest
from fastapi.testclient import TestClient

from api.application import create_app
from api.lifecycle import APIConfig


class TestCommandAPI(unittest.TestCase):
    def test_clock_actuator_fault_mcb_and_invalid_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = APIConfig(data_dir=tmp)
            app = create_app(cfg)
            with TestClient(app) as client:
                # Start -> Pause -> Step +3 ticks
                self.assertTrue(client.post("/api/v1/simulation/start").json()["ok"])
                self.assertTrue(client.post("/api/v1/simulation/pause").json()["ok"])
                before = client.get("/api/v1/simulation/clock").json()["tick"]
                step_res = client.post("/api/v1/simulation/step", json={"count": 3})
                self.assertEqual(step_res.status_code, 200)
                self.assertTrue(step_res.json()["ok"])
                after = client.get("/api/v1/simulation/clock").json()["tick"]
                self.assertEqual(after, before + 3)

                # Invalid command must never fabricate ok=True
                bad = client.post("/api/v1/commands", json={"command": "does.not.exist", "args": {}})
                self.assertEqual(bad.status_code, 200)
                self.assertFalse(bad.json()["ok"])

                # Set actuator
                act_res = client.post("/api/v1/actuators/R01-C01-A01-X01/set", json={"requested_value": 1.0})
                self.assertEqual(act_res.status_code, 200)
                self.assertTrue(act_res.json()["ok"])

                # Create fault and step
                flt_res = client.post(
                    "/api/v1/faults",
                    json={
                        "domain": "supply",
                        "fault_type": "voltage_sag",
                        "target_id": "SUP-01",
                        "duration_ticks": 10,
                        "severity": 0.5,
                        "parameters": {"voltage_multiplier": 0.8},
                    },
                )
                self.assertEqual(flt_res.status_code, 200)
                self.assertTrue(flt_res.json()["ok"])

                # MCB open & close
                self.assertTrue(client.post("/api/v1/mcbs/MCB-R01-C01/open").json()["ok"])
                self.assertTrue(client.post("/api/v1/mcbs/MCB-R01-C01/close").json()["ok"])

                # Controlled restart: add room
                room_res = client.post(
                    "/api/v1/infrastructure/rooms",
                    json={"name": "Lab Room", "temperature_c": 23.0, "ambient_temperature_c": 20.0},
                )
                self.assertEqual(room_res.status_code, 200)
                self.assertTrue(room_res.json()["ok"])
                rooms = client.get("/api/v1/infrastructure").json()["rooms"]
                self.assertTrue(any(r["name"] == "Lab Room" for r in rooms))

    def test_lan_auth_blocks_unauthenticated_mutations(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = APIConfig(data_dir=tmp, lan_auth_enabled=True, api_token="top-secret")
            app = create_app(cfg)
            with TestClient(app) as client:
                r_unauth = client.post("/api/v1/simulation/start")
                self.assertEqual(r_unauth.status_code, 401)
                r_auth = client.post(
                    "/api/v1/simulation/start",
                    headers={"Authorization": "Bearer top-secret"},
                )
                self.assertEqual(r_auth.status_code, 200)
                self.assertTrue(r_auth.json()["ok"])
