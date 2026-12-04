"""Export anonymized connected induced subgraphs from a local restored IC-SPLC v2 dump."""
import json
from collections import defaultdict, deque
from pathlib import Path

from neo4j import GraphDatabase


def main():
    with GraphDatabase.driver("bolt://127.0.0.1:17687") as driver:
        rows = driver.execute_query("""
            MATCH (a:EntityObj)-[:SupplyProductTo]->(b:EntityObj)
            RETURN DISTINCT id(a) AS a, id(b) AS b ORDER BY a,b
        """,database_="neo4j").records
    adjacent = defaultdict(set)
    for a,b in rows:
        adjacent[a].add(b)
        adjacent[b].add(a)
    root = max(adjacent,key=lambda n:len(adjacent[n]))
    order = []
    visited = {root}
    queue = deque([root])
    while queue and len(order)<5000:
        n = queue.popleft()
        order.append(n)
        for other in sorted(adjacent[n]-visited):
            visited.add(other)
            queue.append(other)
    assert len(order)==5000
    folder = Path("test-results")
    folder.mkdir(exist_ok=True)
    for size in (1000,3000,5000):
        ids = set(order[:size])
        nodes = [dict(id=str(n),name=f"Entity {n}",industry="Anonymized",kind="Organization",
                      country="Undisclosed", activity="IC-SPLC v2",city="",status="normal",risk_score=0) for n in order[:size]]
        edges = [dict(source=str(a),target=str(b)) for a,b in rows if a in ids and b in ids]
        (folder/f"ic-{size}.json").write_text(json.dumps(dict(nodes=nodes,edges=edges,source="ic-splc",
                statistics=dict(recent=[],active_disruptions=0,exposed_nodes=0,high_risk_nodes=0))),encoding="utf-8")
        print(size,len(edges))


if __name__ == "__main__":
    main()
