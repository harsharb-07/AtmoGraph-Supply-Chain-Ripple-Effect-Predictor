import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from backend import gdelt
from backend.analysis import Article, analyze, clean
from backend.main import app
from backend.network import demo_network
from backend.monitor import Monitor

CASES = json.loads(Path(__file__).with_name("nlp_cases.json").read_bytes())
HEADLINE = CASES[0][0]


class AnalysisTests(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(clean("  <b>Port</b> &amp;   steel "), "Port & steel")

    def test_annotated(self):
        tp = fp = fn = 0
        labels = {label for *_, spans in CASES for _, label in spans}
        for title, node, state, spans in CASES:
            report = analyze(Article(title=title), demo_network())
            actual = {(e["text"], e["label"]) for e in report["entities"] if e["label"] in labels}
            expected = {tuple(x) for x in spans}
            tp += len(expected & actual)
            fp += len(actual - expected)
            fn += len(expected - actual)
            self.assertEqual([(m["node_id"], m["state"]) for m in report["matches"]],
                             [(node, state)] if node else [], title)
        print(f"Entity exact text+label TP={tp} FP={fp} FN={fn}; P={tp/(tp+fp):.3f} R={tp/(tp+fn):.3f} F1={2*tp/(2*tp+fp+fn):.3f}")
        self.assertGreater(tp/(tp+fn), 0.85)

    def test_ambiguous_alias(self):
        graph = demo_network()
        graph.nodes[0].aliases = ["Rotterdam Port"]
        result = analyze(Article(title=HEADLINE), graph)
        self.assertIsNone(result["matches"][0]["node_id"])
        self.assertEqual(len(result["matches"][0]["candidates"]), 2)

    def test_feed_contract(self):
        row = dict(title=HEADLINE, domain="example.org", url="https://example.org/a", seendate="20261127T120000Z")
        self.assertEqual(len(gdelt.parse_feed({"articles":[row, {}]})), 1)
        for payload in ({}, {"articles":[{}]}, []):
            with self.assertRaises(gdelt.FeedError):
                gdelt.parse_feed(payload)

    def test_rate_limit_timeout_invalid_response(self):
        for response, expected in [(httpx.Response(429),429),(httpx.TimeoutException("timeout"),504),
                                   (httpx.Response(200,request=httpx.Request("GET",gdelt.URL),text="invalid"),502)]:
            with patch.object(gdelt,"next_attempt",0), patch.object(gdelt.httpx,"get") as client:
                if isinstance(response,Exception):
                    client.side_effect = response
                else:
                    client.return_value = response
                with self.assertRaises(gdelt.FeedError) as raised:
                    gdelt.fetch()
                self.assertEqual(raised.exception.status,expected)


class ApiTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"GRAPH_SOURCE":"sample","ATMOGRAPH_LEDGER":folder+"/ledger.sqlite3",
                                                  "GDELT_INTERVAL_SECONDS":"0"}))
        self.client = self.enterContext(TestClient(app))

    def test_lifecycle(self):
        c = self.client
        def submit(title):
            r = c.post("/api/news/analyze",json={"title":title})
            self.assertEqual(r.status_code,200,r.text)
            return r.json()
        event = submit(HEADLINE)
        self.assertTrue(submit("  "+HEADLINE.lower()+" ")["duplicate"])
        self.assertEqual(len(Monitor().snapshot()[1]),1)
        self.assertEqual(c.get("/api/disruptions/"+event["id"]).json()["id"],event["id"])
        self.assertEqual(c.get("/api/nodes/PORT-RTM").json()["status"],"disrupted")
        self.assertEqual(c.get("/api/nodes/MKT-01").json()["status"],"exposed")
        self.assertEqual(c.get("/api/nodes/MKT-01").json()["disruption_evidence"]["id"], event["id"])
        path, = c.get("/api/nodes/MKT-01").json()["exposure_paths"]
        self.assertEqual(path["origin_id"], "PORT-RTM")
        self.assertEqual([step["target"] for step in path["steps"]],
                         ["SUP-03", "MFG-02", "HUB-01", "MKT-01"])
        self.assertEqual(c.get("/api/nodes/MKT-01/dependencies").json()["upstream"]["PORT-RTM"],4)
        self.assertEqual(c.get("/api/statistics").json()["active_disruptions"],1)
        submit("The strike at Rotterdam Port ended")
        self.assertEqual(c.get("/api/statistics").json()["exposed_nodes"],0)
        self.assertIsNone(c.get("/api/nodes/MKT-01").json()["disruption_evidence"])
        self.assertEqual(c.get("/api/nodes/MKT-01").json()["exposure_paths"], [])
        self.assertEqual(c.get("/api/disruptions").json()["total"],2)
        self.assertEqual(len(c.get("/api/news?offset=1&limit=1").json()["items"]),1)

    def test_url_dedup_and_revision(self):
        url = "https://example.org/report"
        def send(title, suffix=""):
            return self.client.post("/api/news/analyze",json={"title":title,"url":url+suffix}).json()
        send(HEADLINE, "?utm_source=reader")
        self.assertTrue(send(HEADLINE+" today")["duplicate"])
        self.assertFalse(send("The strike at Rotterdam Port ended")["duplicate"])

    def test_retracted_headline(self):
        report = analyze(Article(title=HEADLINE, text="The action was called off."), demo_network())
        self.assertEqual(report["risk_score"],0)
        self.assertEqual(report["matches"][0]["state"],"review")

    def test_routes(self):
        c = self.client
        legacy_nodes = c.get("/api/network").json()["nodes"]
        self.assertEqual(len(legacy_nodes), 8)
        self.assertEqual(set(legacy_nodes[0]), {"id", "name", "kind", "city", "country", "activity"})
        self.assertEqual(len(c.get("/api/graph").json()["nodes"]),9)
        self.assertEqual(c.get("/api/health").json()["source"],"sample")
        for path in ("/api/nodes/unknown","/api/disruptions/unknown","/api/nodes/unknown/dependencies"):
            self.assertEqual(c.get(path).status_code,404)
        self.assertEqual(c.get("/api/news?limit=0").status_code,422)
        self.assertEqual(c.post("/api/news/analyze",json={"title":"  "}).status_code,422)
        with patch("backend.api.fetch",return_value=[Article(title=HEADLINE)]*2):
            self.assertEqual(c.post("/api/news/fetch").json(),{"retrieved":2,"inserted":1,"duplicates":1})
        with patch("backend.api.fetch",side_effect=gdelt.FeedError(502,"Unavailable")):
            self.assertEqual(c.post("/api/news/fetch").status_code,502)
