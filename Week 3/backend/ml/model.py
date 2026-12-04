"""Directed node regression and shared feature construction."""
import hashlib
import json

import torch
from torch import nn
from torch_geometric.nn import SAGEConv

KINDS = ("Port", "Supplier", "Factory", "Hub", "Market", "Organization")
FEATURES = 4 + len(KINDS)
HIDDEN = 32
LAYERS = 4


def graph_signature(graph):
    payload = [
        sorted((node.id, node.kind) for node in graph.nodes),
        sorted((edge.source, edge.target, edge.days) for edge in graph.edges),
    ]
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def topology(graph):
    nodes = sorted(graph.nodes, key=lambda node: node.id)
    index = {node.id: i for i, node in enumerate(nodes)}
    edges = torch.tensor([(index[lane.source], index[lane.target]) for lane in graph.edges],
                         dtype=torch.long).reshape(-1, 2).t().contiguous()
    return nodes, index, edges


def feature_matrix(graph, nodes, source, severity, duration_days):
    inbound = {node.id: [] for node in nodes}
    for edge in graph.edges:
        inbound[edge.target].append(edge.days)
    return torch.tensor([
        [severity if node.id == source else 0.0, duration_days / 30 if node.id == source else 0.0,
         len(inbound[node.id]) / len(nodes),
         sum(inbound[node.id]) / max(1, len(inbound[node.id])) / 30,
         *[float(node.kind == kind) for kind in KINDS]]
        for node in nodes
    ], dtype=torch.float32)


class DelaySage(nn.Module):
    """One message-passing step per hop, sending supplier messages downstream."""

    def __init__(self):
        super().__init__()
        self.layers = nn.ModuleList([
            SAGEConv(FEATURES if layer == 0 else HIDDEN, HIDDEN)
            for layer in range(LAYERS)
        ])
        self.regression = nn.Linear(HIDDEN, 1)

    def forward(self, x, edge_index):
        for layer in self.layers:
            x = layer(x, edge_index).relu()
        return self.regression(x).squeeze(-1)
