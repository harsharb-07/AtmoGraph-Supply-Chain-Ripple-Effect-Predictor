"""Train and evaluate GraphSAGE on simulated disruptions of the Week 2 demo graph."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random

import torch
from torch.nn.functional import smooth_l1_loss
from torch_geometric.data import Data
from torch_geometric.loader import DataLoader

from ..exposure import adjacency, reachable
from ..network import demo_network
from .api import DEFAULT_MODEL
from .model import DelaySage, feature_matrix, graph_signature, topology

SEED = 42


def scenarios(graph, count, seed):
    rng = random.Random(seed)
    nodes, _, edges = topology(graph)
    outgoing = adjacency(graph)
    inbound = {node.id: [] for node in nodes}
    for lane in graph.edges:
        inbound[lane.target].append(lane)
    origins = [node.id for node in nodes if outgoing[node.id]]
    for _ in range(count):
        origin = rng.choice(origins)
        severity = rng.uniform(0.05, 1)
        duration = rng.uniform(1, 30)
        distance = reachable(outgoing, origin)
        effect = {origin: duration * severity}
        for target in sorted(distance, key=distance.get):
            # Only earlier arrival levels contribute to this simulated label.
            parents = [effect[lane.source] * (0.77 + min(lane.days, 25) * 0.008)
                       for lane in inbound[target] if lane.source in effect
                       and (lane.source == origin or distance.get(lane.source, 0) < distance[target])]
            if parents:
                effect[target] = max(0.0, max(parents) * rng.uniform(0.86, 1.14) - rng.uniform(0.1, 0.55))
            else:
                effect[target] = 0.0
        yield Data(
            x=feature_matrix(graph, nodes, origin, severity, duration),
            edge_index=edges,
            y=torch.tensor([effect.get(node.id, 0.0) for node in nodes], dtype=torch.float32),
            downstream=torch.tensor([node.id in distance for node in nodes], dtype=torch.bool),
        )


@torch.inference_mode()
def metrics(model, loader, baseline):
    errors, baseline_errors = [], []
    model.eval()
    for batch in loader:
        actual = batch.y[batch.downstream]
        predictions = model(batch.x, batch.edge_index)[batch.downstream].clamp_min(0)
        errors.append(predictions - actual)
        baseline_errors.append(baseline - actual)
    error = torch.cat(errors)
    return {"mae_days": round(error.abs().mean().item(), 3),
            "rmse_days": round(error.square().mean().sqrt().item(), 3),
            "median_baseline_mae_days": round(torch.cat(baseline_errors).abs().mean().item(), 3),
            "downstream_targets": error.numel()}


def train(output, epochs):
    torch.manual_seed(SEED)
    torch.set_num_threads(1)
    graph = demo_network()
    training = list(scenarios(graph, 480, SEED))
    validation = list(scenarios(graph, 120, SEED + 1))
    test = list(scenarios(graph, 120, SEED + 2))
    median = torch.cat([sample.y[sample.downstream] for sample in training]).median()
    train_loader = DataLoader(training, batch_size=48, shuffle=True,
                              generator=torch.Generator().manual_seed(SEED))
    validation_loader = DataLoader(validation, batch_size=64)
    model = DelaySage()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.004)
    best_mae = float("inf")
    for epoch in range(1, epochs + 1):
        model.train()
        for batch in train_loader:
            optimizer.zero_grad()
            output_days = model(batch.x, batch.edge_index)
            loss = smooth_l1_loss(output_days[batch.downstream], batch.y[batch.downstream])
            loss.backward()
            optimizer.step()
        validation_mae = metrics(model, validation_loader, median)["mae_days"]
        if validation_mae < best_mae:
            best_mae = validation_mae
            best_epoch = epoch
            best_state = deepcopy(model.state_dict())
    model.load_state_dict(best_state)
    summary = {"training_data": "synthetic", "seed": SEED, "train_scenarios": len(training),
               "validation_scenarios": len(validation), "test_scenarios": len(test),
               "epochs": epochs, "best_epoch": best_epoch,
               "validation_mae_days": best_mae,
               "train_median_days": round(median.item(), 3),
               **metrics(model, DataLoader(test, batch_size=64), median)}
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(".tmp")
    torch.save({"format": 1, "graph": graph_signature(graph), "state_dict": best_state,
                "metrics": summary, "trained_at": datetime.now(timezone.utc).isoformat()}, temp)
    os.replace(temp, output)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--epochs", type=int, default=130)
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error("--epochs must be positive")
    train(args.output, args.epochs)
