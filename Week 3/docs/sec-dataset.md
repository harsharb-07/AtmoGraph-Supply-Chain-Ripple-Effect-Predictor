# Use the SAMPOQ 10-K Supply-Chain Graph

AtmoGraph can load supplier and customer relationships extracted by SAMPOQ from SEC annual filings. Each edge preserves its source filing dates and EDGAR links. Use it to demonstrate how a reported disruption at a named company can be traced to its disclosed downstream customers. The Rotterdam demo remains available in sample mode.

The default snapshot from 30 November 2026 contains **16,240 rows**. We use one pinned CSV because the Hugging Face repository contains several monthly snapshots with overlapping records. Credit SAMPOQ, the dataset creator, under CC BY 4.0. AtmoGraph adapts the snapshot by resolving counterparties conservatively, deduplicating directed company pairs and selecting a two-hop neighborhood. [SAMPOQ dataset and licence](https://huggingface.co/datasets/SAMPOQ/supply-chain-10k) · [Archived snapshot](https://doi.org/10.5281/zenodo.22945081)

## Run from the project root

The regular backend and frontend dependencies are sufficient. If the API is running from another terminal, stop it there before starting this mode.

```powershell
New-Item -ItemType Directory -Force backend/.local | Out-Null
curl.exe --fail --location "https://huggingface.co/datasets/SAMPOQ/supply-chain-10k/resolve/66b1ed5/sampoq-supply-chain-2026-11-30.csv" -o backend/.local/sampoq-supply-chain-2026-11-30.csv
Get-FileHash backend/.local/sampoq-supply-chain-2026-11-30.csv
$env:GRAPH_SOURCE = 'sec'
$env:ATMOGRAPH_SEC_TICKER = 'LAC'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --reload-dir backend
```

The expected SHA-256 is `860084ce91b9797b1a047670e83192ce409976a7b8a65a597733f97eccf8b8c6`. Start `npm.cmd --prefix frontend run dev` in a separate terminal if needed. Open the dashboard and use **Explore SEC companies** on Overview or Supply chain network to select a different filer by name or ticker. The selected ticker appears in the URL. The backend searches the full snapshot for uniquely resolved filer tickers, then displays the selected company's two-hop neighborhood. Each company view has a separate local news ledger. A periodic GDELT job applies to the default company selected by `ATMOGRAPH_SEC_TICKER`. Use **Refresh GDELT news** in another company view to analyze articles against that neighborhood. `ATMOGRAPH_SEC_CSV` can point to another compatible snapshot. The downloaded dataset and generated ledgers stay under the ignored local data folder by default. [Dashboard](http://127.0.0.1:5173)

To return to the Rotterdam demo, stop the API, set `$env:GRAPH_SOURCE = 'sample'` and restart. This mode reads the CSV and does not load company relationships into Neo4j or change the Aura graph. The original Week 1 endpoint `/api/network` continues to return the fixture in local modes.

## Show it in a review

1. Load `LAC` (Lithium Americas). In this snapshot its two-hop neighborhood has **40 organizations and 45 directed relationships**.
2. Open **Relationships** and find **Lithium Americas → General Motors**. Select the latest filing date to open the EDGAR filing index. For supplier rows the importer reverses the filer-to-counterparty direction so the supplier is always the origin. For customer rows it keeps that direction.
3. For a sandbox demo, enter the hypothetical headline **Confirmed severe strike at Lithium Americas** in a local test ledger. Open the affected network and select General Motors. **Exposure path from Lithium Americas** shows the directed relationship and a dated SEC filing link. AtmoGraph shows one shortest route per active upstream origin within the loaded graph. Filing evidence supports the relationship, and the hypothetical headline supplies the disruption scenario.

Issuer CIKs are stable identifiers. A counterparty only joins a known issuer if its ticker and normalized name resolve uniquely together. Other names stay scoped to the reporting issuer, so coverage can undercount paths when counterparties are unresolved. Automated extraction can contain mistakes, and a filing date does not establish when a relationship began or ended. Verify important links in the source filings. The CSV has no shipping volumes, lead times or disruption outcomes. It supplies graph structure for exposure analysis and future feature engineering. Delay prediction requires a separately labelled dataset.

### Verify the SEC dashboard

With the pinned CSV downloaded and Chrome installed, build the frontend and run the browser check. It starts an isolated server on loopback port 18118 and writes test news to a temporary ledger.

```powershell
.\.venv\Scripts\python.exe -m pip install -r tests/requirements.txt
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m tests.sec_review
```
