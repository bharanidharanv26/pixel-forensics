import React, {useEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {
  AlertCircle, Check, CircleHelp, History, ImagePlus, LoaderCircle, Moon,
  PanelsTopLeft, ScanSearch, ShieldCheck, Smartphone, Sun, Upload, X
} from 'lucide-react'
import '@fontsource-variable/inter'
import './style.css'
import {defaults, describe, Detection, Editor, Guide, Report, tabs} from './panels'
import {Preview, maskBlob} from './preview'

const samples = [
  ['alpine-lake','Landscape'], ['portrait','Portrait'], ['neon-city','Cityscape'],
  ['pug','Animal'], ['desert-road','Travel'], ['starlight','Night sky']
]
const samplePath = id => `/samples/${id}.jpg`
const message = 'Lensora could not reach the local server. Check the connection and try again.'
async function request(route, fields) {
  const data = new FormData()
  Object.entries(fields).forEach(([k,v])=>data.append(k,v))
  let res
  try {
    res = await fetch('/api/'+route, {method:'POST',headers:{'X-Lensora':'studio'},body:data})
  } catch {throw new Error(message)}
  if (!res.ok) {
    const err = await res.json().catch(()=>null)
    throw new Error(typeof err?.detail==='string' ? err.detail : 'Processing failed. Please try another image.')
  }
  return res
}

function Modal({title, close, children}) {
  const ref = useRef(null)
  useEffect(()=>{
    const dialog = ref.current
    dialog.showModal()
    return ()=>dialog.close()
  },[])
  return <dialog ref={ref} onCancel={close} onClick={e=>{if (e.target===ref.current) close()}} aria-label={title}>
    <div className="dialog-inner">
      <header><h2>{title}</h2><button aria-label="Close" className="icon" onClick={close}><X/></button></header>
      {children}
    </div>
  </dialog>
}

function Phone(){
  const [data,setData] = useState(null)
  const [error,setError] = useState('')
  async function control(action){
    setData(null)
    setError('')
    try {
      const res = await request(`phone/${action}`,{})
      setData(await res.json())
    } catch(err) {setError(err.message)}
  }
  useEffect(()=>{control('status')},[])
  useEffect(()=>{
    if (!data?.enabled) return
    const timer = setTimeout(()=>control('status'),Math.max(1000,data.expires*1000-Date.now()+1000))
    return ()=>clearTimeout(timer)
  },[data])
  return <div className="phone">
    {error ? <><p>{error}</p><button className="soft wide" onClick={()=>control('status')}>Try again</button></> :
      !data ? <LoaderCircle className="spin"/> :
      data.enabled ? <>
        <p>Scan with your phone’s camera on the same Wi-Fi. Keep this code private and leave Lensora running on your computer.</p>
        <img src={data.qr} alt="QR code for private phone access"/>
        <p>Access ends at {new Date(data.expires*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}. Closing this window leaves access on. If the page won’t open, check your computer’s firewall and Wi-Fi settings.</p>
        <button className="soft wide" onClick={()=>control('stop')}>Turn off phone access</button>
      </> : <>
        <p>Connect your phone and computer to the same trusted home Wi-Fi. Scan a QR code to open a separate studio on your phone for one hour.</p>
        <p>Your computer processes the images. The local connection uses unencrypted HTTP, so avoid shared or public networks. Anyone with the code can use this server until access ends.</p>
        <button className="primary wide" onClick={()=>control('start')}><Smartphone/>Enable phone access</button>
      </>}
  </div>
}

function App(){
  const [dark,setDark] = useState(false)
  const [modal,setModal] = useState(null)
  const [item,setItem] = useState(null)
  const [history,setHistory] = useState([])
  const [mode,setMode] = useState('detect')
  const [heat,setHeat] = useState(false)
  const [busy,setBusy] = useState('Loading sample…')
  const [error,setError] = useState('')
  const [drag,setDrag] = useState(false)
  const [settings,update] = useState(null)
  const [brush,setBrush] = useState(false)
  const [radius,setRadius] = useState(40)
  const [strokes,changeStrokes] = useState([])
  const [output,setOutput] = useState(null)
  const picker = useRef(null)
  const viewer = useRef(null)
  const task = useRef(0)
  const open = ()=>picker.current.click()
  const reveal = ()=>{if (innerWidth<900 || window.scrollY>150) viewer.current.scrollIntoView({behavior:'smooth',block:'start'})}

  function selectMode(tab) {
    setMode(tab)
    setHeat(false)
    setBrush(false)
    changeStrokes([])
    update(defaults[tab])
    setOutput(null)
    setError('')
  }
  function show(entry) {
    setItem(entry)
    selectMode('detect')
    setModal(null)
  }
  async function load(file,sample=null,initial=false){
    if (!file && !sample) return
    if (file?.size > 25*1024*1024) {
      setError('This file exceeds 25 MB. Choose a smaller photo.')
      return
    }
    const id = ++task.current
    setError('')
    setBusy(initial ? 'Loading sample…' : 'Analyzing image…')
    setModal(null)
    if (!initial) reveal()
    try {
      if (sample) {
        const img = await fetch(samplePath(sample))
        if (!img.ok) throw new Error('Could not load this sample.')
        file = new File([await img.blob()],sample+'.jpg',{type:'image/jpeg'})
      }
      let entry
      if (sample === 'alpine-lake') {
        // The bundled report is generated by /api/analyze on this exact file.
        const res = await fetch('/samples/alpine-lake.json')
        entry = {...await res.json(),preview:samplePath(sample)}
      } else {
        const res = await request('analyze',{file})
        entry = await res.json()
        if (sample) entry.preview = samplePath(sample)
      }
      if (id !== task.current) return
      entry = {...entry,file,sample}
      show(entry)
      if (!initial) setHistory(prev=>[entry,...prev.filter(it=>!sample||it.sample!==sample)].slice(0,8))
    } catch (err) {
      if (id===task.current) setError(err.message)
    } finally {
      if (id===task.current) setBusy('')
    }
  }
  useEffect(()=>{
    load(null,'alpine-lake',true)
    const paste = e=>{const f=e.clipboardData?.files[0]; if(f?.type.startsWith('image/') && !document.querySelector('dialog,.fullscreen')) load(f)}
    window.addEventListener('paste',paste)
    return ()=>window.removeEventListener('paste',paste)
  },[])
  useEffect(()=>()=>{if(output) URL.revokeObjectURL(output.url)},[output])
  async function apply() {
    const id = ++task.current
    setBrush(false)
    setBusy(mode==='restore' ? 'Restoring image…' : 'Humanising image…')
    setError('')
    reveal()
    try {
      const fields = {...settings,mode,file:item.file}
      if(strokes.length) fields.mask = await maskBlob(item,strokes)
      const res = await request('edit',fields)
      const blob = await res.blob()
      if (id===task.current) setOutput({url:URL.createObjectURL(blob), faces:+res.headers.get('X-Faces')})
    } catch(err) {
      if(id===task.current) setError(err.message)
    } finally {
      if(id===task.current) setBusy('')
    }
  }
  function download(){
    const a = document.createElement('a')
    a.href=output.url
    a.download=`${item.file.name.replace(/\.[^.]+$/,'')}-${mode==='restore'?'restored':'humanised'}.png`
    a.click()
  }
  return <div className={'app'+(dark?' dark':'')} onDragOver={e=>{e.preventDefault();setDrag(true)}}
    onDragLeave={e=>{if(!e.relatedTarget) setDrag(false)}} onDrop={e=>{e.preventDefault();setDrag(false);load(e.dataTransfer.files[0])}}>
    <input hidden type="file" ref={picker} accept="image/jpeg,image/png,image/webp,image/heic,image/heif,image/avif,.heic,.heif"
      onChange={e=>{load(e.target.files[0]);e.target.value=''}}/>
    <header className="top">
      <div className="wrap bar">
        <a className="brand" href="#studio"><img alt="" src="/lensora.svg"/>Lensora</a>
        <nav>
          <a href="#studio" aria-current="page"><PanelsTopLeft/>Studio</a>
          <button onClick={()=>setModal('History')} disabled={!!busy} aria-label="History"><History/><span>History</span></button>
        </nav>
        <div className="tools">
          {['localhost','127.0.0.1'].includes(location.hostname) &&
            <button className="guide-btn phone-btn" onClick={()=>setModal('Open on phone')} aria-label="Open on phone" title="Open on phone"><Smartphone/><span>Open on phone</span></button>}
          <button className="guide-btn" onClick={()=>setModal('How it works')} aria-label="How it works"><CircleHelp/><span>How it works</span></button>
          <span className="sep"/>
          <button className="icon" onClick={()=>setDark(!dark)} aria-label={dark?'Light mode':'Dark mode'} title={dark?'Light mode':'Dark mode'}>{dark?<Sun/>:<Moon/>}</button>
        </div>
      </div>
    </header>
    <main className="wrap" id="studio">
      <div className="intro">
        <div><h1>Image studio</h1><p>Detect AI, restore details, and refine your photos.</p></div>
        <button className="primary upload" onClick={open}><Upload/>Upload image</button>
      </div>
      <div className="workspace" ref={viewer}>
        {error && <div role="alert"><AlertCircle/>{error}<button className="icon" aria-label="Dismiss" onClick={()=>setError('')}><X/></button></div>}
        <Preview {...{item,heat,mode,output,busy,brush,strokes,changeStrokes,radius}} upload={open}
          remove={()=>{setHistory(history.filter(it=>it!==item));show(null)}}/>
        <section className="panel card" aria-label="Image tools">
          <div className="tabs">{tabs.map(([key,Icon,label])=>
            <button key={key} aria-pressed={mode===key} disabled={!item||!!busy}
              onClick={()=>{if (mode!==key) selectMode(key)}}><Icon/>{label}</button>)}</div>
          {busy && !busy.startsWith('Restor') && !busy.startsWith('Humanis') ?
            <div className="waiting" role="status"><LoaderCircle className="spin"/>{busy}</div> :
            !item ? <div className="waiting"><ScanSearch/><h2>Ready to analyze</h2><p>Upload an image or choose a sample to get started.</p></div> :
            mode==='detect' ? <Detection {...{item,heat}} setHeat={v=>{setHeat(v);if(v)reveal()}} report={()=>setModal('Analysis report')}/> :
            <Editor {...{mode,settings,update,brush,strokes,changeStrokes,radius,setRadius,output,busy,download}}
              setBrush={v=>{setBrush(v);if(v) reveal()}} run={apply} reset={()=>setOutput(null)}/>}
        </section>
      </div>
      <section className="samples">
        <h2>Try a sample</h2>
        <div className="gallery">{samples.map(([id,label])=>
          <button key={id} onClick={()=>load(null,id)} aria-pressed={item?.sample===id}>
            <img alt="" src={`/samples/${id}.webp`}/><span>{label}</span>{item?.sample===id && <i><Check/></i>}
          </button>
        )}</div>
      </section>
      <footer><ShieldCheck/>Your images are processed on this server and aren’t saved after your session.</footer>
    </main>
    {drag && <div className="drag"><ImagePlus/>Drop an image to analyze</div>}
    {modal && <Modal title={modal} close={()=>setModal(null)}>
      {modal==='Open on phone' ? <Phone/> : modal==='How it works' ? <Guide/> : modal==='Analysis report' ? <Report item={item}/> :
        <div className="history">
          <p>{history.length?'Recent images in this tab. Refreshing clears your history.':'No recent images. Upload a photo or try a sample to add it here.'}</p>
          {history.map((it,i)=><button key={i} onClick={()=>{show(it);reveal()}}>
            <img alt="" src={it.preview}/><div className="file"><b>{it.file.name}</b><small>{describe(it)}</small></div>
          </button>)}
          {!!history.length && <button className="soft wide" onClick={()=>setHistory([])}>Clear history</button>}
        </div>}
    </Modal>}
  </div>
}

createRoot(document.getElementById('root')).render(<App/>)
