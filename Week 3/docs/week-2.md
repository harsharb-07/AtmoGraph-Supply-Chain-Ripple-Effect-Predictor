# AtmoGraph Week 2 progress report

Week 2 takes English supply-chain news through entity extraction, facility matching, event storage, rule-based scoring and directed downstream exposure. The dark React Flow dashboard adds live news, filters, alert totals and facility details. The original Week 1 JSON fixture and API remain available.

## Run locally

From the repository root in PowerShell, install the dependencies once. The verified environment used Python 3.13.5 and Node 22.17.0. The backend lockfile installs spaCy, its English model and HTTPX along with the existing dependencies. React uses the existing package lock.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock
npm.cmd --prefix frontend ci
```

Start FastAPI and Vite in separate terminals.

```powershell
# Terminal A
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --reload-dir backend

# Terminal B
npm.cmd --prefix frontend run dev
```

Vite forwards /api calls to FastAPI on port 8000. CORS allows the two explicit localhost Vite origins. If port 5173 is occupied, check whether it already serves AtmoGraph before starting a second copy. Sample mode reads nine facilities and ten lanes and persists news under ignored `backend/.local/news.sqlite3`. Set `ATMOGRAPH_LEDGER` to a fresh file for a repeatable demo. [Dashboard](http://127.0.0.1:5173) · [FastAPI docs](http://127.0.0.1:8000/docs)

### Aura development instance

Create the private config outside OneDrive as described in the root README. Set the encrypted Aura URI, username, password, database and `GRAPH_SOURCE=neo4j` there. The seed account requires schema/write access. The application account requires access to read the graph and write article, event and facility state. The seed merges demo records by stable ID. Use a team development instance.

```powershell
$env:ATMOGRAPH_ENV_FILE = Join-Path $env:LOCALAPPDATA 'AtmoGraph\aura.env'
.\.venv\Scripts\python.exe -m backend.seed
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --reload-dir backend
```

Optional periodic ingestion uses `GDELT_INTERVAL_SECONDS=300` in the backend environment and a single API worker. Zero disables it. The first poll runs after one interval. The dashboard refreshes every minute and after manual actions.

## Architecture and NLP

1. **Ingest.** GDELT DOC ArtList yields headline, source domain, URL and first-seen time. Manual entry accepts a title and optional permitted text. The pipeline normalizes Unicode, spaces and HTML markup, validates lengths, and handles malformed responses, timeouts and HTTP 429 with cooldown. Publisher pages are never fetched.
2. **Extract and classify.** spaCy `en_core_web_sm` and a case-insensitive EntityRuler recognize graph aliases, major ports, countries, regions, organizations, industries and disruption signals. DATE spans preserve wording, structured event time accepts an explicit timezone-aware value, and duration is extracted only when present. Eight categories and configurable scoring weights live in `backend/data/rules.json`.
3. **Match.** An exact unique facility name or alias in a disruption sentence maps to a stable ID. Confidence 1.0 represents a unique dictionary match. Bare cities and ambiguous aliases cannot activate facilities. Uncertain or compound evidence can go to review. A resolved report clears that facility/category slot and retains history.
4. **Persist.** Neo4j uses the existing driver. One transaction serializes risk updates and inserts an `AtmoGraphNews` record and, for accepted evidence, an `AtmoGraphDisruption` connected through `REPORTS` and `AFFECTS`. The latter holds category, disposition and confidence. Facility properties hold current risk, status and provenance. Stable record IDs, canonical URL signatures and constraints prevent duplicate writes. Sample mode uses SQLite.
5. **Trace.** Breadth-first traversal over directed `SHIPS_TO` lanes returns minimum hop counts in both directions and handles cycles. Green denotes normal, yellow moderate direct risk, orange potential exposure and red high-severity direct disruption. Risk is configurable rule-based evidence, and exposure indicates graph reachability. Prediction remains a later milestone.
6. **Render.** React reads graph and statistics together and fetches details for the selected facility. The map supports search, country/industry/type/status filters, pan, zoom and dependency highlighting. Small graphs have a minimap and built-in fit. Above 150 facilities the interactive view renders a buffered window, and **Fit entire network** draws all nodes and edges on canvas. Crossing links remain visible in that overview.

## API

| Endpoint | Result |
| --- | --- |
| GET /api/health | Liveness and configured source |
| GET /api/network | Original Week 1 response contract |
| GET /api/graph | Facilities, edges, risk and summary |
| GET /api/nodes/{node_id} | Facility details, connections, recent evidence and industry context |
| GET /api/statistics | Graph totals, active disruptions, high risk and exposure |
| GET /api/news | Article and NLP history |
| POST /api/news/fetch | One GDELT batch and insertion counts |
| POST /api/news/analyze | Analyze and persist a supplied article |
| GET /api/disruptions | Accepted event and resolution history |
| GET /api/disruptions/{event_id} | Event evidence and provenance |
| GET /api/nodes/{node_id}/dependencies | Upstream and downstream minimum hops |

The news and disruptions lists accept `offset` and `limit` (1–100). Manual input requires `title` and accepts `text`, `url`, `source`, `observed_at` and `event_at`. Time fields take timezone-aware timestamps. Expected errors include 404 for unknown IDs, 422 for invalid input, 429 and Retry-After for rate limits, 502/504 for upstream failures and 503 for Neo4j faults. Manual-analysis logs use report fingerprints.

## Data provenance

| Source | Verified use |
| --- | --- |
| Week 1 JSON | Eight original facilities and nine lanes. The Week 2 overlay adds Rotterdam and one synthetic shipment to the fictional Straits Metals. |
| GDELT | Open discovery metadata. An initial live DOC request returned 25 valid records. Later attempts exercised rate-limit and timeout handling. [GDELT documentation](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) |
| IMF PortWatch | Checked the Rotterdam record for port1114 on 10 October 2025. The service reported six container calls. The node details link to the observation as historical context. [Daily port activity schema](https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Ports_Data/FeatureServer/0) · [IMF terms](https://www.imf.org/en/about/copyright-and-terms) |
| OECD ICIO | Verified the official legacy CSV for 2015 after the bulk host returned HTTP 403. Extracted two positive aggregate flows linking Dutch transportation/storage, Malaysian fabricated metals and Vietnamese electronics-related manufacturing. The application displays country-level historical context with provenance. [OECD tables](https://www.oecd.org/en/data/datasets/inter-country-input-output-tables.html) · [OECD terms](https://www.oecd.org/en/about/terms-conditions.html) |
| Disruption monitoring repository | General code and data are CC BY-NC 4.0, with CC BY-SA on specified Wikipedia-derived material. Company evaluation uses project-authored labels. External evaluation remains open. [Repository and licence](https://github.com/sara-almahri/supply-chain-disruption-monitoring) |
| IC-SPLC v2 | Peter King, 2026, CC BY 4.0. Verified the dump SHA-256, restored it locally, and counted 109,403 anonymized nodes and 115,796 directed relationships. Test extracts preserve directed pairs, combine repeated pairs across years and use anonymous display IDs. [Dataset and licence](https://data.mendeley.com/datasets/txh3rrsh89/2) |

## Verification and benchmarks

Nine automated tests passed. Coverage includes malformed inputs and API failures, canonical duplicates, cancelled strikes, resolved events, ambiguous aliases, unrelated reports, all API routes and direct versus indirect exposure. On 15 project-authored headline cases the selected entity labels had **34 true positives, zero false positives and zero false negatives**, giving micro precision, recall and F1 of **1.000**. That measures exact text/label pairs on the checked-in regression corpus. Accuracy on independently labelled publisher text remains unmeasured.

The disposable Neo4j Community 5.26.0 test verified connectivity, repeat seeding, event and property writes, duplicate prevention, and resolution. A production Chrome smoke test submitted a report through the UI and verified the affected network, supplier click and search using the local Neo4j backend. Team Aura remains to be verified.

| Connected nodes | Directed pairs | Initial visible graph | Search | Zoom | Pan | Full overview |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 2,955 | 289 ms | 40 ms | 248 ms | 133 ms | 90 ms |
| 3,000 | 7,019 | 298 ms | 40 ms | 77 ms | 116 ms | 65 ms |
| 5,000 | 11,598 | 308 ms | 40 ms | 78 ms | 106 ms | 56 ms |

These are headless Chrome 158 production UI measurements at 1440×900 on the local workstation. The browser harness supplied the real graph extracts as API responses and used 36 visible cards initially. Timings include automation and two animation frames and exclude Aura query time. The 5,000-node run recorded a 54 ms task. The other two runs recorded no tasks of 50 ms or longer.

```powershell
.\.venv\Scripts\python.exe -m pip install -r tests/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m tests.live_feed
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m tests.browser_review
```

The browser harness uses installed Chrome by default. Set `BROWSER_CHANNEL=msedge` for Edge. It starts an isolated API on port 18117 and reads three ignored extracts under `test-results/`. For a clean checkout, restore the [IC-SPLC v2 dump](https://data.mendeley.com/datasets/txh3rrsh89/2) into a new disposable Community 5.26.0 instance. Its SHA-256 is `0b11f5d421388a2924ae4c5a7f7fad7b0b754c1f7b6fa7abcaffc36d194c4444`. Copy it as `neo4j.dump`, then run `neo4j-admin database load neo4j --from-path=<absolute-dump-directory>` before first startup. The original workstation already has the isolated server and extracts under `test-results/`. Use these settings for the disposable database only.

```ini
server.default_listen_address=127.0.0.1
server.bolt.listen_address=127.0.0.1:17687
server.bolt.advertised_address=127.0.0.1:17687
server.http.enabled=false
dbms.security.auth_enabled=false
```

```powershell
# Isolated Neo4j must already be running on loopback port 17687.
.\.venv\Scripts\python.exe -m tests.export_ic
.\.venv\Scripts\python.exe -m tests.neo4j_review
$env:REVIEW_LOCAL_NEO4J = '1'
.\.venv\Scripts\python.exe -m tests.browser_review
```

## Mid-project demo

1. Open **Overview** and confirm nine facilities and ten lanes. Open **News & disruptions** and try **Refresh GDELT news**. Inspect the publisher, timestamp and entity output if the feed responds.
2. Submit the synthetic headline **Confirmed severe strike at Rotterdam Port for three days**. Expand the NLP result and show the port alias, duration, category and matched stable ID `PORT-RTM`. The rule score is 1.00.
3. Select **View affected network**. Show the red port and follow the orange route to Straits Metals, Lotus Assembly, the two hubs and Deccan Market. Click Straits Metals and display its upstream and downstream IDs.
4. Resubmit the same headline to show deduplication. Submit **The strike at Rotterdam Port ended**. On a clean ledger the active count and exposure clear while both reports remain available.
5. In Neo4j mode, verify the stored evidence with this query. For historical comparison, see the [port authority’s 2025 retrospective](https://www.portofrotterdam.com/en/news-and-press-releases/between-growth-and-pressure-rotterdams-2025-container-year-under-review).

```cypher
MATCH (a:AtmoGraphNews)-[:REPORTS]->(e:AtmoGraphDisruption)-[r:AFFECTS]->(f:AtmoGraphFacility)
RETURN a.title, a.url, e.event_at, e.processed_at, f.id, r.category, r.state,
       r.confidence, f.status, f.risk_score
ORDER BY e.processed_at DESC
```

## Changed files

| Area | Files |
| --- | --- |
| New backend | backend/analysis.py, api.py, gdelt.py, exposure.py, monitor.py |
| New data | backend/data/port_demo.json, rules.json, icio_context.json |
| Updated backend | backend/main.py, network.py, seed.py, requirements.txt, requirements.lock, .env.example |
| New frontend | frontend/src/News.jsx, GraphExplorer.jsx, LargeOverview.jsx, risk.js |
| Updated frontend | frontend/src/main.jsx, NetworkMap.jsx, style.css |
| Tests | tests/__init__.py, requirements.txt, test_monitor.py, nlp_cases.json, neo4j_review.py, live_feed.py, browser_review.py, export_ic.py, extract_icio.py |
| Documentation | .gitignore, README.md, docs/week-2.md |

## Completion checklist

- [x] Preserve and verify the Week 1 baseline.
- [x] Implement ingestion, NLP, risk updates, graph traversal and all monitoring endpoints.
- [x] Verify local Neo4j writes and browser interaction with the production build.
- [x] Audit source compatibility and measure three sizes of the anonymized graph.
- [ ] Verify the team’s encrypted Aura connection with its private credentials.
- [ ] Add independently labelled publisher text for external evaluation.

### Week 3 prediction data

Start with **late delivery in calendar days** as the first supervised target. For each completed shipment, calculate `max(0, actual_delivery_date - scheduled_delivery_date)` using the scheduled date recorded before the disruption. Keep a separate record of cancelled and still-open shipments so they can be handled explicitly during evaluation.

| Input | Minimum fields |
| --- | --- |
| Shipment outcomes | Stable shipment key, origin and destination facility IDs, scheduled delivery date, actual delivery date, and shipment status |
| Disruption events | Stable event key, affected facility ID, event start or observation timestamp, category, and source |
| Network snapshot | Stable facility or company IDs, directed edges, and the date when each relationship was available to the system |
| Identity crosswalk | Facility-to-company keys and provenance where shipments must join a company graph |

First audit join coverage and missing dates. Split train and evaluation records by time and keep each disruption's related shipments in the same split. Use a historical median delay baseline calculated from the training period and track mean absolute error on later shipments. Use only information available at the prediction cutoff, especially for graph snapshots and event attributes. The SAMPOQ disclosure graph can supply relationship features. Actual late-delivery outcomes and a facility-level crosswalk are still required before training.

GDELT can rate-limit or time out. Live metadata supplies headline-level evidence. Current risk uses one slot per facility/category, so simultaneous independent events of the same category need finer event identity before operational use. Full-history replay and in-memory pagination suit the prototype workload. Sustained ingestion will need incremental aggregation and database-side pagination. Large-graph timings apply to the tested samples and workstation.
