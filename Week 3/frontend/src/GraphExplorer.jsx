import { memo, useEffect, useMemo, useState } from 'react'
import NetworkMap from './NetworkMap'
import { apiFetch } from './api'

const narrowScreen = window.matchMedia('(max-width: 600px)')

function reportScope(graph, origins) {
  const outgoing = new Map()
  for (const { source, target } of graph.edges) {
    if (!outgoing.has(source)) outgoing.set(source, [])
    outgoing.get(source).push(target)
  }
  const pending = [...origins]
  const seen = new Set(pending)
  for (const node of pending) {
    for (const target of outgoing.get(node) ?? []) {
      if (seen.has(target)) continue
      seen.add(target)
      pending.push(target)
    }
  }
  return seen
}

export function useNodeInfo(id, graph) {
  const [info, setInfo] = useState(null)
  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    setInfo(null)
    Promise.all(['', '/dependencies'].map(async suffix => {
      const r = await apiFetch('/api/nodes/' + encodeURIComponent(id) + suffix, { signal: controller.signal })
      if (!r.ok) throw Error('Could not load facility dependencies.')
      return r.json()
    })).then(([node,deps])=>{
      if (!controller.signal.aborted) setInfo({...node,...deps})
    }).catch(e=>{
      if (!controller.signal.aborted) setInfo({error:e.message, id})
    })
    return ()=>controller.abort()
  }, [id, graph])
  return info?.id === id ? info : null
}

export const GraphExplorer = memo(function GraphExplorer({graph, selected, onSelect, info, report}) {
  const [search,setSearch] = useState('')
  const [filters,setFilters] = useState({})
  const [direction,setDirection] = useState('both')
  const [affectedOnly, setAffectedOnly] = useState(Boolean(report))
  const [compact, setCompact] = useState(narrowScreen.matches)
  const [scopeOverride, setScopeOverride] = useState(null)
  useEffect(() => {
    const resize = event => setCompact(event.matches)
    narrowScreen.addEventListener('change', resize)
    return () => narrowScreen.removeEventListener('change', resize)
  }, [])
  const hasFilter = Boolean(search.trim()) || Object.values(filters).some(Boolean)
  const nearbyOnly = !hasFilter && !affectedOnly && (scopeOverride ?? compact)
  const affected = useMemo(() => report ? reportScope(graph, report.nodes) : null, [graph, report])
  const labels = { country: 'Country', industry: 'Industry', kind: 'Facility type', status: 'Risk status' }
  const filtered = useMemo(()=>{
    const nearby = new Set([selected])
    if (nearbyOnly) {
      for (const lane of graph.edges) {
        if (lane.source === selected) nearby.add(lane.target)
        if (lane.target === selected) nearby.add(lane.source)
      }
    }
    const nodes = graph.nodes.filter(n =>
      (!affectedOnly || !affected || affected.has(n.id)) &&
      (!nearbyOnly || nearby.has(n.id)) &&
      (n.name+' '+n.id).toLowerCase().includes(search.trim().toLowerCase()) &&
      Object.entries(filters).every(([key,value])=>!value || n[key]===value))
    const ids = new Set(nodes.map(n=>n.id))
    return {nodes,edges:graph.edges.filter(e=>ids.has(e.source)&&ids.has(e.target))}
  },[graph,search,filters,affectedOnly,affected,nearbyOnly,nearbyOnly ? selected : null])
  return <><div className="filters"><label>Find facility<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Name or ID"/></label>
    {Object.entries(labels).map(([key, label])=><label key={key}>{label}
      <select value={filters[key] || ''} onChange={e=>setFilters({...filters,[key]:e.target.value})}><option value="">All</option>
        {[...new Set(graph.nodes.map(n=>n[key]))].sort().map(v=><option key={v}>{v}</option>)}</select></label>)}
    <label>Highlight<select value={direction} onChange={e=>setDirection(e.target.value)}>
      <option value="both">Connected lanes</option><option value="upstream">Upstream</option><option value="downstream">Downstream</option></select></label></div>
    {(report || compact) && <div className="map-scope">
      {report && <label><input type="checkbox" checked={affectedOnly} onChange={event=>{
        setAffectedOnly(event.target.checked)
        if (!event.target.checked) setScopeOverride(false)
      }}/> Affected facilities only</label>}
      {compact && !affectedOnly && !hasFilter && <button type="button" onClick={()=>setScopeOverride(!nearbyOnly)}>
        {nearbyOnly ? 'Fit entire network' : 'Show nearby facilities'}</button>}
      {nearbyOnly && <small>Selected facility and its immediate connections</small>}
    </div>}
    {filtered.nodes.length ? <NetworkMap key={affectedOnly ? 'affected' : nearbyOnly ? 'nearby' : 'full'}
      graph={filtered} selected={selected} onSelect={onSelect} direction={direction} deps={info?.[direction]}
      focusId={nearbyOnly ? selected : !hasFilter && affectedOnly ? report?.nodes[0] : undefined}
      fitAll={compact && !nearbyOnly && !affectedOnly}/> : <p className="details">No facilities match these filters.</p>}</>
})
