import { useEffect, useState } from 'react'
import { apiFetch } from './api'

async function request(path, options) {
  const response = await apiFetch(path, options)
  const body = await response.json()
  if (!response.ok) throw Error(typeof body.detail === 'string' ? body.detail : 'Check the article fields.')
  return body
}

export default function News({ onAffected, onUpdate, refreshKey }) {
  const [page, setPage] = useState(0)
  const [revision, setRevision] = useState(0)
  const [rows, setRows] = useState({ total: 0, items: [] })
  const [message, setMessage] = useState('')
  const [loadError, setLoadError] = useState('')
  const [refreshError, setRefreshError] = useState('')
  const [loaded, setLoaded] = useState(false)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    request('/api/news?limit=10&offset=' + page * 10, { signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return
        setRows(data)
        setLoaded(true)
        setLoadError('')
      }).catch(e => { if (!controller.signal.aborted) setLoadError(e.message) })
    return () => controller.abort()
  }, [page, revision, refreshKey])
  async function submit(event) {
    event?.preventDefault()
    setBusy(true)
    setMessage('')
    if (!event) setRefreshError('')
    try {
      if (event) {
        const data = Object.fromEntries(new FormData(event.target))
        if (!data.url) delete data.url
        const row = await request('/api/news/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) })
        setMessage(row.duplicate ? 'This article is already in the ledger.' : 'Analysis saved.')
      } else {
        const result = await request('/api/news/fetch', { method: 'POST' })
        setMessage(result.inserted + ' new articles from ' + result.retrieved + ' results.')
      }
      setPage(0); setRevision(v => v + 1); onUpdate()
    } catch (e) {
      if (event) setMessage(e.message)
      else setRefreshError(e.message)
    } finally { setBusy(false) }
  }
  return <div className="news-layout"><section className="panel news-intake"><header><h2>Manual analysis</h2></header>
    <form className="news-form" onSubmit={submit}>
      <label>Headline<input required name="title" minLength="4" maxLength="600" placeholder="Enter the article headline"/></label>
      <label>Article text you have permission to use<textarea name="text" maxLength="16000" rows="5"/></label>
      <label>Original article URL (optional)<input type="url" name="url"/></label>
      <button className="primary" disabled={busy}>Analyze news</button>
    </form></section>
    <section className="panel news-history"><header><div><h2>Article history</h2><small>{rows.total} articles</small></div>
      <button disabled={busy} onClick={() => submit()}>Refresh GDELT news</button></header>
    <p className="news-status" role="status">{busy ? 'Processing news…' : message}</p>
    {(refreshError || loadError) && <div className="news-error" role="alert">
      <strong>{refreshError ? 'GDELT refresh failed' : 'Article history could not load'}</strong>
      <p>{rows.total ? 'Showing previously loaded articles. ' : ''}{refreshError || loadError}</p>
    </div>}
    {loaded && !rows.total && !refreshError && !loadError && <div className="empty-alerts"><strong>No articles yet</strong><p>Refresh the feed or submit a headline for analysis.</p></div>}
    {rows.items.map(row => {
      const nodes = [...new Set(row.matches.filter(match => match.node_id && match.state === 'active').map(match => match.node_id))]
      return <article className="article" key={row.id}><small>{row.source} · {new Date(row.observed_at || row.processed_at).toLocaleString()} · {row.observed_at ? 'Observed' : 'Processed'}</small>
      <h3>{row.title}</h3><p>{row.evidence.map(e=>e.category + ' · ' + e.state).join(', ') || 'Outside disruption categories'} · Rule score {row.risk_score.toFixed(2)}</p>
      <details><summary>Entities and matches</summary><p>{row.entities.map(e=>e.text + ' (' + e.label + ')').join(', ') || 'No entities'}</p>
        <p>{row.matches.map(m=>m.mention + ' · ' + (m.node_id || 'ambiguous')).join(', ') || 'No matching facility'}</p></details>
      <div className="actions">{row.url && <a href={row.url} target="_blank" rel="noreferrer">Original article</a>}
      {nodes.length > 0 && <button onClick={() => onAffected({ id: row.id, nodes })}>View affected network</button>}</div>
    </article>})}
    {rows.total > 10 && <div className="actions details"><button disabled={!page} onClick={()=>setPage(page-1)}>Previous</button>
    <button disabled={(page+1)*10>=rows.total} onClick={()=>setPage(page+1)}>Next</button></div>}</section></div>
}
