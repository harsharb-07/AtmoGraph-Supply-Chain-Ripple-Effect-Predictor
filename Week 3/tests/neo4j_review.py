"""Integration check against the disposable loopback database on port 17687 only."""
from unittest.mock import patch
from uuid import uuid4

from neo4j import GraphDatabase

from backend import seed
from backend.analysis import Article
from backend.monitor import Monitor


def run():
    with GraphDatabase.driver("bolt://127.0.0.1:17687") as driver:
        driver.verify_connectivity()
        with patch.object(seed, "configure", return_value="neo4j"), patch.object(seed,"open_driver",
                side_effect=lambda: GraphDatabase.driver("bolt://127.0.0.1:17687")):
            seed.main()
            seed.main()
        monitor = Monitor(driver)
        token = uuid4().hex[:8]
        article = Article(title="Confirmed severe strike at Rotterdam Port",text="Review run "+token)
        result = monitor.ingest(article)
        assert monitor.ingest(article)["duplicate"]
        records = driver.execute_query("""
            MATCH (a:AtmoGraphNews)-[:REPORTS]->(e:AtmoGraphDisruption {id:$id})
                  -[r:AFFECTS]->(f:AtmoGraphFacility)
            RETURN f.id, f.status, r.confidence
        """, id=result["id"],database_="neo4j").records
        assert [tuple(r.values()) for r in records] == [("PORT-RTM","disrupted",1.0)]
        query = "MATCH (f:AtmoGraphFacility {id:'MKT-01'}) RETURN f.status"
        assert driver.execute_query(query,database_="neo4j").records[0][0]=="exposed"
        monitor.ingest(Article(title="The strike at Rotterdam Port ended",text="Review run "+token))
        assert driver.execute_query(query,database_="neo4j").records[0][0]=="normal"
        print("Neo4j connectivity, repeat seed, atomic risk write, event deduplication, exposure and resolution passed.")


if __name__ == "__main__":
    run()
