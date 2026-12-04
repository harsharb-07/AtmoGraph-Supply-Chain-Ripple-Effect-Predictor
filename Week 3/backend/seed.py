"""Run from the repository root with python -m backend.seed."""

from neo4j import ManagedTransaction
from neo4j.exceptions import DriverError, Neo4jError

from .database import configure, database_name, open_driver
from .network import Network, demo_network


def upsert(tx: ManagedTransaction, graph: Network) -> None:
    tx.run("""
        UNWIND $rows AS row
        MERGE (f:AtmoGraphFacility {id: row.id})
        SET f += row
    """, rows=[node.model_dump() for node in graph.nodes]).consume()
    tx.run("""
        UNWIND $rows AS row
        MATCH (a:AtmoGraphFacility {id: row.source}), (b:AtmoGraphFacility {id: row.target})
        MERGE (a)-[r:SHIPS_TO]->(b)
        SET r.days = row.days
    """, rows=[lane.model_dump() for lane in graph.edges]).consume()


def main() -> None:
    if configure() != "neo4j":
        raise SystemExit("Choose GRAPH_SOURCE=neo4j in your private configuration before seeding Aura.")
    graph = demo_network()
    with open_driver() as driver, driver.session(database=database_name()) as session:
        session.run("""
            CREATE CONSTRAINT atmograph_facility_id IF NOT EXISTS
            FOR (f:AtmoGraphFacility) REQUIRE f.id IS UNIQUE
        """).consume()
        for statement in (
            "CREATE CONSTRAINT atmograph_news_id IF NOT EXISTS FOR (a:AtmoGraphNews) REQUIRE a.id IS UNIQUE",
            "CREATE CONSTRAINT atmograph_event_id IF NOT EXISTS FOR (e:AtmoGraphDisruption) REQUIRE e.id IS UNIQUE",
            "CREATE CONSTRAINT atmograph_lock_id IF NOT EXISTS FOR (s:AtmoGraphState) REQUIRE s.id IS UNIQUE",
        ):
            session.run(statement).consume()
        session.execute_write(upsert, graph)
    print(f"Seeded {len(graph.nodes)} facilities and {len(graph.edges)} lanes.")


if __name__ == "__main__":
    try:
        main()
    except (DriverError, Neo4jError):
        raise SystemExit("Aura seed failed. Check instance status, network, credentials and write permissions.") from None
