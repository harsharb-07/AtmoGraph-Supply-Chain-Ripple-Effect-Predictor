"""Regression tests for model availability and directed scenario inference."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.ml.api import DEFAULT_MODEL

SCENARIO = {"source_id": "PORT-RTM", "severity": 0.85, "duration_days": 12}


class PredictionTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.env = self.enterContext(patch.dict(os.environ, {
            "GRAPH_SOURCE": "sample",
            "ATMOGRAPH_LEDGER": str(folder / "test.sqlite3"),
            "ATMOGRAPH_DELAY_MODEL": str(DEFAULT_MODEL),
            "GDELT_INTERVAL_SECONDS": "0",
        }))
        self.missing = folder / "missing.pt"
        self.client = self.enterContext(TestClient(app))

    def test_missing_artifact_and_input_validation(self):
        with patch.dict(os.environ, {"ATMOGRAPH_DELAY_MODEL": str(self.missing)}):
            self.assertEqual(self.client.get("/api/predictions/status").status_code, 503)
            response = self.client.post("/api/predictions", json={**SCENARIO, "severity": 2})
            self.assertEqual(response.status_code, 422)
            self.assertEqual(self.client.get("/api/graph").status_code, 200)

    @unittest.skipUnless(DEFAULT_MODEL.is_file(), "Train the local checkpoint first")
    def test_trained_model_predicts_only_downstream_and_preserves_risk(self):
        status = self.client.get("/api/predictions/status").json()
        self.assertEqual(status["training_data"], "synthetic")
        self.assertEqual(status["metrics"]["test_scenarios"], 120)
        response = self.client.post("/api/predictions", json=SCENARIO)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        by_id = {row["node_id"]: row for row in body["predictions"]}
        self.assertEqual(set(by_id), {"SUP-03", "MFG-02", "HUB-01", "HUB-02", "MKT-01"})
        self.assertEqual(by_id["MKT-01"]["hops"], 4)
        self.assertTrue(any(row["at_risk"] for row in by_id.values()))
        for row in by_id.values():
            self.assertEqual(row["at_risk"], row["delay_days"] >= body["at_risk_threshold_days"])
        weak = self.client.post("/api/predictions", json={**SCENARIO, "severity": 0.10, "duration_days": 2})
        self.assertLess(weak.json()["predictions"][0]["delay_days"], body["predictions"][0]["delay_days"])
        graph = self.client.get("/api/graph").json()
        self.assertTrue(all(node["status"] == "normal" for node in graph["nodes"]))
        self.assertEqual(self.client.post("/api/predictions", json={**SCENARIO, "source_id": "UNLISTED"}).status_code, 404)
        self.assertEqual(self.client.post("/api/predictions", json={**SCENARIO, "source_id": "MKT-01"}).status_code, 422)
