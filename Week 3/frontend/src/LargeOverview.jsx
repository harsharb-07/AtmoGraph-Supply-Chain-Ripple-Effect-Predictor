import { useEffect, useRef } from 'react'
import { riskColors } from './risk'

// Raster overview keeps fit-to-network independent of the number of DOM elements.
export default function LargeOverview({nodes,edges,onSelect}) {
  const canvas = useRef(null)
  const points = useRef([])
  useEffect(()=>{
    const draw = () => {
      const el = canvas.current
      const width = el.clientWidth, height = el.clientHeight
      const ratio = window.devicePixelRatio || 1
      el.width = width*ratio; el.height = height*ratio
      const ctx = el.getContext('2d')
      ctx.scale(ratio,ratio)
      const cols = Math.ceil(Math.sqrt(nodes.length * width/height))
      const rows = Math.ceil(nodes.length/cols)
      const coords = nodes.map((n,i)=>({id:n.id,status:n.data.status,
        x:(i%cols+0.5)*width/cols,y:(Math.floor(i/cols)+0.5)*height/rows}))
      const byId = new Map(coords.map(p=>[p.id,p]))
      ctx.strokeStyle='#47667d'; ctx.globalAlpha=0.16
      ctx.beginPath()
      for(const e of edges) {
        const a=byId.get(e.source), b=byId.get(e.target)
        if(a && b){ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y)}
      }
      ctx.stroke(); ctx.globalAlpha=1
      for(const p of coords){ctx.fillStyle=riskColors[p.status];ctx.fillRect(p.x-1,p.y-1,2,2)}
      points.current=coords
    }
    const observer=new ResizeObserver(draw)
    observer.observe(canvas.current)
    return ()=>observer.disconnect()
  },[nodes,edges])
  return <canvas aria-label="Complete network overview" ref={canvas} style={{width:'100%',height:'100%'}} onClick={event=>{
    const box=canvas.current.getBoundingClientRect()
    const x=event.clientX-box.left,y=event.clientY-box.top
    const nearest=points.current.reduce((best,p)=>Math.hypot(p.x-x,p.y-y)<Math.hypot(best.x-x,best.y-y)?p:best)
    onSelect(nearest.id)
  }}/>
}
