# AtmoGraph — Week 3

Week 3 adds a GraphSAGE regression model and a dedicated **Predictions** view. Choose an upstream facility, set the hypothetical disruption severity and duration, and run inference. The overlay displays estimated downstream delay in days and highlights estimates of **2 days or more** in red. The two-day display threshold is a demo setting.

## Run locally

Open PowerShell in this **Week 3** folder. The verified environment used Python 3.13.5, Node 22, PyTorch 2.7.1 CPU, and PyTorch Geometric 2.7.0.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock
.\.venv\Scripts\python.exe -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-ml.txt
.\.venv\Scripts\python.exe -m backend.ml.train
npm.cmd --prefix frontend ci
```

The training command saves the checkpoint to ignored `backend/.local/delay-sage.pt`. Train once per checkout. To use a checkpoint from another local path, set `ATMOGRAPH_DELAY_MODEL` before starting the API.

```powershell
# Terminal A from Week 3
$env:GRAPH_SOURCE = 'sample'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --reload-dir backend --port 8003

# Terminal B from Week 3
npm.cmd --prefix frontend run dev
```

The Week 3 ports allow the Week 2 dashboard to keep running separately. [Week 3 dashboard](http://127.0.0.1:5174/#predictions) · [Week 3 API docs](http://127.0.0.1:8003/docs)

## Demonstrate the overlay

1. Open **Predictions** and select **Port of Rotterdam**. Use severity **0.85** and duration **12 days** as the hypothetical disruption inputs.
2. Choose **Predict downstream delays**. The map and table show five downstream estimates and their hop counts. The disrupted source is purple. Click a node or its table entry to inspect its estimate.
3. Change severity to **0.10** and duration to **2 days**. Run it again and compare the change in estimates and highlights.
4. Open **Overview** to inspect the separate Week 2 risk states. Scenario inference leaves the stored news and disruption history unchanged.

The browser check found five at-risk nodes in the first scenario, with a maximum estimate of 9.05 days. The milder scenario produced a maximum estimate of 0.17 days and zero at-risk nodes. The check also verified node selection and the layout at 390 px width.

## How training works

- The Week 2 synthetic Rotterdam graph supplies the nodes and directed shipping lanes. A seeded simulator draws an upstream facility, severity and duration. It generates downstream labels from route attenuation, lane transit times and simulated recovery variation. The synthetic scenarios are generated during training.
- GraphSAGE uses four directed message-passing layers. Messages move from supplier to customer, allowing the model to incorporate upstream features within four hops. Inputs include disruption severity and duration at the source, facility type, inbound degree and average inbound baseline transit time.
- Train, validation and test have 480, 120 and 120 distinct synthetic scenarios. Validation MAE selects the checkpoint. The test set is held back until checkpoint selection finishes.
- The target is **additional delay in days** at reachable downstream nodes. The API returns estimates only for those nodes. All splits share the same nine-node topology. The results evaluate the simulator on held-out scenarios and cannot establish accuracy on real shipments or unseen networks.

| Held-out metric | Result |
| --- | ---: |
| Downstream facility estimates evaluated | 370 |
| GraphSAGE MAE | 0.689 days |
| GraphSAGE RMSE | 0.998 days |
| Training-median baseline MAE | 3.719 days |

The baseline predicts the same median delay at each downstream node. The table records the CPU run with seed 42 and 130 epochs, selecting epoch 115 by validation MAE. [GraphSAGE layer reference](https://pytorch-geometric.readthedocs.io/en/latest/generated/torch_geometric.nn.conv.SAGEConv.html)

## API and checks

| Method and path | Purpose |
| --- | --- |
| GET `/api/predictions/status` | Check checkpoint availability, training-data type, validation and test metrics, and overlay threshold. |
| POST `/api/predictions` | Accepts source_id, severity (0.05–1), and duration_days (1–30). Returns directed downstream delay estimates. |

The checkpoint is tied to the training graph. The model supports one disruption source per scenario. Normal graph and news routes remain usable when the checkpoint is missing. SEC or Aura mode continues to support Week 2 analysis while this model serves the synthetic demo only.

Run the backend regression suite after training and build the frontend.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
npm.cmd --prefix frontend run build
```

For real-world evaluation, obtain historical shipment outcomes, join them to the facility graph, and evaluate on a later time period. [Prediction data checklist](docs/week-2.md#week-3-prediction-data)
