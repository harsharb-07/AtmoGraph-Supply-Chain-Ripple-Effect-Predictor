"""Build an AtmoGraph neighborhood from a SAMPOQ 10-K CSV snapshot."""

import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path

from pydantic import BaseModel

from .network import Facility, Lane, Network

DATASET_URL = "https://huggingface.co/datasets/SAMPOQ/supply-chain-10k"
DEFAULT_CSV = Path(__file__).with_name(".local") / "sampoq-supply-chain-2026-11-30.csv"
FIELDS = {"source_ticker", "source_cik", "source_name", "relation_type",
          "related_name", "related_ticker", "filing_date", "filing_accession"}


class Filing(BaseModel):
    date: date
    url: str


class Relationship(Lane):
    days: None = None
    filings: list[Filing]


class SecNetwork(Network):
    edges: list[Relationship]
    dataset_url: str = DATASET_URL
    focus_id: str
    ledger_key: str


def normalized_name(name):
    words = re.findall(r"[^\W_]+", name.casefold())
    while words and words[-1] in {"inc", "corp", "corporation", "company", "co", "ltd", "limited", "llc", "plc"}:
        words.pop()
    return " ".join(words)


@dataclass
class SecSnapshot:
    names: dict
    aliases: dict
    filings: dict
    neighbors: dict
    issuers_by_ticker: dict
    revision: str

    def search(self, query, limit):
        query = query.casefold().strip()
        matches = []
        for ticker, candidates in self.issuers_by_ticker.items():
            if len(candidates) != 1:
                continue
            issuer, = candidates
            name = self.names[issuer]
            if query in ticker.casefold() or query in name.casefold():
                matches.append((ticker.casefold() != query, name.casefold(), ticker, name))
        return [{"ticker": ticker, "name": name} for _, _, ticker, name in sorted(matches)[:limit]]

    def network(self, ticker: str) -> SecNetwork:
        anchors = self.issuers_by_ticker.get(ticker.strip().upper(), set())
        if len(anchors) != 1:
            raise ValueError(f"Choose a ticker with exactly one issuer CIK in this snapshot ({ticker}).")
        anchor, = anchors
        included = {anchor}
        frontier = {anchor}
        for _ in range(2):
            frontier = {neighbor for node in frontier for neighbor in self.neighbors.get(node, [])} - included
            included.update(frontier)
        edges = [
            Relationship(source=source, target=target, filings=sorted(self.filings[source, target].values(),
                         key=lambda filing: (filing.date, filing.url), reverse=True))
            for source in sorted(included)
            for target in sorted(self.neighbors.get(source, set()) & included)
            if (source, target) in self.filings
        ]
        nodes = [
            Facility(id=key, name=self.names[key], kind="Organization", city="", country="Undisclosed",
                     industry="Undisclosed", activity="SEC 10-K relationship",
                     aliases=sorted((self.aliases.get(key, set()) | {normalized_name(self.names[key])})
                                    - {self.names[key], ""}))
            for key in sorted(included)
        ]
        return SecNetwork(nodes=nodes, edges=edges, focus_id=anchor,
                          ledger_key=f"{anchor}-{self.revision}")


def load_sec_snapshot(path: Path) -> SecSnapshot:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not FIELDS.issubset(reader.fieldnames or []):
            raise ValueError("The SAMPOQ CSV is missing expected filing fields.")
        rows = [{key: row[key].strip() for key in FIELDS} for row in reader]

    by_ticker = defaultdict(set)
    by_ticker_and_name = defaultdict(set)
    issuers = {}
    for row in rows:
        cik = row["source_cik"]
        if not re.fullmatch(r"\d{10}", cik) or not row["source_name"]:
            raise ValueError("The SAMPOQ CSV has an invalid issuer CIK or name.")
        key = f"SEC-{cik}"
        issuers[key] = row["source_name"]
        symbol = row["source_ticker"].upper()
        if symbol:
            by_ticker[symbol].add(key)
            by_ticker_and_name[symbol, normalized_name(row["source_name"])].add(key)

    names = dict(issuers)
    aliases = defaultdict(set)
    filings = defaultdict(dict)
    neighbors = defaultdict(set)
    for row in rows:
        issuer = f"SEC-{row['source_cik']}"
        name = row["related_name"]
        accession = row["filing_accession"]
        relation = row["relation_type"]
        if not name or relation not in {"customer", "supplier"} or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
            raise ValueError("The SAMPOQ CSV has an invalid relationship or filing accession.")
        candidates = by_ticker_and_name[row["related_ticker"].upper(), normalized_name(name)]
        if len(candidates) == 1:
            counterparty, = candidates
            aliases[counterparty].add(name)
        else:
            # Unresolved names are scoped to their disclosing issuer.
            identity = f"{issuer}|{name.casefold()}|{row['related_ticker'].upper()}"
            counterparty = "SEC-NAMED-" + sha256(identity.encode()).hexdigest()[:20]
        if issuer == counterparty:
            continue
        names.setdefault(counterparty, name)
        source, target = (issuer, counterparty) if relation == "customer" else (counterparty, issuer)
        cik = int(row["source_cik"])
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{accession}-index.html"
        filings[source, target][url] = Filing(date=date.fromisoformat(row["filing_date"]), url=url)
        neighbors[source].add(target)
        neighbors[target].add(source)

    return SecSnapshot(names, aliases, filings, neighbors, by_ticker, sha256(path.read_bytes()).hexdigest()[:16])


def load_sec_network(path: Path, ticker: str) -> SecNetwork:
    return load_sec_snapshot(path).network(ticker)
