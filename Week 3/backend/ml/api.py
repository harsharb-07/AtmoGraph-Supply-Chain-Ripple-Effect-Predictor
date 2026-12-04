"""Serve an explicitly synthetic Week 3 model without changing Week 2 risk states."""

from functools import lru_cache
import logging
import os
from pathlib import Path
from pickle import UnpicklingError

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ..exposure import adjacency, reachable

router = APIRouter(prefix="/api/predictions", tags=["Week 3 predictions"])
DEFAULT_MODEL = Path(__file__).parents[1] / ".local" / "delay-sage.pt"
THRESHOLD_DAYS = 2.0
log = logging.getLogger(__name__)


class Scenario(BaseModel):
    source_id: str = Field(min_length=1, max_length=80)
    severity: float = Field(ge=0.05, le=1)
    duration_days: float = Field(ge=1, le=30)


@lru_cache(maxsize=2)
def load_model(path, revision):
    import torch
    from .model import DelaySage

    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if checkpoint.get("format") != 1 or checkpoint["metrics"]["training_data"] != "synthetic":
        raise ValueError("Unsupported checkpoint format")
    model = DelaySage()
    model.load_state_dict(checkpoint["state_dict"])
    return model.eval(), checkpoint


def checkpoint_for(request):
    if request.app.state.source != "sample":
        raise HTTPException(409, "This checkpoint was evaluated on the synthetic demo graph. Use sample mode.")
    path = Path(os.getenv("ATMOGRAPH_DELAY_MODEL") or DEFAULT_MODEL)
    try:
        return load_model(path.resolve(), path.stat().st_mtime_ns)
    except FileNotFoundError:
        raise HTTPException(503, "Train the local model with python -m backend.ml.train.") from None
    except (ImportError, OSError, RuntimeError, UnpicklingError, TypeError, KeyError, AttributeError, ValueError) as error:
        log.warning("Delay checkpoint unavailable: %s", type(error).__name__)
        raise HTTPException(503, "Could not load the local model. Check the ML dependencies and retrain the checkpoint.") from None


@router.get("/status")
def status(request: Request):
    _, checkpoint = checkpoint_for(request)
    return {"model": "GraphSAGE", "training_data": "synthetic", "at_risk_threshold_days": THRESHOLD_DAYS,
            "trained_at": checkpoint["trained_at"], "metrics": checkpoint["metrics"]}


@router.post("")
def predict(request: Request, scenario: Scenario):
    model, checkpoint = checkpoint_for(request)
    import torch
    from .model import LAYERS, feature_matrix, graph_signature, topology

    graph, _ = request.app.state.monitor.snapshot()
    if graph_signature(graph) != checkpoint["graph"]:
        raise HTTPException(409, "The current graph differs from the training graph. Retrain before inference.")
    nodes, index, edges = topology(graph)
    if scenario.source_id not in index:
        raise HTTPException(404, "Unknown disruption source.")
    downstream = reachable(adjacency(graph), scenario.source_id)
    if not downstream:
        raise HTTPException(422, "Choose a disruption source with a downstream connection.")
    if any(hops > LAYERS for hops in downstream.values()):
        raise HTTPException(409, "The downstream route exceeds the trained model depth.")
    features = feature_matrix(graph, nodes, scenario.source_id, scenario.severity, scenario.duration_days)
    with torch.inference_mode():
        estimates = model(features, edges).clamp_min(0).tolist()
    predictions = []
    for node in nodes:
        if node.id not in downstream:
            continue
        days = round(estimates[index[node.id]], 2)
        predictions.append({"node_id": node.id, "name": node.name, "hops": downstream[node.id],
                            "delay_days": days, "at_risk": days >= THRESHOLD_DAYS})
    predictions.sort(key=lambda row: (-row["delay_days"], row["name"]))
    return {"model": "GraphSAGE", "training_data": "synthetic", "scenario": scenario,
            "at_risk_threshold_days": THRESHOLD_DAYS, "predictions": predictions}
