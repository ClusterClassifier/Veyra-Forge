"""Tests multi-client /ws/events fan-out (zero event stealing) and persistence archive validation."""

from __future__ import annotations

import tempfile
import unittest
from fastapi.testclient import TestClient

from api.application import create_app
from api.lifecycle import APIConfig


class TestEventsAndPersistenceAPI(unittest.TestCase):
    def test_two_websocket_clients_receive_hello_and_pong(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = APIConfig(data_dir=tmp)
            app = create_app(cfg)
            with TestClient(app) as client:
                with client.websocket_connect("/ws/events") as ws1, client.websocket_connect("/ws/events") as ws2:
                    h1 = ws1.receive_json()
                    h2 = ws2.receive_json()
                    self.assertEqual(h1["type"], "hello")
                    self.assertEqual(h2["type"], "hello")
                    self.assertNotEqual(h1["client_id"], h2["client_id"])

                    ws1.send_json({"type": "ping", "ts": 1})
                    ws2.send_json({"type": "ping", "ts": 2})
                    self.assertEqual(ws1.receive_json()["type"], "pong")
                    self.assertEqual(ws2.receive_json()["type"], "pong")

                # Recent events endpoint works
                rec = client.get("/api/v1/events/recent")
                self.assertEqual(rec.status_code, 200)
                self.assertIn("events", rec.json())

    def test_persistence_save_download_and_corrupt_upload_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = APIConfig(data_dir=tmp)
            app = create_app(cfg)
            with TestClient(app) as client:
                save = client.post("/api/v1/persistence/save", json={"filename": "demo.fhr"})
                self.assertEqual(save.status_code, 200)
                self.assertTrue(save.json()["ok"])

                archives = client.get("/api/v1/persistence/archives").json()
                self.assertTrue(any(a["filename"] == "demo.fhr" and a["checksum_valid"] for a in archives))

                dl = client.get("/api/v1/persistence/download/demo.fhr")
                self.assertEqual(dl.status_code, 200)
                self.assertGreater(len(dl.content), 100)

                # Corrupt upload must be rejected with 400
                bad_up = client.post(
                    "/api/v1/persistence/upload",
                    files={"file": ("corrupt.fhr", b"not-a-valid-zip", "application/octet-stream")},
                )
                self.assertEqual(bad_up.status_code, 400)
