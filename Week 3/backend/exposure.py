"""Replay report history in event order, then follow directed shipping lanes."""
from collections import defaultdict, deque

from .analysis import RULES


def adjacency(graph, reverse=False):
    neighbors = defaultdict(list)
    for lane in graph.edges:
        a, b = lane.source, lane.target
        neighbors[b if reverse else a].append(a if reverse else b)
    return neighbors


def reachable(neighbors, origin):
    distances = {origin: 0}
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for other in neighbors[node]:
            if other not in distances:
                distances[other] = distances[node] + 1
                queue.append(other)
    del distances[origin]
    return distances


def exposure_paths(graph, target, origins):
    """Return one shortest directed route from each active upstream origin."""
    if not origins:
        return []
    incoming = adjacency(graph, reverse=True)
    next_hop = {target: None}
    queue = deque([target])
    while queue:
        node = queue.popleft()
        for upstream in sorted(incoming[node]):
            if upstream not in next_hop:
                next_hop[upstream] = node
                queue.append(upstream)
    lanes = {(edge.source, edge.target): edge for edge in graph.edges}
    names = {node.id: node.name for node in graph.nodes}
    paths = []
    for origin in origins:
        if origin not in next_hop or origin == target:
            continue
        steps = []
        node = origin
        while node != target:
            downstream = next_hop[node]
            edge = lanes[node, downstream]
            steps.append({"source_name": names[node], "target_name": names[downstream],
                          **edge.model_dump(mode="json")})
            node = downstream
        paths.append({"origin_id": origin, "origin_name": names[origin], "steps": steps})
    return paths


def project(graph, reports):
    active = {}
    for report in sorted(reports, key=lambda r: (r["event_at"] or r["observed_at"] or r["processed_at"], r["processed_at"])):
        for match in report["matches"]:
            key = (match["node_id"], match["category"])
            if key[0] and match["state"] == "active":
                active[key] = (report, match)
            elif match["state"] == "resolved":
                active.pop(key, None)
    states = {n.id: {"status": "normal", "risk_score": 0.0, "events": [], "exposed_by": []}
              for n in graph.nodes}
    downstream = adjacency(graph)
    for (node, category), (report, match) in active.items():
        if node not in states:
            continue
        state = states[node]
        state["events"].append(report["id"])
        score = match.get("risk_score", report["risk_score"])
        if score >= state["risk_score"]:
            state.update(risk_score=score, status="disrupted" if score >= RULES["high"] else "moderate",
                         disruption_type=category, source_url=report["url"], event_at=report["event_at"],
                         processed_at=report["processed_at"])
        for other in reachable(downstream, node):
            states[other]["exposed_by"].append(node)
    for s in states.values():
        s["exposed_by"] = sorted(set(s["exposed_by"]))
        if s["exposed_by"] and not s["events"]:
            s["status"] = "exposed"
    return states, len({r["id"] for r, _ in active.values()})
