"""Durable report ledger and atomic facility risk updates."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .analysis import analyze
from .database import database_name, read_network
from .exposure import project
from .network import demo_network


class Monitor:
    def __init__(self, driver=None, sec_graph=None, isolate_ledger=False):
        self.driver = driver
        self.local_graph = sec_graph if sec_graph is not None else (demo_network() if not driver else None)
        if not driver:
            filename = f"news-{sec_graph.ledger_key}.sqlite3" if sec_graph is not None else "news.sqlite3"
            configured = os.getenv("ATMOGRAPH_LEDGER")
            if configured:
                self.path = Path(configured)
                if isolate_ledger:
                    self.path = self.path.with_name(filename)
            else:
                self.path = Path(__file__).with_name(".local") / filename
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path)) as db:
                db.execute("CREATE TABLE IF NOT EXISTS news (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
                db.execute("CREATE UNIQUE INDEX IF NOT EXISTS news_url ON news(json_extract(payload, '$.url_key'))")

    def snapshot(self):
        if self.driver:
            with self.driver.session(database=database_name()) as session:
                return session.execute_read(lambda tx: (read_network(tx), self.history(tx)))
        with closing(sqlite3.connect(self.path)) as db:
            return self.local_graph, [json.loads(r[0]) for r in db.execute("SELECT payload FROM news ORDER BY rowid DESC")]

    @staticmethod
    def history(tx):
        return [json.loads(s) for s in tx.run("""
            MATCH (a:AtmoGraphNews) RETURN a.payload ORDER BY a.processed_at DESC
        """).value()]

    def ingest(self, article):
        graph, _ = self.snapshot()
        report = analyze(article, graph)
        if self.driver:
            with self.driver.session(database=database_name()) as session:
                return session.execute_write(self.write_graph, report)
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            cursor = db.execute("INSERT OR IGNORE INTO news VALUES (?, ?)", (report["id"], json.dumps(report)))
            if not cursor.rowcount:
                saved, = db.execute("SELECT payload FROM news WHERE id=? OR json_extract(payload, '$.url_key')=?", (report["id"],report["url_key"])).fetchone()
                return dict(json.loads(saved), duplicate=True)
            return dict(report, duplicate=False)

    def write_graph(self, tx, report):
        # Serialize event replay across workers. Schema constraints are installed by backend.seed.
        tx.run("MERGE (s:AtmoGraphState {id:'risk'}) SET s.revision=coalesce(s.revision,0)+1").consume()
        old = tx.run("MATCH (n:AtmoGraphNews) WHERE n.id=$id OR n.url_key=$url_key RETURN n.payload LIMIT 1",
                     id=report["id"], url_key=report["url_key"]).single()
        if old:
            return dict(json.loads(old[0]), duplicate=True)
        tx.run("""
            CREATE (a:AtmoGraphNews {id:$id, payload:$payload, processed_at:$at})
            SET a.url_key=$url_key, a.url=$url, a.title=$title, a.source=$source
        """, id=report["id"], payload=json.dumps(report), at=report["processed_at"], url_key=report["url_key"],
               url=report["url"], title=report["title"], source=report["source"]).consume()
        accepted = [m for m in report["matches"] if m["node_id"] and m["state"] != "review"]
        if accepted:
            tx.run("""
                MATCH (a:AtmoGraphNews {id:$id})
                MERGE (e:AtmoGraphDisruption {id:$id})
                SET e.source_url=$url, e.processed_at=$at, e.event_at=$event_at, e.risk_score=$score
                MERGE (a)-[:REPORTS]->(e)
                WITH e UNWIND $matches AS m
                MATCH (f:AtmoGraphFacility {id:m.node_id})
                MERGE (e)-[r:AFFECTS {category:m.category}]->(f)
                SET r.confidence=m.confidence, r.state=m.state
            """, id=report["id"], url=report["url"], at=report["processed_at"], event_at=report["event_at"],
                   score=report["risk_score"], matches=accepted).consume()
            states, _ = project(read_network(tx), self.history(tx))
            rows = [{"id": key, **state} for key, state in states.items()]
            tx.run("""
                UNWIND $rows AS row MATCH (f:AtmoGraphFacility {id:row.id})
                SET f.status=row.status, f.risk_score=row.risk_score, f.exposed_by=row.exposed_by,
                    f.disruption_type=row.disruption_type, f.source_url=row.source_url,
                    f.event_at=row.event_at, f.processed_at=row.processed_at
            """, rows=rows).consume()
        return dict(report, duplicate=False)


def is_event(report):
    return any(m["node_id"] and m["state"] != "review" for m in report["matches"])
