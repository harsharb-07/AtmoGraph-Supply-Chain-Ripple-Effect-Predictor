import { lazy, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Activity, ArrowRight, Database, Globe2, LayoutDashboard, MapPin, Network, Route, Waypoints } from 'lucide-react'
import { GraphExplorer, useNodeInfo } from './GraphExplorer'
import { riskColors } from './risk'
import { stages } from './NetworkMap'
import { apiFetch } from './api'
import SecCompanyPicker from './SecCompanyPicker'
import './style.css'

const News = lazy(() => import('./News'))
const Predictions = lazy(() => import('./Predictions'))
const views = { overview: 'Overview', network: 'Supply chain network', lanes: 'Shipping lanes', news: 'News & disruptions', predictions: 'Predictions' }
function currentView() {
  const key = window.location.hash.slice(1)
  return Object.hasOwn(views, key) ? key : 'overview'
}

function Sidebar({ view, sec }) {
  return <aside><a className="brand" href="#overview"><span className="brand-icon"><Waypoints size={23} /></span>AtmoGraph</a>
    <div className="nav-group"><p className="label">Supply chain</p><nav aria-label="Workspace">
      {Object.entries({ overview: LayoutDashboard, network: Network, lanes: Route, news: Globe2, predictions: Activity }).map(([key, Icon]) =>
        <a key={key} href={'#' + key} aria-current={view === key ? 'page' : undefined}>
          <Icon size={18} />{sec && key === 'lanes' ? 'Relationships' : views[key]}</a>)}
    </nav></div>
  </aside>
}

function Metrics({ graph }) {
  const sec = graph.source === 'sec'
  const countries = new Set(graph.nodes.map(node => node.country)).size
  const average = graph.edges.length
    ? (graph.edges.reduce((sum, lane) => sum + lane.days, 0) / graph.edges.length).toFixed(1) : '—'
  const metrics = [
    ['Active disruptions', graph.statistics.active_disruptions, ''],
    [sec ? 'High-risk organizations' : 'High-risk facilities', graph.statistics.high_risk_nodes, 'Rule-based severity'],
    ['Potentially exposed', graph.statistics.exposed_nodes, sec ? 'Downstream organizations' : 'Downstream facilities'],
    sec ? ['Organizations', graph.nodes.length, graph.edges.length + ' disclosed relationships']
      : ['Facilities', graph.nodes.length, graph.edges.length + ' lanes across ' + countries + ' countries'],
  ]
  return <section className="metrics" aria-label="Network summary">
    {metrics.map(([label, value, note]) => <article className="metric" key={label}>
      <div className="metric-title">{label}</div>
      <strong>{value}</strong>{note && <small>{note}</small>}
    </article>)}
    {sec ? <div className="metrics-foot">Source <a href={graph.dataset_url} target="_blank" rel="noreferrer">SAMPOQ 10-K Supply-Chain Graph · CC BY 4.0</a></div>
      : graph.edges.length > 0 && <div className="metrics-foot">Average baseline transit <b>{average} days per lane</b></div>}
  </section>
}

function LaneTable({ graph, lanes, title, overview = false }) {
  const sec = graph.source === 'sec'
  const byId = new Map(graph.nodes.map(node => [node.id, node.name]))
  return <section className="panel"><header><h2>{title}</h2>
    {overview && <a href="#lanes">{sec ? 'View relationships' : 'View all lanes'}</a>}</header>
    <div className="scroll-table"><table><thead><tr><th>{sec ? 'Supplier' : 'Origin'}</th><th>{sec ? 'Customer' : 'Destination'}</th><th>{sec ? 'Latest filing' : 'Transit'}</th></tr></thead>
    <tbody>{lanes.map(lane => <tr key={lane.source + '/' + lane.target}>
      <td>{byId.get(lane.source)}</td><td>{byId.get(lane.target)}</td><td>{sec && lane.filings?.[0]
        ? <a href={lane.filings[0].url} target="_blank" rel="noreferrer">{lane.filings[0].date}</a>
        : lane.days == null ? '—' : lane.days + ' d'}</td></tr>)}</tbody></table></div>
  </section>
}

function Details({ graph, facility, onSelect, info }) {
  const Icon = stages[facility.kind].icon
  const evidence = info?.disruption_evidence ?? info?.recent?.[0]
  const exposureNames = graph.nodes.filter(node => facility.exposed_by?.includes(node.id)).map(node => node.name)
  const timestamp = evidence?.event_at ?? evidence?.observed_at ?? evidence?.processed_at
  return <section className="panel"><header><h2>Node details</h2><code>{facility.id}</code></header>
    <div className="details"><label htmlFor="facility">Selected facility</label>
      {graph.nodes.length > 150 && <small>Use Find facility or select a node on the map.</small>}
      <select id="facility" value={facility.id} onChange={event => onSelect(event.target.value)}>
        {(graph.nodes.length > 150 ? [facility] : graph.nodes).map(node => <option key={node.id} value={node.id}>{node.name}</option>)}
      </select>
      <div className="facility-summary" style={{ '--accent': stages[facility.kind].color }}><span className="node-icon"><Icon size={22}/></span>
        <div><strong>{facility.activity}</strong><small>{facility.kind}</small></div></div>
      {facility.city && <div className="place"><MapPin size={15}/>{facility.city}, {facility.country}</div>}
      {exposureNames.length > 0 && <p>Potentially exposed through {exposureNames.join(', ')}.</p>}
      {evidence && <div className="facility-evidence">
        <small>{info.disruption_evidence ? 'Disruption evidence' : 'Latest matched report'}</small>
        <strong>{evidence.url ? <a href={evidence.url} target="_blank" rel="noreferrer">{evidence.title}</a> : evidence.title}</strong>
        <small>{evidence.source} · {evidence.event_at ? 'Event' : evidence.observed_at ? 'Observed' : 'Processed'}{' '}
          <time dateTime={timestamp}>{new Date(timestamp).toLocaleString()}</time></small>
      </div>}
      <p>{facility.industry} · {facility.status} · Rule score {facility.risk_score.toFixed(2)}</p>
      {info?.error && <p role="alert">{info.error}</p>}
      {info?.exposure_paths?.map(path => <details key={path.origin_id} open>
        <summary>Exposure path from {path.origin_name} ({path.steps.length} {path.steps.length === 1 ? 'hop' : 'hops'})</summary>
        <ol className="exposure-path">{path.steps.map(step => <li key={step.source + '/' + step.target}>
          <span>{step.source_name} → {step.target_name}</span>
          {step.filings?.[0] && <a href={step.filings[0].url} target="_blank" rel="noreferrer">SEC filing · {step.filings[0].date}</a>}
        </li>)}</ol>
      </details>)}
      {info?.connected && <><p>Connected facilities: {info.connected.map(n=>n.name+' ('+n.kind+')').join(', ') || 'None'}</p>
      {['upstream','downstream'].map(k=><details key={k}><summary>{k} ({Object.keys(info[k]).length})</summary><p>{Object.keys(info[k]).join(', ') || 'None'}</p></details>)}
      {facility.id === 'PORT-RTM' && <p><a href="https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Ports_Data/FeatureServer/0/query?where=portid%3D%27port1114%27%20AND%20year%3D2025%20AND%20month%3D10%20AND%20day%3D10&outFields=portname%2Cyear%2Cmonth%2Cday%2Cportcalls_container&returnGeometry=false&f=pjson" target="_blank" rel="noreferrer">IMF PortWatch · container calls on 10 Oct 2025</a> · The outbound demo lane is synthetic.</p>}
      {facility.events?.length > 0 && <p>Potentially exposed industries: {[...new Set(graph.nodes.filter(n=>info.downstream[n.id]).map(n=>n.industry))].join(', ') || 'None'}</p>}
      {info.industry_context?.links.length > 0 && <details><summary>Historical industry flows · OECD {info.industry_context.year}</summary>
        <p>Positive intermediate inputs in the national sector tables.</p>
        {info.industry_context.links.map(l=><p key={l.origin}>{l.origin} → {l.target}</p>)}
        <a href={info.industry_context.url} target="_blank" rel="noreferrer">Original OECD matrix</a></details>}
      </>}</div>
  </section>
}

function RecentAlerts({ reports }) {
  return <section className="panel alerts"><header><h2>Recent alerts</h2>{reports.length > 0 && <a href="#news">View news</a>}</header>
    {reports.length ? <ul className="alert-list">{reports.slice(0, 4).map(report =>
      <li key={report.id}><small>{report.source} · {new Date(report.processed_at).toLocaleDateString()}</small>
        <strong>{report.title}</strong></li>)}</ul> :
      <div className="empty-alerts"><strong>No matched disruptions yet</strong><p>Fetch headlines or analyze a report to see alerts here.</p>
        <a href="#news">Open news &amp; disruptions</a></div>}
  </section>
}

function Workspace({ graph, view, selected, onSelect, report }) {
  const sec = graph.source === 'sec'
  const currentId = graph.nodes.some(n=>n.id===selected) ? selected : graph.focus_id ?? graph.nodes[0]?.id
  const info = useNodeInfo(currentId,graph)
  if (graph.nodes.length === 0) return <div className="notice">The network is empty. Run the seed command in the Week 1 guide, then refresh.</div>
  const facility = graph.nodes.find(node => node.id === currentId)
  const lanes = graph.edges.filter(lane => lane.source === facility.id || lane.target === facility.id)
  const connectedTitle = sec ? 'Connected relationships' : 'Connected lanes'
  if (view === 'lanes') return <LaneTable graph={graph} lanes={graph.edges} title={sec ? 'Disclosed relationships' : 'Lane directory'} />
  return <>
    {view === 'overview' && <Metrics graph={graph}/>}
    <div className="network-workspace">
      <div className="map-column">
      <section className="panel topology"><header><h2>Network map</h2>
        {view === 'overview' && <a href="#network">Open network explorer</a>}</header>
        <GraphExplorer key={view === 'network' ? report?.id ?? 'network' : 'overview'}
          graph={graph} selected={facility.id} onSelect={onSelect} info={info}
          report={view === 'network' ? report : null}/>
        <div className="map-footer"><div className="legend">{Object.entries(riskColors).map(([name, color]) =>
          <span key={name}><i style={{ background: color }}/>{{normal:'Normal',moderate:'Moderate risk',exposed:'Exposed',disrupted:'Disrupted'}[name]}</span>)}</div>
          <small>Origin <ArrowRight size={13}/> Destination</small></div>
      </section>
      {view === 'overview' && <LaneTable graph={graph} lanes={lanes} title={connectedTitle} overview />}
      </div>
      <div className="lower">
        {view === 'overview' && <RecentAlerts reports={graph.statistics.recent}/>}
        <Details graph={graph} facility={facility} info={info} onSelect={onSelect}/>
        {view !== 'overview' && <LaneTable graph={graph} lanes={lanes} title={connectedTitle} overview />}</div>
    </div>
  </>
}

const headings = {
  predictions: ['Downstream delay predictions'],
  news: ['News & disruptions'],
  overview: ['Network overview', 'Electronics supply chain'],
  network: ['Supply chain network', 'Select a facility to inspect its shipping dependencies.'],
  lanes: ['Shipping lanes'],
}

function App() {
  const [view, setView] = useState(currentView)
  const [graph, setGraph] = useState(null)
  const [selected, setSelected] = useState('MFG-01')
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const change = () => setView(currentView())
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      setError('')
      try {
        const response = await apiFetch('/api/graph', { signal: controller.signal })
        if (response.status === 404) {
          const body = await response.json()
          if (!controller.signal.aborted) setError(body.detail)
          return
        }
        if (!response.ok) throw new Error()
        setGraph(await response.json())
      } catch {
        if (!controller.signal.aborted) setError('Could not load the network. Check that FastAPI and the configured data source are available.')
      }
    }
    load()
    return () => controller.abort()
  }, [attempt])
  useEffect(() => { const timer = setInterval(()=>setAttempt(v=>v+1), 60000); return ()=>clearInterval(timer) }, [])
  const sec = graph?.source === 'sec'
  return <div className={'app view-' + view}><Sidebar view={view} sec={sec}/><main>
    <div className="content"><header className="page-header"><div>
      <h1>{sec && view === 'lanes' ? 'Relationships' : headings[view][0]}</h1>
      {sec && view === 'overview' ? <p className="subtitle">Disclosed supplier and customer relationships</p>
        : headings[view][1] && <p className="subtitle">{headings[view][1]}</p>}
      </div>{graph && <span className="snapshot"><Database size={14}/>{sec ? 'SEC 10-K data' : graph.source === 'neo4j' ? 'Neo4j demo data' : 'Local demo data'}</span>}</header>
      {sec && (view === 'overview' || view === 'network') && <SecCompanyPicker ticker={graph.focus_ticker}/>}
      {error ? <div className="notice" role="alert">{error} <button onClick={() => setAttempt(attempt + 1)}>Retry</button>
        {new URLSearchParams(window.location.search).has('sec_ticker') && <a href={window.location.pathname + window.location.hash}>Open default company</a>}</div>
        : view === 'news' ? <Suspense fallback={<p>Loading news…</p>}><News refreshKey={attempt} onUpdate={()=>setAttempt(v=>v+1)} onAffected={entry=>{
          setReport(entry)
          setSelected(entry.nodes[0])
          window.location.hash='network'
        }}/></Suspense>
        : graph && view === 'predictions' ? <Suspense fallback={<p>Loading predictions…</p>}><Predictions graph={graph}/></Suspense>
        : graph ? <Workspace graph={graph} view={view} selected={selected} onSelect={setSelected} report={report}/>
        : <p role="status">Loading network…</p>}
    </div></main></div>
}

createRoot(document.getElementById('root')).render(<App/>)
