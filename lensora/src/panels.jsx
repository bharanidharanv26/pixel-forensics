import React from 'react'
import {
  ArrowRight, Blend, Brush, Camera, Check, CircleHelp, Download, FileText, History,
  Info, Layers, LoaderCircle, Map, RefreshCcw, ScanLine, ScanSearch,
  Sparkles, Trash2, Undo2, WandSparkles
} from 'lucide-react'

export const tabs = [
  ['detect', ScanLine, 'Detect AI', 'Check for AI generation and edits'],
  ['restore', WandSparkles, 'Restore', 'Repair faces and remove objects'],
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

export function Detection({item, heat, setHeat, report, secondOpinion, comparing}) {
  const {tiles,label,kind,camera,source,action} = item
  const flagged = regions(tiles)
  const photo = kind==='photo' || kind==='lean-photo'
  const Icon = photo ? Camera : ['declared','synthetic'].includes(kind) ? Sparkles : CircleHelp
  const history = action==='AI generation' ? 'Made with AI' : action==='AI composite' ? 'Edited with AI' :
    action?.startsWith('AI detector:') ? 'Edited copy' : source ? 'AI tool listed' : 'No AI record found'
  const areaSummary = !tiles.length ? 'Not checked' : flagged.length ? `${flagged.length} of ${tiles.length}` : 'None flagged'
  return <div className={'detect body '+kind}>
    <div className="outcome" role="status">
      <h2><span><Icon/></span>{label}</h2>
      <Explanation item={item}/>
      {item.comparison?.label && <div className="explanation comparison" aria-live="polite">
        <h3>TruthScan: {item.comparison.label}</h3>
        <p>{item.comparison.reason}</p>
      </div>}
      {item.comparison?.error && <p className="comparison">{item.comparison.error}</p>}
      {!item.comparison?.label && <button className="text opinion" disabled={!!comparing} onClick={secondOpinion}>
        {comparing===item ? <><LoaderCircle className="spin"/>Checking with TruthScan…</> : <>Get a second opinion<ArrowRight/></>}
      </button>}
    </div>
    <div className="findings">
      <h3>What we found</h3>
      {source ? <div><Layers/><span>AI tool mentioned</span><b>{source}</b></div> :
        <div><Camera/><span>Camera model</span><b>{camera || 'Not listed'}</b></div>}
      <div><FileText/><span>File history</span><b>{history}</b></div>
      <div><ScanSearch/><span>Areas to review</span><b>{areaSummary}</b></div>
      <p className="result-note"><Info/>{photo && !camera ?
        'Sharing apps can remove camera details. Missing details don’t mean a photo was made with AI.' :
        'This is an estimate. Editing or sharing a photo can hide clues about how it was made.'}</p>
    </div>
    <button className="heat" role="switch" aria-checked={heat} disabled={!tiles.length} onClick={()=>setHeat(!heat)}>
      <Map/><span>Show areas on image</span><i className="toggle"/>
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
    {settings.face > 0 && <p>{output.faces ? `Face restoration applied to ${output.faces} ${output.faces === 1 ? 'face' : 'faces'}.` : 'No suitable faces found. Face restoration was skipped.'}</p>}
    <button className="primary wide" onClick={download}><Download/>Download PNG</button>
    <button className="soft wide" onClick={reset}><RefreshCcw/>Adjust again</button>
  </div>
  const labels = restore ? ['Detail recovery', 'Lighting balance', 'Color correction', 'Face restoration'] :
    ['Natural texture', 'Soft lighting', 'Color balance', 'Face refinement']
  return <fieldset className="body edit" disabled={busy}>
    <div className="edit-head">
      <h2>{restore ? 'Restore image' : 'Humanise image'}</h2>
      <button className="text" onClick={()=>update({...defaults[mode]})}>Reset</button>
    </div>
    <p>{settings.face ? 'Face reconstruction can change facial features. Check the result closely.' :
      restore ? 'Recover detail and color. Missing areas can only be approximated.' : 'Soften harsh tones and add fine photographic texture.'}</p>
    {Object.keys(settings).map((k,i)=><Range key={k} label={labels[i]} value={settings[k]} change={v=>update({...settings,[k]:v})}/>)}
    <div className="brush-controls">
      <button className={brush?'text selected':'text'} onClick={()=>setBrush(!brush)} aria-pressed={brush}>
        <Brush/>{brush ? 'Finish brushing' : 'Remove an object'}
      </button>
      <button className="icon" disabled={!strokes.length} title="Undo stroke" aria-label="Undo stroke" onClick={()=>changeStrokes(strokes.slice(0,-1))}><Undo2/></button>
      <button className="icon" disabled={!strokes.length} title="Clear brush" aria-label="Clear brush" onClick={()=>changeStrokes([])}><Trash2/></button>
    </div>
    {brush && <><p>Paint over an object in the photo to reconstruct the area behind it. Other adjustments affect the entire photo.</p>
      <Range label="Brush size" value={radius} change={setRadius} min={5}/></>}
    <button className="primary wide" disabled={!strokes.length && !Object.values(settings).some(Boolean)} onClick={run}>
      {busy ? <><LoaderCircle className="spin"/>Processing…</> : restore ? <><WandSparkles/>Restore image</> : <><Sparkles/>Humanise image</>}
    </button>
  </fieldset>
}

export function Report({item}) {
  const {label,reason,scores,source,via,action,credentials,software,camera,tiles} = item
  const flagged = regions(tiles)
  function save(){
    const blob = new Blob([JSON.stringify({
      file:item.file.name, size:describe(item), verdict:label, reason,
      truthScan:item.comparison?.label ? item.comparison : undefined,
      aiScoresPercent:scores, possibleSource:source, via, action,
      credentials, software, camera, cropScoresPercent:Object.fromEntries(tiles.map((n,i)=>[positions[i],n])),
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
    {item.comparison?.label && <><h3>TruthScan: {item.comparison.label}</h3><p>{item.comparison.reason}</p></>}
    <dl>{[
      ['Verdict',label],
      ['Possible AI source',source ? `${source} · ${via}` : 'Unknown'],['Recorded action',action || 'None found'],
      ['Content Credentials (C2PA)',credentials],['Camera',camera || 'Unknown'],['Software',software || 'Unknown']
    ].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    <h3>Areas to review</h3>
    <p>{!tiles.length ? 'We couldn’t check separate areas. This requires at least 384 pixels on each side.' :
      flagged.length ? `Look at: ${flagged.join(', ').toLowerCase()}. These areas show signs of AI, but that doesn’t prove they were edited.` :
      'None of the nine areas showed strong signs of AI.'}</p>
    <p>Camera details and editing history can be missing or changed. Even a clear result is an estimate.</p>
    <details>
      <summary>Technical details</summary>
      <dl>{Object.entries(scores).map(([name,value])=>
        <div key={name}><dt>{name} AI score</dt><dd>{pct(value)}</dd></div>)}</dl>
      <p>These scores measure how closely the picture matches patterns each detector learned from AI images. They aren’t probabilities that the image is genuine or fake.</p>
      {!!tiles.length && <>
        <div className="regions">{tiles.map((n,i)=><span key={i} className={n>=95?'hot':''}>{positions[i]}<b>{pct(n)}</b></span>)}</div>
        <p>The map blends nine overlapping Detectra checks. We flag areas that score at least 95%.</p>
      </>}
    </details>
    <button className="primary wide" onClick={save}><Download/>Download report (.json)</button>
  </div>
}

export function Guide() {
  return <div className="guide">{[
    [ScanLine,'Detect AI','Upload or drop a JPEG, PNG, WebP, HEIC or AVIF up to 25 MB and 25 megapixels. See whether the image looks like a photo or was likely made by AI, why, and which areas to review. These estimates can be wrong.'],
    [WandSparkles,'Restore a photo','Tune detail, lighting and color. Use face restoration carefully: it can invent features. Brush over objects to reconstruct the background. Exact recovery needs the original file or editing history.'],
    [Sparkles,'Humanise an image','Adjust texture, lighting and color for a more natural look. This can’t establish authenticity or guarantee any detection result.'],
    [Blend,'Compare and save','Drag the divider to inspect changes. Download a full-resolution PNG copy. Keep your original for its metadata and credentials.'],
    [Info,'Session privacy','Checks and edits run on this computer by default. History holds up to eight images in this tab until cleared or refreshed. Temporary server files may be used. Only a confirmed TruthScan comparison sends the original file to an external service.']
  ].map(([Icon,title,desc])=><section key={title}><Icon/><div><h3>{title}</h3><p>{desc}</p></div></section>)}</div>
}
