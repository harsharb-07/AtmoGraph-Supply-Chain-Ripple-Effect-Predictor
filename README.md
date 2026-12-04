# AtmoGraph — Supply Chain Ripple Effect Predictor

AtmoGraph helps a supply chain team trace how a reported disruption could affect downstream facilities and companies. The dashboard links news evidence to a directed graph, highlights potentially exposed nodes, and shows the path behind an alert.

The prototype covers the **Week 1 graph foundation**, **Week 2 disruption monitoring**, and a **Week 3 GraphSAGE experiment**. Exposure measures graph reachability. The Week 3 model estimates delay on simulated scenarios, with real shipment outcomes required for operational evaluation.

## What you can do

- Explore suppliers, factories, logistics hubs, ports and markets on an interactive graph.
- Fetch GDELT headlines or analyze a report manually with spaCy. Inspect entities, matches, risk evidence and event history.
- Open a reported disruption, filter to affected facilities, and inspect a shortest directed path from an active disruption source.
- In SEC mode, search by company name or ticker and open the source filing for each relationship on an exposure path.
- Test resolution by submitting a follow-up report. Active exposure clears, and the report stays in the history.

## Milestones

| Folder | Contents |
| --- | --- |
| [Week 1](Week%201/README.md) | Original synthetic dataset, FastAPI read endpoints, Neo4j seed script and React Flow dashboard. |
| [Week 2](Week%202/README.md) | News ingestion, NLP, risk and exposure tracking, interactive dashboard and optional SEC data mode. |
| [Week 2 progress report](Week%202/docs/week-2.md) | API reference, provenance, review walkthrough, test results and Week 3 data checklist. |
| [SAMPOQ setup guide](Week%202/docs/sec-dataset.md) | Pinned dataset download, company search, SEC walkthrough and browser verification. |
| [Week 3](Week%203/README.md) | Directed GraphSAGE training, held-out synthetic evaluation, inference API, and the predictive overlay. |

Each week contains a runnable snapshot. Weeks 1 and 2 share their default ports, and Week 3 uses ports 8003 and 5174 for a separate local demo.

## Architecture

```mermaid
flowchart LR
    A["GDELT headlines or manual report"] --> B["spaCy and disruption rules"]
    B --> C["Facility matching and event history"]
    D["Synthetic graph, Neo4j, or SAMPOQ CSV"] --> E["Directed exposure and route evidence"]
    C --> E
    E --> F["FastAPI"]
    F --> G["React and React Flow dashboard"]
```

| Layer | Technology |
| --- | --- |
| Frontend | React, Vite, React Flow and CSS. Canvas overview for larger graphs. |
| API and graph analysis | Python, FastAPI and directed breadth-first traversal. |
| NLP and news | spaCy English NER, custom entity patterns, GDELT DOC API and rule-based scoring. |
| Storage | Neo4j for graph and event persistence in database mode. SQLite news history for local sample and SEC modes. |
| Verification | Python unittest, Neo4j integration checks and Playwright with Chrome. |

## Datasets and evidence

| Source | Role in AtmoGraph |
| --- | --- |
| Synthetic fixture | Week 1 includes 8 facilities and 9 shipping lanes. Week 2 adds Rotterdam and a synthetic outbound lane for a repeatable disruption scenario. |
| SAMPOQ 10-K Supply-Chain Graph | Optional relationships extracted from SEC filings. The pinned November 2026 CSV has 16,240 records. The default Lithium Americas view has 40 organizations and 45 directed relationships. AtmoGraph builds a two-hop neighborhood, consolidates directed pairs and preserves filing links. [SAMPOQ · CC BY 4.0](https://huggingface.co/datasets/SAMPOQ/supply-chain-10k) |
| GDELT DOC | Supplies headline, publisher, URL and observation time for news discovery. Manual analysis supports a repeatable review when the upstream feed times out or rate-limits. [GDELT documentation](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) |
| OECD ICIO and IMF PortWatch | Provide historical industry and maritime context for selected demo nodes. [OECD ICIO](https://www.oecd.org/en/data/datasets/inter-country-input-output-tables.html) · [IMF PortWatch](https://portwatch.imf.org/) |
| IC-SPLC v2 | Anonymized graph used for large-network browser tests. [IC-SPLC v2 · CC BY 4.0](https://data.mendeley.com/datasets/txh3rrsh89/2) |

SEC relationships reflect what companies disclosed in their filings. An unresolved counterparty stays tied to its disclosing issuer. The filing date gives the date of disclosure, and the SEC snapshot supplies neither transit times nor observed delivery-delay labels.

## Run Week 2 locally

The verified environment used Python 3.13 and Node 22. In PowerShell, clone the repository, enter `Week 2`, and install the locked dependencies once.

```powershell
git clone https://github.com/harsharb-07/AtmoGraph-Supply-Chain-Ripple-Effect-Predictor.git
Set-Location -LiteralPath 'AtmoGraph-Supply-Chain-Ripple-Effect-Predictor/Week 2'
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock
npm.cmd --prefix frontend ci
```

Start FastAPI in the first terminal.

```powershell
$env:GRAPH_SOURCE = 'sample'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --reload-dir backend
```

Start Vite in a second terminal from the same `Week 2` directory.

```powershell
npm.cmd --prefix frontend run dev
```

Begin with the local sample, then follow the milestone guides to try SEC data or an AuraDB development instance. Keep credentials in a private environment file outside the checkout. [Dashboard](http://127.0.0.1:5173) · [API docs](http://127.0.0.1:8000/docs) · [SEC setup](Week%202/docs/sec-dataset.md) · [Aura setup](Week%202/docs/week-2.md#aura-development-instance)

### Review walkthrough

1. Open **News & disruptions** in sample mode and submit the hypothetical headline **Confirmed severe strike at Rotterdam Port for three days**.
2. Choose **View affected network**. Select an orange facility and inspect the exposure path from Rotterdam.
3. Submit **The strike at Rotterdam Port ended**. Verify that active exposure clears while both reports remain in the history.
4. For the SEC demonstration, start in SEC mode and explore **Lithium Americas (LAC)**. Use a hypothetical disruption report to trace exposure to **General Motors (GM)**. Open the source filing on the relationship.

## Week 2 API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Report API status and configured graph source. |
| GET | `/api/network` | Read the compatible Week 1 graph response. |
| GET | `/api/graph`, `/api/statistics` | Load the current graph, risk states and summary. |
| GET | `/api/nodes/{node_id}` | Show details, event evidence and exposure paths. |
| GET | `/api/nodes/{node_id}/dependencies` | List upstream and downstream nodes with their hop counts. |
| GET | `/api/sec/companies?q=LAC` | Find SEC filers by name or ticker in SEC mode. |
| GET | `/api/news`, `/api/disruptions`, `/api/disruptions/{event_id}` | Read news analysis and disruption history. |
| POST | `/api/news/fetch`, `/api/news/analyze` | Fetch a GDELT batch or analyze a supplied report. |

## Test results and performance

- **Nine automated backend tests passed.** The small, project-authored corpus covers 15 headlines and 34 annotated entities. Performance on independently labelled news remains unmeasured.
- **Local Neo4j and browser checks passed.** The review confirmed event storage, deduplication, exposure and resolution. The SEC browser check verified filing links, company switching and separate local news histories.
- **Team AuraDB and live GDELT verification remain open.** The final live GDELT ingestion check timed out. The repeatable review uses manual news analysis.

| Connected benchmark nodes | Directed relationships | Initial visible graph |
| ---: | ---: | ---: |
| 1,000 | 2,955 | 289 ms |
| 3,000 | 7,019 | 298 ms |
| 5,000 | 11,598 | 308 ms |

These measurements come from the recorded Week 2 Chrome benchmark on one workstation with real IC-SPLC graph extracts supplied to the frontend. They exclude Aura query time. [Methodology and reproduction commands](Week%202/docs/week-2.md#verification-and-benchmarks)

## Roadmap

- [x] **Week 1** — Set up the graph model, API, Neo4j seed and dashboard.
- [x] **Week 2** — Implement news analysis, risk and exposure tracking, filing-backed paths and interactive exploration.
- [x] **Week 3 prototype** — Train and evaluate GraphSAGE on synthetic scenarios and display downstream delay estimates.
- [ ] **Week 3 real-data validation** — Obtain linked shipment outcomes and compare the model against a time-based baseline on real deliveries.
- [ ] **Week 4** — Add real-time updates, forecast timelines, deployment and end-to-end release checks.

This is a review prototype. The data sources have partial coverage, and exposure paths can only follow relationships in the loaded graph.
