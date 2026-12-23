import React from 'react'
import {
  ArrowRight, Blend, Brush, Camera, Check, CircleHelp, Download, FileText, History,
  Info, Layers, LoaderCircle, Map, RefreshCcw, ScanLine, ScanSearch,
  Sparkles, Trash2, Undo2, WandSparkles
} from 'lucide-react'

export const tabs = [
  ['detect', ScanLine, 'Detect AI', 'Check for AI generation and edits'],
  ['restore', WandSparkles, 'Restore', 'Refine faces and remove objects'],
  ['humanise', Sparkles, 'Humanise', 'Refine texture, light and color']
]

export const defaults = {
  restore: {detail:65, lighting:32, color:42, face:0},
  humanise: {detail:42, lighting:58, color:54, face:0}
}
const positions = ['Top left','Top center','Top right','Middle left','Center','Middle right','Bottom left','Bottom center','Bottom right']
const pct = n => n == null ? 'Unavailable' : n < .05 ? '<0.1%' : n >= 99.95 ? '>99.9%' : `${+n.toFixed(1)}%`
const size = n => n < 1048576 ? `${Math.ceil(n/1024)} KB` : `${(n/1048576).toFixed(1)} MB`
export const describe = item => `${item.width} × ${item.height} px  ·  ${size(item.file.size)}`

const regions = tiles => tiles.flatMap((n,i) => n >= 95 ? [positions[i]] : [])

function Explanation({item}) {
  return <div className="explanation">
    <h3>Why this result?</h3>
    <p>{item.reason}</p>
    {item.action?.startsWith('AI detector:') && <span className="edited-note"><History/>Edited in AI detector</span>}
  </div>
}

export function Detection({item, heat, setHeat, report}) {
  const {tiles,label,kind,camera,source,action} = item
  const flagged = regions(tiles)
  const photo = kind==='photo'
  const Icon = photo ? Camera : ['declared','synthetic'].includes(kind) ? Sparkles : CircleHelp
  const history = action==='AI generation' ? 'Made with AI' : action==='AI composite' ? 'Edited with AI' :
    action?.startsWith('AI detector:') ? 'Edited copy' : source ? 'AI tool listed' : 'No AI record found'
  const areaSummary = !tiles.length ? 'Not checked' : flagged.length ? `${flagged.length} of ${tiles.length}` : 'None flagged'
  return <div className={'detect body '+kind}>
    <div className="outcome" role="status">
      <h2><span><Icon/></span>{label}</h2>
      <Explanation item={item}/>
    </div>
    <div className="findings">
      <h3>What we found</h3>
      {source ? <div><Layers/><span>AI tool mentioned</span><b>{source}</b></div> :
        <div><Camera/><span>Camera model</span><b>{camera || 'Not listed'}</b></div>}
      <div><FileText/><span>File history</span><b>{history}</b></div>
      <div><ScanSearch/><span>Areas to review</span><b>{areaSummary}</b></div>
      <p className="result-note"><Info/>{photo && !camera ?
        'This is an estimate. Sharing apps often remove camera details, even from real photos.' :
        'This is an estimate. Editing or sharing a photo can hide clues about how it was made.'}</p>
    </div>
    <button className="heat" role="switch" aria-checked={heat} disabled={!tiles.length} onClick={()=>setHeat(!heat)}>
      <Map/><span>Show checked areas</span><i className="toggle"/>
    </button>
    <button className="soft wide" onClick={report}><FileText/>View full report<ArrowRight/></button>
  </div>
}

export function Range({label, value, change, min=0}) {
  return <label className="range"><span>{label}<b>{value}</b></span>
    <input type="range" min={min} max="100" value={value} onChange={e=>change(+e.target.value)}
      style={{'--value':`${(value-min)/(100-min)*100}%`}}/>
  </label>
}

export function Editor({mode, settings, update, brush, setBrush, strokes, changeStrokes, radius, setRadius, run, output, busy, reset, download}) {
  const restore = mode === 'restore'
  if (output) return <div className="body result">
    <div className="result-icon"><Check size={30}/></div>
    <h2>{restore ? 'Restoration complete' : 'Image humanised'}</h2>
    <p>Drag the divider across your photo to compare the original with the edited version.</p>
    {output.portrait && <p>Portrait refinement applied to the areas you painted.</p>}
    <button className="primary wide" onClick={download}><Download/>Download PNG</button>
    <button className="soft wide" onClick={reset}><RefreshCcw/>Adjust again</button>
  </div>
  const labels = restore ? ['Detail recovery', 'Lighting balance', 'Color correction'] :
    ['Natural texture', 'Soft lighting', 'Color balance']
  const hasPortrait = strokes.some(s=>s.tool==='portrait')
  const canApply = strokes.some(s=>s.tool==='remove') || (hasPortrait && settings.face) ||
    settings.detail || settings.lighting || settings.color
  return <fieldset className="body edit" disabled={busy}>
    <div className="edit-head">
      <h2>{restore ? 'Restore image' : 'Humanise image'}</h2>
      <button className="text" onClick={()=>{update({...defaults[mode]});changeStrokes([]);setBrush(false)}}>Reset</button>
    </div>
    <p>{restore ? 'Recover detail and color. Missing areas can only be approximated.' : 'Soften harsh tones and add fine photographic texture.'}</p>
    {['detail','lighting','color'].map((k,i)=><Range key={k} label={labels[i]} value={settings[k]} change={v=>update({...settings,[k]:v})}/>)}
    <div className="brush-controls">
      <button className={brush==='portrait'?'text selected':'text'} onClick={()=>{
        if(!settings.face) update({...settings,face:55})
        setBrush(brush==='portrait'?false:'portrait')
      }} aria-pressed={brush==='portrait'}>
        <Brush/>{brush==='portrait' ? 'Finish portrait' : 'Refine a face'}
      </button>
    </div>
    {(brush==='portrait'||hasPortrait) && <Range label="Portrait strength" value={settings.face} change={face=>update({...settings,face})}/>}
    <div className="brush-controls">
      <button className={brush==='remove'?'text selected':'text'} onClick={()=>setBrush(brush==='remove'?false:'remove')} aria-pressed={brush==='remove'}>
        <Brush/>{brush==='remove' ? 'Finish brushing' : 'Remove an object'}
      </button>
      <button className="icon" disabled={!strokes.length} title="Undo stroke" aria-label="Undo stroke" onClick={()=>changeStrokes(strokes.slice(0,-1))}><Undo2/></button>
      <button className="icon" disabled={!strokes.length} title="Clear brush" aria-label="Clear brush" onClick={()=>changeStrokes([])}><Trash2/></button>
    </div>
    {brush && <><p>{brush==='portrait' ? 'Paint over a face in green to smooth grain and sharpen details.' : 'Paint over an object in purple to fill the area using nearby pixels. Small selections work best.'}</p>
      <Range label="Brush size" value={radius} change={setRadius} min={5}/></>}
    <button className="primary wide" disabled={!canApply} onClick={run}>
      {busy ? <><LoaderCircle className="spin"/>Processing…</> : restore ? <><WandSparkles/>Restore image</> : <><Sparkles/>Humanise image</>}
    </button>
  </fieldset>
}

export function Report({item}) {
  const {label,reason,scores,source,via,action,credentials,software,camera,tiles,factors} = item
  const flagged = regions(tiles)
  const clues = Object.entries(factors).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1]))
  function save(){
    const blob = new Blob([JSON.stringify({
      file:item.file.name, size:describe(item), verdict:label, reason,
      aiScoresPercent:scores, factorContributions:factors, possibleSource:source, via, action,
      credentials, software, camera, capture:item.capture, cropScoresPercent:Object.fromEntries(tiles.map((n,i)=>[positions[i],n])),
      caveat:'Experimental model estimates. Scores and crop flags cannot prove origin or edits. File metadata can be changed.'
    },null,2)],{type:'application/json'})
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = 'ai-detector-report.json'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),30000)
  }
  return <div className="report">
    <h3>{item.file.name}</h3><p>{describe(item)}</p>
    <Explanation item={item}/>
    <dl>{[
      ['Verdict',label],
      ['Possible AI source',source ? `${source} · ${via}` : 'Unknown'],['Recorded action',action || 'None found'],
      ['Content Credentials (C2PA)',credentials],['Camera',camera || 'Unknown'],...Object.entries(item.capture || {}),['Software',software || 'Unknown']
    ].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    {!!clues.length && <>
      <h3>What influenced the image check?</h3>
      <p>The strongest clues appear first. Each line shows which way that clue pushed the result.</p>
      <dl className="clues">{clues.map(([name,value])=>
        <div key={name}><dt>{name}</dt><dd>{Math.abs(value)<.05 ? 'Little effect' : value>0 ? 'Toward AI' : 'Toward a photo'}</dd></div>)}</dl>
    </>}
    <h3>Areas to review</h3>
    <p>{!tiles.length ? 'No separate areas were checked. This requires enough visible detail and at least 384 pixels on each side.' :
      flagged.length ? `Look at: ${flagged.join(', ').toLowerCase()}. These areas show signs of AI, but that doesn’t prove they were edited.` :
      'None of the nine areas showed strong signs of AI.'}</p>
    <p>Camera details and editing history can be missing or changed. Even a clear result is an estimate.</p>
    <details>
      <summary>Technical details</summary>
      <dl>{Object.entries(scores).map(([name,value])=>
        <div key={name}><dt>{name} AI score</dt><dd>{pct(value)}</dd></div>)}</dl>
      <p>The local model combines fine details at the original resolution with a smaller view of the whole picture. Higher scores mean a closer match to AI images in training. They aren’t probabilities of authenticity.</p>
      {!!tiles.length && <>
        <div className="regions">{tiles.map((n,i)=><span key={i} className={n>=95?'hot':''}>{positions[i]}<b>{pct(n)}</b></span>)}</div>
        <p>Each square marks a 128 × 128 pixel sample. We flag samples that score at least 95%. Areas outside the squares contribute to the whole-image check.</p>
      </>}
    </details>
    <button className="primary wide" onClick={save}><Download/>Download report (.json)</button>
  </div>
}

export function Guide() {
  return <div className="guide">{[
    [ScanLine,'Detect AI','Upload or drop a JPEG, PNG, WebP, HEIC or AVIF up to 25 MB and 25 megapixels. See whether the image looks like a photo or was likely made by AI, why, and which areas to review. These estimates can be wrong.'],
    [ScanSearch,'How the detector decides','Our local model compares colors, edges, textures, grain and repeating patterns with examples it learned from. It also checks the file for camera settings and AI history. A shared copy can lose these clues. Use the original whenever possible.'],
    [CircleHelp,'When to double-check','New generators, artwork, screenshots and heavy edits can fool the detector. A result is an estimate. Verify important decisions with the original file and its creator.'],
    [WandSparkles,'Restore a photo','Tune detail, lighting and color. Brush over a face to refine its texture or over a small object to fill it with nearby colors. Exact recovery needs the original file or editing history.'],
    [Sparkles,'Humanise an image','Adjust texture, lighting and color for a more natural look. This can’t establish authenticity or guarantee any detection result.'],
    [Blend,'Compare and save','Drag the divider to inspect changes. Download a full-resolution PNG copy. Keep your original for its metadata and credentials.'],
    [Info,'Session privacy','The computer hosting AI detector processes your images locally. No photos are sent to external services. History holds up to eight images in this tab until cleared or refreshed. Temporary files may be used during processing.']
  ].map(([Icon,title,desc])=><section key={title}><Icon/><div><h3>{title}</h3><p>{desc}</p></div></section>)}</div>
}
