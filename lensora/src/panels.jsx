import React from 'react'
import {
  ArrowRight, BadgeCheck, Blend, Brush, Check, CircleHelp, Cpu, Download, FileText,
  Info, Layers, LoaderCircle, Map, RefreshCcw, ScanLine, ScanSearch,
  Sparkles, Trash2, Undo2, WandSparkles
} from 'lucide-react'

export const tabs = [
  ['detect', ScanLine, 'Detect'], ['restore', WandSparkles, 'Restore'], ['humanise', Sparkles, 'Humanise']
]

export const defaults = {
  restore: {detail:65, lighting:32, color:42, face:0},
  humanise: {detail:42, lighting:58, color:54, face:0}
}
const positions = ['Top left','Top center','Top right','Middle left','Center','Middle right','Bottom left','Bottom center','Bottom right']
const pct = n => n == null ? 'Unavailable' : n < .05 ? '<0.1%' : n >= 99.95 ? '>99.9%' : `${+n.toFixed(1)}%`
const size = n => n < 1048576 ? `${Math.ceil(n/1024)} KB` : `${(n/1048576).toFixed(1)} MB`
export const describe = item => `${item.width} × ${item.height} px  ·  ${size(item.file.size)}`

function summary(item) {
  const {ai, source, action, uncertain, tiles} = item
  const flagged = tiles.flatMap((n,i) => n >= 80 ? [positions[i]] : [])
  const mixed = action === 'AI composite' || action?.startsWith('Lensora:')
  const conflict = ai < 50 && (source || action)
  if (ai == null) return {label:'No model score', text:'Check the detector installation. File evidence is still available.', flagged}
  if (mixed || conflict) return {label:'Review edits', text:'The file contains editing or AI-related metadata. See the report for details.', flagged}
  if (uncertain) return {label:'Inconclusive', text:'There is too little consistent evidence to classify this image.', flagged}
  if (ai >= 50) return {label:'Likely AI-generated', text:'The model found patterns common in generated images.', flagged, kind:'synthetic'}
  return {label:'Likely real', text:'This image shows few signs of AI generation.', flagged, kind:'real'}
}

export function Detection({item, heat, setHeat, report}) {
  const {ai, tiles} = item
  const {label, text, flagged, kind} = summary(item)
  const score = ai == null ? null : Math.max(ai,100-ai)
  const Icon = kind === 'real' ? BadgeCheck : kind ? Sparkles : CircleHelp
  return <div className={'detect body '+(kind || 'mixed')}>
    <div className="outcome">
      <div className="gauge">
        <svg viewBox="0 0 120 120" aria-hidden="true">
          <circle cx="60" cy="60" r="54" />
          <circle cx="60" cy="60" r="54" pathLength="100" strokeDasharray={`${score ?? 0} 100`} />
        </svg>
        <strong>{ai == null ? '—' : pct(score)}</strong>
        <small>{ai == null ? 'No score' : ai > 50 ? 'AI-generated' : 'Real image'}</small>
      </div>
      <div>
        <h2><Icon size={23}/>{label}</h2>
        <p>{text}</p>
      </div>
    </div>
    <div className="findings">
      <div><Cpu/><span>{ai > 50 ? 'Real image' : 'AI-generated'}</span><b>{pct(ai == null ? null : ai > 50 ? 100-ai : ai)}</b></div>
      <div><Layers/><span>Possible AI source</span><b>{item.source || 'Unknown'}</b></div>
      <div><ScanSearch/><span>Potential edits</span><b>{!tiles.length ? 'Unavailable' : flagged.length ? `${flagged.length} of 9 regions` : 'None flagged'}</b></div>
    </div>
    <button className="heat" role="switch" aria-checked={heat} disabled={!tiles.length} onClick={()=>setHeat(!heat)}>
      <Map/><span>Show heatmap</span><i className="toggle"/>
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
  const {label, flagged} = summary(item)
  const {ai, source, via, action, credentials, software, camera, tiles, views} = item
  function save(){
    const blob = new Blob([JSON.stringify({
      file:item.file.name, size:describe(item), verdict:label, model:'Ateeqq/ai-vs-human-image-detector',
      aiScorePercent:ai, originalAndFlippedScores:views, possibleSource:source, via, action,
      credentials, software, camera, cropScoresPercent:Object.fromEntries(tiles.map((n,i)=>[positions[i],n])),
      caveat:'Experimental model estimates. Scores and crop flags cannot prove origin or edits. File metadata can be changed.'
    },null,2)],{type:'application/json'})
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = 'lensora-report.json'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),30000)
  }
  return <div className="report">
    <h3>{item.file.name}</h3><p>{describe(item)}</p>
    <dl>{[
      ['Verdict',label],['AI-generated score',pct(ai)],['Real image score',pct(ai == null ? null : 100-ai)],
      ['Possible AI source',source ? `${source} · ${via}` : 'Unknown'],['Recorded action',action || 'None found'],
      ['Content Credentials (C2PA)',credentials],['Camera',camera || 'Unknown'],['Software',software || 'Unknown']
    ].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    <h3>Regional analysis</h3>
    {tiles.length ? <>
      <div className="regions">{tiles.map((n,i)=><span key={i} className={n>=80?'hot':''}>{positions[i]}<b>{pct(n)}</b></span>)}</div>
      <p>{flagged.length ? `Review: ${flagged.join(', ')}.` : 'No regions reached the review threshold.'} The heatmap blends nine overlapping crops. Scores of 80% or more flag AI-like patterns. They can’t confirm where an edit occurred.</p>
    </> : <p>Regional analysis needs a working detector and at least 192 pixels on each side.</p>}
    <h3>How to read this result</h3>
    <p>Lensora averages the AI scores for the original and mirrored image{views.length ? ` (${views.map(pct).join(' and ')})` : ''} using Ateeqq’s experimental SigLIP classifier. The scores are uncalibrated and can be wrong, especially for artwork, compressed photos and new generators.</p>
    <p>Source hints come from embedded metadata and credentials. Metadata can be missing or forged. A valid credential alone does not establish that the scene is real.</p>
    <button className="primary wide" onClick={save}><Download/>Download report (.json)</button>
  </div>
}

export function Guide() {
  return <div className="guide">{[
    [ScanLine,'Detect AI','Upload or drop a JPEG, PNG, WebP, HEIC or AVIF up to 25 MB and 25 megapixels. Review model scores, regional signals and any generator names recorded in the file. These estimates can be wrong.'],
    [WandSparkles,'Restore a photo','Tune detail, lighting and color. Use face restoration carefully: it can invent features. Brush over objects to reconstruct the background. Exact recovery needs the original file or editing history.'],
    [Sparkles,'Humanise an image','Adjust texture, lighting and color for a more natural look. This can’t establish authenticity or guarantee any detection result.'],
    [Blend,'Compare and save','Drag the divider to inspect changes. Download a full-resolution PNG copy. Keep your original for its metadata and credentials.'],
    [Info,'Session privacy','Processing runs on the computer hosting Lensora. History holds up to eight images in this tab until cleared or refreshed. Temporary server files may be used during processing. No photos are sent to external AI services.']
  ].map(([Icon,title,desc])=><section key={title}><Icon/><div><h3>{title}</h3><p>{desc}</p></div></section>)}</div>
}
