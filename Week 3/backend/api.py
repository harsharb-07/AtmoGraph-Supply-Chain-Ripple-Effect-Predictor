"""Week 2 monitoring routes."""
import asyncio
import logging
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request

from .analysis import Article, RULES
from .exposure import adjacency, exposure_paths, project, reachable
from .gdelt import FeedError, fetch
from .monitor import is_event

router = APIRouter(prefix="/api")
log = logging.getLogger("uvicorn.error")


def monitor_for(request):
    state = request.app.state
    ticker = request.query_params.get("sec_ticker", "").strip().upper()
    if state.sec_snapshot is None or not ticker or ticker == state.sec_ticker:
        return state.monitor
    try:
        return state.sec_monitor(ticker)
    except ValueError:
        raise HTTPException(404, "Ticker is unavailable or ambiguous in the SEC snapshot.") from None


@router.get("/sec/companies")
def sec_companies(request: Request, q: str = Query("", max_length=100), limit: int = Query(12, ge=1, le=25)):
    snapshot = request.app.state.sec_snapshot
    if snapshot is None:
        raise HTTPException(404, "Company search is available in SEC mode.")
    return snapshot.search(q, limit)


def snapshot(request):
    graph, reports = monitor_for(request).snapshot()
    states, active = project(graph, reports)
    return graph, reports, states, active


def statistics(graph, reports, states, active):
    return {"nodes": len(graph.nodes), "relationships": len(graph.edges), "active_disruptions": active,
            "high_risk_nodes": sum(s["risk_score"] >= RULES["high"] for s in states.values()),
            "exposed_nodes": sum(s["status"] == "exposed" for s in states.values()),
            "recent": [r for r in reports if is_event(r)][:5]}


@router.get("/graph")
def graph_data(request: Request):
    graph, reports, states, active = snapshot(request)
    result = {"nodes": [dict(n.model_dump(), **states[n.id]) for n in graph.nodes],
            "edges": [e.model_dump() for e in graph.edges], "source": request.app.state.source,
            "statistics": statistics(graph, reports, states, active)}
    if result["source"] == "sec":
        ticker = request.query_params.get("sec_ticker", "").strip().upper()
        result.update(dataset_url=graph.dataset_url, focus_id=graph.focus_id,
                      focus_ticker=ticker or request.app.state.sec_ticker)
    return result


@router.get("/statistics")
def stats(request: Request):
    return statistics(*snapshot(request))


@router.get("/nodes/{node_id}/dependencies")
def dependencies(request: Request, node_id: str):
    graph, _ = monitor_for(request).snapshot()
    if not any(n.id == node_id for n in graph.nodes):
        raise HTTPException(404, "Unknown facility ID.")
    return {"upstream": reachable(adjacency(graph, reverse=True), node_id),
            "downstream": reachable(adjacency(graph), node_id)}


@router.get("/nodes/{node_id}")
def details(request: Request, node_id: str):
    graph, reports, states, _ = snapshot(request)
    node = next((n for n in graph.nodes if n.id == node_id), None)
    if not node:
        raise HTTPException(404, "Unknown facility ID.")
    neighbors = set(adjacency(graph)[node_id] + adjacency(graph, True)[node_id])
    context = json.loads(Path(__file__).with_name("data").joinpath("icio_context.json").read_bytes())
    country = {"Netherlands":"NLD", "Malaysia":"MYS", "Vietnam":"VNM"}.get(node.country)
    context["links"] = [link for link in context["links"] if country in
                        {link["origin"].split("_")[0], link["target"].split("_")[0]}]
    state = states[node_id]
    evidence_ids = set(state["events"])
    for origin in state["exposed_by"]:
        evidence_ids.update(states[origin]["events"])
    direct = next((report for report in reports if report["id"] in state["events"]), None)
    evidence = direct or next((report for report in reports if report["id"] in evidence_ids), None)
    return {**node.model_dump(), **state, "industry_context":context,
            "disruption_evidence": evidence,
            "exposure_paths": exposure_paths(graph, node_id, state["exposed_by"]),
            "connected": [n.model_dump() for n in graph.nodes if n.id in neighbors],
            "recent": [r for r in reports if any(m["node_id"] == node_id for m in r["matches"])][:5]}


@router.get("/news")
def news(request: Request, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    _, rows = monitor_for(request).snapshot()
    return {"total": len(rows), "items": rows[offset:offset+limit]}


@router.get("/disruptions")
def disruptions(request: Request, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    _, reports = monitor_for(request).snapshot()
    rows = [r for r in reports if is_event(r)]
    return {"total": len(rows), "items": rows[offset:offset+limit]}


@router.get("/disruptions/{event_id}")
def event(request: Request, event_id: str):
    _, reports = monitor_for(request).snapshot()
    for report in reports:
        if report["id"] == event_id and is_event(report):
            return report
    raise HTTPException(404, "Unknown disruption ID.")


@router.post("/news/analyze")
def manual(request: Request, article: Article):
    result = monitor_for(request).ingest(article)
    log.info("Analyzed article %s duplicate=%s", result["id"][:12], result["duplicate"])
    return result


def ingest_feed(monitor):
    articles = fetch()
    inserted = 0
    for article in articles:
        inserted += not monitor.ingest(article)["duplicate"]
    return {"retrieved": len(articles), "inserted": inserted, "duplicates": len(articles)-inserted}


@router.post("/news/fetch")
def refresh(request: Request):
    try:
        return ingest_feed(monitor_for(request))
    except FeedError as exc:
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        raise HTTPException(exc.status, str(exc), headers=headers) from None


async def poll(monitor, interval, stop):
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), interval)
        except TimeoutError:
            try:
                await asyncio.to_thread(ingest_feed, monitor)
            except Exception as exc:
                log.warning("Scheduled GDELT fetch failed (%s)", type(exc).__name__)
