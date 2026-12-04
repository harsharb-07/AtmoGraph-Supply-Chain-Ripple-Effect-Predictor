import { memo, useEffect, useMemo, useRef, useState } from 'react'
import { Background, Controls, MiniMap, Handle, MarkerType, Position, ReactFlow } from '@xyflow/react'
import LargeOverview from './LargeOverview'
import { riskColors } from './risk'
import { Boxes, Factory, Store, Warehouse } from 'lucide-react'
import '@xyflow/react/dist/style.css'

export const stages = {
  Organization: { icon: Boxes, color: '#68dfc1' },
  Port: { icon: Warehouse, color: '#74cecf' },
  Supplier: { icon: Boxes, color: '#68dfc1' },
  Factory: { icon: Factory, color: '#87abff' },
  Hub: { icon: Warehouse, color: '#ba9cff' },
  Market: { icon: Store, color: '#efbd72' },
}

function FacilityNode({ data }) {
  const Icon = stages[data.kind].icon
  const predicted = data.estimate
  const predictionColor = data.scenarioOrigin ? '#b69bf6' : predicted?.at_risk ? '#ff6d70' : predicted ? '#68df9e' : '#8393aa'
  const subtitle = data.scenarioOrigin ? 'Scenario source' : predicted
    ? predicted.delay_days.toFixed(2) + ' days · ' + (predicted.at_risk ? 'At risk' : 'Below threshold')
    : 'No estimate'
  return <div className={'facility-node' + (data.active ? ' active-node' : '')}
    data-prediction-risk={data.predictive && predicted?.at_risk ? 'at-risk' : undefined}
    style={{ '--accent': data.predictive ? predictionColor : riskColors[data.status] || riskColors.normal }}>
    <Handle type="target" position={Position.Left} />
    <span className="node-icon"><Icon size={23} /></span>
    <div><strong>{data.name}</strong><small>{data.predictive ? subtitle : (data.city ? data.city + ' · ' : '') + data.status}</small></div>
    <Handle type="source" position={Position.Right} />
  </div>
}

const nodeTypes = { facility: memo(FacilityNode) }

export default function NetworkMap({ graph, selected, onSelect, direction, deps, focusId, fitAll, prediction }) {
  const large = graph.nodes.length > 150
  const [overview, setOverview] = useState(Boolean(fitAll))
  const [instance, setInstance] = useState(null)
  const frame = useRef(null)
  const [viewport, setViewport] = useState({x:15, y:80, zoom:0.8})
  const updateViewport = (_, next) => setViewport(next)
  const nodes = useMemo(() => {
    const groups = large ? [graph.nodes] : Object.keys(stages).map(kind =>
      graph.nodes.filter(n=>n.kind === kind).sort((a,b)=>a.id.localeCompare(b.id)))
    return groups.flatMap((facilities, column) => {
    return facilities.map((node, row) => ({
      width: 210, height: 64, id: node.id, type: 'facility', data: { ...node, active: node.id === selected,
        predictive: Boolean(prediction), scenarioOrigin: prediction?.origin === node.id, estimate: prediction?.estimates?.get(node.id) },
      ariaLabel: node.name + ', ' + node.kind + ', ' + node.city,
      position: large ? {x:(row%64)*250, y:Math.floor(row/64)*85} : { x: column * 270, y: (row - (facilities.length - 1) / 2) * 105 },
    }))
    })
  }, [graph.nodes, selected, large, prediction])
  const focus = nodes.find(node => node.id === focusId)?.position
  const focusX = focus?.x
  const focusY = focus?.y
  useEffect(() => {
    if (!instance || focusX == null || focusY == null) return
    instance.setCenter(focusX + 105, focusY + 32, { zoom: 0.84 })
  }, [instance, focusX, focusY, focusId])

  const edges = useMemo(() => graph.edges.map(lane => {
    const active = direction === 'both' ? lane.source === selected || lane.target === selected :
      (lane.source === selected || deps?.[lane.source]) && (lane.target === selected || deps?.[lane.target])
    const color = active ? '#66d8bd' : '#537087'
    return { ...lane, id: lane.source + '/' + lane.target,
      style: { stroke: color, strokeWidth: active ? 2.4 : 1.8 },
      markerEnd: { type: MarkerType.ArrowClosed, color, width: 16, height: 16 },
    }
  }), [graph.edges, selected, direction, deps])
  // React Flow handles interaction within a buffered spatial window. The canvas
  // overview includes every edge, including connections crossing window boundaries.
  const windowed = useMemo(() => {
    if (!large) return {nodes,edges}
    const margin = 340
    const width = frame.current?.clientWidth || 1440
    const height = frame.current?.clientHeight || 500
    const visible = nodes.filter(n => {
      const x = n.position.x * viewport.zoom + viewport.x
      const y = n.position.y * viewport.zoom + viewport.y
      return x > -margin && y > -margin && x < width+margin && y < height+margin
    })
    const ids = new Set(visible.map(n=>n.id))
    return {nodes:visible,edges:edges.filter(e=>ids.has(e.source) && ids.has(e.target))}
  }, [nodes,edges,large,viewport])
  return <>{large && <button onClick={()=>setOverview(v=>!v)}>{overview?'Explore facilities':'Fit entire network'}</button>}<div className="map-canvas" ref={frame}>
    {large && overview && <LargeOverview nodes={nodes} edges={edges} onSelect={id=>{onSelect(id);setOverview(false);const p=nodes.find(n=>n.id===id).position;instance?.setCenter(p.x+105,p.y+32,{zoom:0.8})}}/>}
    <div style={{width:'100%',height:'100%',display:large && overview?'none':'block'}}>
    <ReactFlow key={large ? "windowed" : "detail"} onMoveEnd={large ? updateViewport : undefined} onInit={setInstance} colorMode="dark" nodes={windowed.nodes} edges={windowed.edges} nodeTypes={nodeTypes}
      onNodeClick={(_, node) => onSelect(node.id)}
      nodesDraggable={false} nodesConnectable={false} edgesFocusable={false}
      onlyRenderVisibleElements={large} defaultViewport={{ x: 15, y: 80, zoom: 0.8 }}
      deleteKeyCode={null} fitView={!focus && !large} fitViewOptions={{ padding: 0.10, maxZoom: 1.24 }}
      minZoom={0.16} maxZoom={2}>
      <Background gap={18} size={1.3} color="#2b3c52" />
      {!prediction && nodes.length <= 150 && <MiniMap position="top-right" style={{width:100,height:65}} pannable zoomable nodeColor={n=>riskColors[n.data.status]} />}
      <Controls position="bottom-right" showFitView={!large} showInteractive={false} />
    </ReactFlow>
  </div></div></>
}
