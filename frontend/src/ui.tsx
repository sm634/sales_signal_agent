import { createContext, useContext, type ReactNode } from 'react'
import type { AppState, Colour, Dimensions, TrailPoint } from './api'
import { fmtDay } from './api'

// ------------------------------------------------------------------ app context

export interface Ctx {
  app: AppState | null
  owner: string | null
  setOwner: (o: string | null) => void
  go: (route: string) => void
  openAccount: (id: string) => void
  openEvidence: (id: string) => void
  ask: (prompt: string) => void
  refreshKey: number
  refresh: () => void
  toast: (msg: string) => void
}
export const AppCtx = createContext<Ctx>(null as unknown as Ctx)
export const useApp = () => useContext(AppCtx)

// ------------------------------------------------------------------ small pieces

export const Dot = ({ c }: { c: string }) => <span className={`dot ${c}`} />

export function Trail({ points, days = 4 }: { points: TrailPoint[]; days?: number }) {
  const last = points.slice(-days)
  return (
    <span className="trail" title={last.map(p => `${fmtDay(p.as_of)}: ${p.colour} ${p.score.toFixed(2)}`).join('\n')}>
      {last.map(p => <i key={p.as_of} className={p.colour} />)}
    </span>
  )
}

const DIM_INFO: Record<keyof Dimensions, { L: string; name: string; scale: string }> = {
  change: { L: 'C', name: 'Change', scale: '0 business-as-usual → 3 clear, dated inflection' },
  fit: { L: 'F', name: 'Fit', scale: '0 unrelated → 3 a process Creatio automates' },
  timing: { L: 'T', name: 'Timing', scale: '0 no window → 3 deadline or mandate dated' },
  access: { L: 'A', name: 'Access', scale: '0 anonymous → 3 named persona with authority' },
}

export function Pips({ value, max = 3 }: { value: number; max?: number }) {
  const before = Array.from({ length: value })
  const after = Array.from({ length: Math.max(0, max - value) })
  return (
    <span className="pips">
      {before.map((_, i) => <i key={`b${i}`} />)}
      <b>{value}</b>
      {after.map((_, i) => <i key={`a${i}`} />)}
    </span>
  )
}

export function DimTile({ dim, value, onClick, selected }: { dim: keyof Dimensions; value: number; onClick?: () => void; selected?: boolean }) {
  const info = DIM_INFO[dim]
  return (
    <button className={`tile s${value}${selected ? ' selected' : ''}`} onClick={onClick} title={`${info.name}: ${value}/3 (${info.scale})`}>
      <span className="L">{info.L}</span>
      <Pips value={value} />
      <span className="lbl">{info.name}</span>
    </button>
  )
}
export const DIMS = Object.keys(DIM_INFO) as Array<keyof Dimensions>
export const dimName = (d: keyof Dimensions) => DIM_INFO[d].name

export function ScoreTile({ score, colour, label = 'Score', onClick, selected }: { score: number; colour: Colour | string; label?: string; onClick?: () => void; selected?: boolean }) {
  return (
    <button className={`tile score-${colour}${selected ? ' selected' : ''}`} onClick={onClick} title="Weighted Signal Scout score (0-3)">
      <span className="L" style={{ fontSize: 24 }}>{score.toFixed(2)}</span>
      <span className="lbl">{label}</span>
    </button>
  )
}

export function ConfidenceTile({ value, gate, onClick, selected }: { value: number; gate: number; onClick?: () => void; selected?: boolean }) {
  const cls = value >= 0.8 ? 's3' : value >= gate ? 's2' : 's0'
  return (
    <button className={`tile ${cls}${selected ? ' selected' : ''}`} onClick={onClick} title={`Model confidence. Below ${gate.toFixed(2)} the item is downgraded one level.`}>
      <span className="L" style={{ fontSize: 24 }}>{Math.round(value * 100)}%</span>
      <span className="lbl">Confidence</span>
    </button>
  )
}

const SRC_ICON: Record<string, [string, string]> = {
  procurement: ['⚖', '#6b4bd8'], regulatory: ['🏛', '#0e7c86'], earnings: ['📊', '#2f6fdb'], filing: ['📄', '#2f6fdb'],
  press_release: ['📣', '#e2621b'], job_ad: ['👤', '#c2378b'], linkedin: ['in', '#0a66c2'], news: ['📰', '#56627a'], other: ['•', '#56627a'],
}
export function SourceIcon({ type, size = 28 }: { type: string; size?: number }) {
  const [ch, bg] = SRC_ICON[type] ?? SRC_ICON.other
  return <span className="src-ico" style={{ background: bg, width: size, height: size, fontSize: type === 'linkedin' ? 12 : 13, fontWeight: 700 }}>{ch}</span>
}

const TOPIC_ICON: Record<string, [string, string]> = {
  financial_results: ['📊', '#2f6fdb'], strategy: ['🧭', '#7b4fd6'], technology: ['🖥', '#0e7c86'], executive_change: ['👔', '#e2621b'],
  regulatory: ['🏛', '#c0392b'], hiring: ['👤', '#c2378b'], procurement: ['⚖', '#6b4bd8'], funding: ['💶', '#2f9e44'], corporate: ['🏢', '#56627a'],
}
export function TopicIcon({ topic }: { topic: string }) {
  const [ch, bg] = TOPIC_ICON[topic] ?? TOPIC_ICON.corporate
  return <span className="src-ico" style={{ background: bg }}>{ch}</span>
}

export function Avatar({ text, colour, size }: { text: string; colour?: string; size?: number }) {
  const bg = colour === 'red' ? '#c23a3e' : colour === 'yellow' ? '#c98a0c' : colour === 'green' ? '#2a8d3e' : '#22345a'
  return <span className="avatar" style={{ background: bg, ...(size ? { width: size, height: size } : {}) }}>{text}</span>
}

export function Spinner() { return <span className="spinner" /> }

export function Section({ title, children, right }: { title: ReactNode; children: ReactNode; right?: ReactNode }) {
  return (
    <>
      <div className="section-title">{title}{right && <span style={{ marginLeft: 'auto' }}>{right}</span>}</div>
      {children}
    </>
  )
}

// ------------------------------------------------------------------ markdown with citations

function inline(text: string, onEvidence: (id: string) => void, onAccount: (id: string) => void, key: string): ReactNode[] {
  const out: ReactNode[] = []
  const re = /\[\[(evidence|account):([^\]]+)\]\]|\*\*([^*]+)\*\*|`([^`]+)`/g
  let last = 0
  let m: RegExpExecArray | null
  let n = 0
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const k = `${key}-${n++}`
    if (m[1] === 'evidence') {
      const id = m[2].trim()
      out.push(<button key={k} className="cite" title={`Open source ${id}`} onClick={() => onEvidence(id)}>source</button>)
    } else if (m[1] === 'account') {
      const id = m[2].trim()
      out.push(<button key={k} className="acc-ref" onClick={() => onAccount(id)} title={`Open ${id}`}>({id})</button>)
    } else if (m[3]) out.push(<b key={k}>{m[3]}</b>)
    else if (m[4]) out.push(<code key={k}>{m[4]}</code>)
    last = re.lastIndex
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function Markdown({ text }: { text: string }) {
  const { openEvidence, openAccount } = useApp()
  const lines = text.split('\n')
  const blocks: ReactNode[] = []
  let list: { ordered: boolean; items: string[] } | null = null
  const flush = () => {
    if (!list) return
    const items = list.items.map((it, i) => <li key={i}>{inline(it, openEvidence, openAccount, `l${blocks.length}-${i}`)}</li>)
    blocks.push(list.ordered ? <ol key={blocks.length}>{items}</ol> : <ul key={blocks.length}>{items}</ul>)
    list = null
  }
  for (const raw of lines) {
    const line = raw.trimEnd()
    const ul = /^\s*[-*•]\s+(.*)/.exec(line)
    const ol = /^\s*\d+[.)]\s+(.*)/.exec(line)
    if (ul || ol) {
      const ordered = !!ol
      if (!list || list.ordered !== ordered) { flush(); list = { ordered, items: [] } }
      list.items.push((ul ?? ol)![1])
      continue
    }
    flush()
    if (!line.trim()) continue
    const h = /^#{1,4}\s+(.*)/.exec(line)
    blocks.push(h ? <p key={blocks.length}><b>{h[1]}</b></p> : <p key={blocks.length}>{inline(line, openEvidence, openAccount, `p${blocks.length}`)}</p>)
  }
  flush()
  return <>{blocks}</>
}

export function highlight(text: string, quote?: string | null): ReactNode {
  // Highlights each verbatim fragment of a (possibly elided "A … B") quote, tolerating quote-mark differences.
  if (!quote) return text
  const frags = quote.replace(/\s*…$/, '').split(/\s*(?:…|\.\.\.)\s*/).map(f => f.trim()).filter(Boolean)
  const strip = (s: string) => s.replace(/[„“”"«»]/g, '')
  const out: ReactNode[] = []
  let rest = text
  let k = 0
  for (const f of frags) {
    let i = rest.indexOf(f)
    let len = f.length
    if (i < 0) {
      // tolerate quote marks: map positions through a stripped copy
      const sf = strip(f)
      const map: number[] = []
      let sr = ''
      for (let j = 0; j < rest.length; j++) if (!/[„“”"«»]/.test(rest[j])) { map.push(j); sr += rest[j] }
      const si = sr.indexOf(sf)
      if (si < 0) continue
      i = map[si]
      len = map[si + sf.length - 1] - i + 1
    }
    out.push(rest.slice(0, i), <mark key={k++}>{rest.slice(i, i + len)}</mark>)
    rest = rest.slice(i + len)
  }
  out.push(rest)
  return <>{out}</>
}
