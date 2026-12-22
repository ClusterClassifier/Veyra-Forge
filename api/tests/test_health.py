"""Tests /api/v1/health accessibility including when LAN auth is enabled."""

from __future__ import annotations

import tempfile
import unittest
from fastapi.testclient import TestClient

from api.application import create_app
from api.lifecycle import APIConfig


class TestHealthAPI(unittest.TestCase):
    def test_health_open_even_with_lan_auth(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = APIConfig(data_dir=tmp, lan_auth_enabled=True, api_token="secret-123")
            app = create_app(cfg)
            with TestClient(app) as client:
                res = client.get("/api/v1/health")
                self.assertEqual(res.status_code, 200)
                body = res.json()
                self.assertEqual(body["status"], "ONLINE")
                self.assertIn("versions", body)
                self.assertIn("api_version", body["versions"])
                # OpenAPI schema should also generate cleanly
                oa = client.get("/openapi.json")
                self.assertEqual(oa.status_code, 200)
                self.assertIn("/api/v1/state", oa.json()["paths"])
