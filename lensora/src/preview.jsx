import React, {useEffect, useLayoutEffect, useRef, useState} from 'react'
import {ChevronsLeftRight, FileImage, Maximize2, Minimize2, Minus, Plus, Trash2} from 'lucide-react'
import {describe} from './panels'

function geometry(item) {
  const scale = 1600 / Math.max(item.width,item.height)
  return [Math.round(item.width*scale),Math.round(item.height*scale)]
}

function paint(canvas, strokes, mask) {
  const ctx = canvas.getContext('2d')
  ctx.clearRect(0,0,canvas.width,canvas.height)
  if (mask) {
    ctx.fillStyle = 'black'
    ctx.fillRect(0,0,canvas.width,canvas.height)
  }
  ctx.lineCap = ctx.lineJoin = 'round'
  for (const stroke of strokes) {
    ctx.strokeStyle = mask ? 'white' : stroke.tool==='portrait' ? '#12b78a' : '#9271ff'
    ctx.lineWidth = stroke.size
    ctx.beginPath()
    const [x,y] = stroke.points[0]
    ctx.moveTo(x,y)
    ctx.lineTo(x+.01,y)
    for (const [px,py] of stroke.points) ctx.lineTo(px,py)
    ctx.stroke()
  }
}

export function maskBlob(item, strokes) {
  const canvas = document.createElement('canvas')
  ;[canvas.width,canvas.height] = geometry(item)
  paint(canvas,strokes,true)
  return new Promise(resolve=>canvas.toBlob(resolve))
}

function BrushLayer({item, strokes, change, enabled, radius}) {
  const canvas = useRef(null)
  const drawing = useRef(null)
  const [w,h] = geometry(item)
  useLayoutEffect(()=>paint(canvas.current,strokes,false),[strokes,w,h])
  function point(e) {
    const bounds = canvas.current.getBoundingClientRect()
    return [(e.clientX-bounds.left)/bounds.width*w,(e.clientY-bounds.top)/bounds.height*h]
  }
  return <canvas width={w} height={h} ref={canvas} className="layer brush" aria-label={enabled==='portrait'?'Portrait brush':'Object removal brush'}
    style={{pointerEvents:enabled?'auto':'none'}}
    onPointerDown={e=>{
      if (!e.isPrimary || e.button !== 0) return
      canvas.current.setPointerCapture(e.pointerId)
      drawing.current = {tool:enabled,size:radius*2, points:[point(e)]}
      paint(canvas.current,[...strokes,drawing.current],false)
    }}
    onPointerMove={e=>{
      if (!drawing.current || !e.isPrimary) return
      drawing.current.points.push(point(e))
      paint(canvas.current,[...strokes,drawing.current],false)
    }}
    onLostPointerCapture={()=>{
      if (drawing.current) change([...strokes,drawing.current])
      drawing.current = null
    }}/>
}

function Heatmap({item:{tiles,width,height}}) {
  const canvas = useRef(null)
  useEffect(()=>{
    const ctx = canvas.current.getContext('2d')
    ctx.clearRect(0,0,ctx.canvas.width,ctx.canvas.height)
    ctx.setTransform(ctx.canvas.width/width,0,0,ctx.canvas.height/height,0,0)
    tiles.forEach((value,i)=>{
      const x = Math.round(width*(1+i%3)/4)-64
      const y = Math.round(height*(1+Math.floor(i/3))/4)-64
      const t = value/100
      const color = `${Math.min(255,48+380*t)},${140+80*Math.sin(t*Math.PI)-90*t},${244*(1-t)+30}`
      ctx.fillStyle = `rgba(${color},.4)`
      ctx.fillRect(x,y,128,128)
      ctx.lineWidth = Math.max(2,Math.max(width,height)/550)
      ctx.strokeStyle = 'white'
      ctx.strokeRect(x,y,128,128)
      ctx.strokeStyle = `rgb(${color})`
      ctx.strokeRect(x+ctx.lineWidth,y+ctx.lineWidth,128-2*ctx.lineWidth,128-2*ctx.lineWidth)
    })
    ctx.resetTransform()
  },[tiles,width,height])
  const scale = Math.min(1,2048/Math.max(width,height))
  return <canvas ref={canvas} className="layer" width={Math.round(width*scale)} height={Math.round(height*scale)} aria-label="Nine checked areas, blue for low AI signal and red for high"/>
}

function Compare({output}) {
  const [value,set] = useState(50)
  return <>
    <img src={output.url} alt="Edited" className="layer" style={{clipPath:`inset(0 0 0 ${value}%)`}}/>
    <div className="divider" style={{left:`${value}%`}}><ChevronsLeftRight/></div>
    <input type="range" min="0" max="100" aria-label="Before and after" value={value} className="layer compare" onChange={e=>set(e.target.value)}/>
    <span className="glass after-label">After</span>
  </>
}

export function Preview({item, heat, mode, output, busy, brush, strokes, changeStrokes, radius, remove}) {
  const [zoom,setZoom] = useState(100)
  const [full,setFull] = useState(false)
  const [original,setOriginal] = useState(null)
  const [bounds,setBounds] = useState([0,0])
  const box = useRef(null)
  const frame = useRef(null)
  const drag = useRef(null)
  useEffect(()=>{
    // Use native resolution for inspection, with the server preview for unsupported phone formats.
    if (!item || item.sample || !['image/jpeg','image/png','image/webp'].includes(item.file.type)) return
    const url = URL.createObjectURL(item.file)
    const img = new Image()
    img.onload = ()=>{
      if (img.naturalWidth===item.width && img.naturalHeight===item.height) setOriginal({item,url})
    }
    img.src = url
    return ()=>{
      img.onload = null
      setOriginal(null)
      URL.revokeObjectURL(url)
    }
  },[item])
  useLayoutEffect(()=>{
    const obs = new ResizeObserver(([entry])=>setBounds([entry.contentRect.width,entry.contentRect.height]))
    obs.observe(box.current)
    return ()=>obs.disconnect()
  },[])
  useLayoutEffect(()=>{
    const el = box.current
    el.scrollLeft = (el.scrollWidth-el.clientWidth)/2
    el.scrollTop = (el.scrollHeight-el.clientHeight)/2
  },[bounds, zoom, item])
  useEffect(()=>{
    if (!full) return
    const exit = e=>{if (e.key==='Escape') setFull(false)}
    document.addEventListener('keydown',exit)
    document.body.style.overflow = 'hidden'
    frame.current.querySelector('.expand').focus()
    return ()=>{
      document.removeEventListener('keydown',exit)
      document.body.style.overflow = ''
    }
  },[full])
  useEffect(()=>setZoom(100),[item,output])
  const cover = item?.sample && !full && mode==='detect' && !heat && bounds[0]>0
  const scale = item ? (cover ? Math.max : Math.min)(bounds[0]/item.width,bounds[1]/item.height)*zoom/100 : 1
  return <section className={'viewer card'+(full?' fullscreen':'')} ref={frame} aria-label="Image preview">
    <div className={'stage'+(item && item.width/item.height<1.2 ? ' portrait' : '')}>
      <div className="scroll" ref={box} style={{overflow:zoom>100?'auto':'hidden',cursor:zoom>100?'grab':''}}
        onPointerDown={e=>{
          if (e.pointerType!=='mouse'||zoom===100||brush||output) return
          e.currentTarget.setPointerCapture(e.pointerId)
          drag.current = [e.clientX,e.clientY,box.current.scrollLeft,box.current.scrollTop]
        }}
        onPointerMove={e=>{
          if (!drag.current) return
          const [x,y,l,t] = drag.current
          box.current.scrollTo(l+x-e.clientX,t+y-e.clientY)
        }}
        onLostPointerCapture={()=>drag.current=null}>
        {item && <div className="plane" style={{width:item.width*scale,height:item.height*scale}}>
          <img className="layer" src={original?.item===item ? original.url : item.preview} draggable="false" alt={item.file.name}/>
          {heat && <Heatmap item={item}/>}
          {output ? <Compare output={output}/> : mode !== 'detect' &&
            <BrushLayer item={item} strokes={strokes} change={changeStrokes} enabled={!busy && brush} radius={radius}/>}
        </div>}
      </div>
      {item && <>
        <span className="glass corner">{output ? 'Before' : heat ? 'AI signals' : brush ? 'Brush selection' : item.sample ? 'Sample image' : 'Original'}</span>
        <button className="glass expand" aria-label={full?'Exit fullscreen':'Expand image'} title={full?'Exit fullscreen':'Expand image'} onClick={()=>setFull(!full)}>
          {full ? <Minimize2/> : <Maximize2/>}
        </button>
        {heat && <span className="glass legend">Low<i/>High</span>}
      </>}
      {busy && <div className="scanning"><span className="glass">{busy}</span></div>}
    </div>
    {item && <div className="filebar">
      <div className="file-icon"><FileImage/></div>
      <div className="file"><b title={item.file.name}>{item.file.name}</b><small>{describe(item)}</small></div>
      <div className="zoom">
        <button aria-label="Zoom out" disabled={zoom===100} onClick={()=>setZoom(zoom-25)}><Minus/></button>
        <button aria-label="Reset zoom" onClick={()=>setZoom(100)}>{zoom}%</button>
        <button aria-label="Zoom in" disabled={zoom===300} onClick={()=>setZoom(zoom+25)}><Plus/></button>
      </div>
      {!full && <button className="icon delete" aria-label="Remove image" title="Remove image" onClick={remove} disabled={!!busy}><Trash2/></button>}
    </div>}
  </section>
}
