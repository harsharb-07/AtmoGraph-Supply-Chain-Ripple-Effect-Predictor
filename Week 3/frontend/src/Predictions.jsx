import { useEffect, useMemo, useState } from 'react'
import { apiFetch } from './api'
import NetworkMap from './NetworkMap'

async function readPrediction(path, options) {
  const response = await apiFetch(path, options)
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the scenario inputs.')
  return data
}

export default function Predictions({ graph }) {
  const sources = useMemo(() => {
    const outgoing = new Set(graph.edges.map(edge => edge.source))
    return graph.nodes.filter(node => outgoing.has(node.id))
  }, [graph])
  const initialSource = sources.find(node => node.kind === 'Port')?.id ?? sources[0]?.id ?? ''
  const [source, setSource] = useState(initialSource)
  const [severity, setSeverity] = useState('0.85')
  const [duration, setDuration] = useState('12')
  const [model, setModel] = useState(null)
  const [modelError, setModelError] = useState('')
  const [result, setResult] = useState(null)
  const [selected, setSelected] = useState(initialSource)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    readPrediction('/api/predictions/status', { signal: controller.signal })
      .then(setModel).catch(failure => {
        if (!controller.signal.aborted) setModelError(failure.message)
      })
    return () => controller.abort()
  }, [])

  async function run(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const predictions = await readPrediction('/api/predictions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source_id: source, severity: Number(severity), duration_days: Number(duration) }),
      })
      setResult(predictions)
      setSelected(predictions.predictions[0]?.node_id ?? source)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  const overlay = useMemo(() => {
    if (!result) return null
    return {
      origin: result.scenario.source_id,
      estimates: new Map(result.predictions.map(row => [row.node_id, row])),
    }
  }, [result])

  if (modelError) return <section className="notice" role="alert">{modelError}</section>
  if (!model) return <p role="status">Checking the local GraphSAGE checkpoint…</p>
  const highlighted = overlay?.estimates.get(selected)
  return <>
    <p className="prediction-context">GraphSAGE trained on synthetic scenarios. Estimates describe this demo graph.</p>
    <div className="prediction-layout">
      <section className="panel">
        <header><h2>Upstream disruption scenario</h2></header>
        <form className="news-form" onSubmit={run}>
          <label>Disrupted facility<select value={source} disabled={busy} onChange={event => setSource(event.target.value)}>
            {sources.map(node => <option key={node.id} value={node.id}>{node.name}</option>)}
          </select></label>
          <label>Severity (0.05–1)<input type="number" min="0.05" max="1" step="0.01" required
            value={severity} disabled={busy} onChange={event => setSeverity(event.target.value)}/></label>
          <label>Disruption duration in days<input type="number" min="1" max="30" step="0.1" required
            value={duration} disabled={busy} onChange={event => setDuration(event.target.value)}/></label>
          <button className="primary" disabled={busy || !source}>{busy ? 'Running…' : 'Predict downstream delays'}</button>
        </form>
        {error && <div className="news-error" role="alert">{error}</div>}
        <div className="details">
          <p>At-risk threshold <strong>{model.at_risk_threshold_days} predicted delay days</strong></p>
          <small>Held-out synthetic MAE {model.metrics.mae_days} days</small>
        </div>
      </section>
      <section className="panel">
        <header><h2>Predictive overlay</h2></header>
        <NetworkMap graph={graph} selected={selected} onSelect={setSelected} direction="both"
          prediction={overlay ?? { origin: source }}/>
        <div className="map-footer prediction-legend">
          <span><i className="prediction-origin"/>Scenario source</span>
          <span><i className="prediction-risk"/>Predicted at risk</span>
          <span><i className="prediction-low"/>Below threshold</span>
        </div>
      </section>
    </div>
    {result && <section className="panel prediction-results">
      <header><h2>Predicted downstream delays</h2>
        <small>Severity {result.scenario.severity} · Duration {result.scenario.duration_days} days</small></header>
      {highlighted && <p className="details">Selected: <strong>{highlighted.name}</strong> · {highlighted.delay_days.toFixed(2)} predicted days</p>}
      <div className="scroll-table"><table><thead><tr><th>Facility</th><th>Hops</th><th>Predicted delay</th><th>Status</th></tr></thead>
        <tbody>{result.predictions.map(row => <tr key={row.node_id} className={row.node_id === selected ? 'prediction-selected' : undefined}>
          <td><button type="button" onClick={() => setSelected(row.node_id)}>{row.name}</button></td><td>{row.hops}</td>
          <td>{row.delay_days.toFixed(2)} days</td><td className={row.at_risk ? 'prediction-risk-text' : undefined}>{row.at_risk ? 'At risk' : 'Below threshold'}</td>
        </tr>)}</tbody></table></div>
    </section>}
  </>
}
