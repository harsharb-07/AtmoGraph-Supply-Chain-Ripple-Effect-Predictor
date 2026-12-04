"""Live integration probe. Writes the returned metadata to an isolated sample ledger."""
import os
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.main import app


def main():
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
        "GRAPH_SOURCE":"sample", "ATMOGRAPH_LEDGER":folder+"/gdelt.sqlite3", "GDELT_INTERVAL_SECONDS":"0"
    }), TestClient(app) as client:
        result = client.post("/api/news/fetch")
        print(result.status_code, result.json())
        result.raise_for_status()
        rows = client.get("/api/news?limit=100").json()["items"]
        print("Relevant reports", sum(r["relevant"] for r in rows), "of",len(rows))
        assert all(r["url"] and r["source"] and r["observed_at"] for r in rows)


if __name__ == "__main__":
    main()
