"""Week 1 graph contract and synthetic reference data."""

import json
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator


class FacilityIdentity(BaseModel):
    id: str
    name: str
    kind: Literal["Supplier", "Factory", "Hub", "Market", "Port", "Organization"]
    city: str
    country: str
    activity: str


class Facility(FacilityIdentity):
    industry: str = 'Electronics'
    aliases: list[str] = Field(default_factory=list)


class Lane(BaseModel):
    source: str
    target: str
    days: int = Field(gt=0, description="Synthetic baseline transit time in days")


class Network(BaseModel):
    nodes: list[Facility]
    edges: list[Lane]

    @model_validator(mode="after")
    def check_references(self) -> Self:
        ids = {node.id for node in self.nodes}
        if len(ids) != len(self.nodes):
            raise ValueError("Facility IDs must be unique")
        pairs = {(lane.source, lane.target) for lane in self.edges}
        if len(pairs) != len(self.edges):
            raise ValueError("Each directed lane must be unique")
        if any(source not in ids or target not in ids for source, target in pairs):
            raise ValueError("Every lane must connect two known facilities")
        return self


def load_sample() -> Network:
    path = Path(__file__).parent / "data" / "network.json"
    return Network.model_validate_json(path.read_bytes())


def demo_network() -> Network:
    baseline = load_sample().model_dump()
    extra = json.loads(Path(__file__).with_name('data').joinpath('port_demo.json').read_bytes())
    return Network(**{key: baseline[key] + extra[key] for key in baseline})
