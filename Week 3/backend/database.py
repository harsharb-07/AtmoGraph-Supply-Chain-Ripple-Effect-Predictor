"""Database access shared by the API and the explicit seed command."""

import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import Driver, GraphDatabase, ManagedTransaction

from .network import Network


def configure() -> str:
    configured_path = os.getenv("ATMOGRAPH_ENV_FILE")
    path = Path(configured_path) if configured_path else Path(__file__).with_name(".env")
    if configured_path and not path.is_file():
        raise ValueError("ATMOGRAPH_ENV_FILE must point to an existing private configuration file")
    load_dotenv(path, interpolate=False)
    source = os.getenv("GRAPH_SOURCE", "sample")
    if source not in {"sample", "neo4j", "sec"}:
        raise ValueError("GRAPH_SOURCE must be sample, neo4j or sec")
    return source


def open_driver() -> Driver:
    uri = os.getenv("NEO4J_URI", "")
    username = os.getenv("NEO4J_USERNAME")
    password = os.getenv("NEO4J_PASSWORD")
    if not uri.startswith("neo4j+s://") or not username or not password:
        raise ValueError("Set an encrypted Aura URI, username and password in your private configuration")
    return GraphDatabase.driver(uri, auth=(username, password), connection_timeout=5,
                                connection_acquisition_timeout=10, max_transaction_retry_time=5)


def database_name() -> str:
    return os.getenv("NEO4J_DATABASE", "neo4j")


def read_network(tx: ManagedTransaction) -> Network:
    nodes = tx.run("""
        MATCH (f:AtmoGraphFacility)
        RETURN properties(f) AS facility ORDER BY f.id
    """).value("facility")
    edges = tx.run("""
        MATCH (a:AtmoGraphFacility)-[r:SHIPS_TO]->(b:AtmoGraphFacility)
        RETURN a.id AS source, b.id AS target, r.days AS days ORDER BY source, target
    """).data()
    return Network(nodes=nodes, edges=edges)
