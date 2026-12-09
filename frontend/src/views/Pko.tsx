import { useEffect, useState } from 'react'
import { api, fmtDate, fmtDateTime, type EventView, type Item } from '../api'
import { highlight, Spinner, useApp } from '../ui'

interface PkoView {
  replay_status: string; today_status: string; items: Item[]; events: EventView[]
  background: { label: string; url: string; section: string; quote: string; retrieved_utc: string; note: string }
}

export default function Pko() {
  const { refreshKey, toast, refresh } = useApp()
  const [v, setV] = useState<PkoView | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { api.pko().then(r => setV(r as unknown as PkoView)) }, [refreshKey])
  if (!v) return <div className="empty"><Spinner /></div>
  const replayed = v.events.length > 0
  const it = v.items[0]

  return (
    <div className="page">
      <div className="page-head">
        <div><h1>PKO Bank Polski · historical replay</h1>
          <div className="sub">The only real bank in the demo, kept outside the fictional portfolio. Replayed at its own date (24 Oct 2024); never sends email.</div></div>
        <div className="right">
          <button className="btn primary" disabled={busy} onClick={async () => {
            setBusy(true)
            try { await api.pkoReplay(); toast('Replayed PKO report 55/2024 at 24 Oct 2024.'); refresh() } catch (e) { toast(`⚠ ${(e as Error).message}`) } finally { setBusy(false) }
          }}>{busy ? <Spinner /> : '⟲'} {replayed ? 'Replay again' : 'Run historical replay'}</button>
        </div>
      </div>
      {!replayed && <div className="note">Not replayed yet.</div>}
      {replayed && (
        <div className="lab-grid">
          <div className="card card-pad">
            <div className="row"><b className="grow">As of 24 Oct 2024 (replay clock)</b><span className="chip green">{v.replay_status} · {it?.category === 'context' ? 'intel' : it?.category}</span></div>
            {it && <>
              <p style={{ lineHeight: 1.5 }}>{it.english_summary}</p>
              <div className="quote">“{it.evidence_quote}”</div>
              <p className="small">{it.rationale}</p>
              <div className="small"><b>Where to start:</b> {it.suggested_angle}</div>
              <div className="small muted" style={{ marginTop: 6 }}>Missing: {it.missing}</div>
            </>}
            {v.events.map(e => (
              <div key={e.event.id} style={{ marginTop: 14 }}>
                <div className="tiny muted">Source A · {e.event.provenance.publisher} · published {fmtDateTime(e.event.published_utc)} · trusted</div>
                <div className="source-text" style={{ marginTop: 6 }}>{highlight(e.event.text, it?.evidence_quote)}</div>
                <a className="small" href={e.event.url} target="_blank" rel="noreferrer">Original report ↗</a>
              </div>
            ))}
          </div>
          <div>
            <div className="card card-pad" style={{ marginBottom: 12 }}>
              <div className="row"><b className="grow">On today's clock</b><span className="chip">{v.today_status}</span></div>
              <p className="small" style={{ lineHeight: 1.5 }}>Over two years old with no follow-up, the item has aged past the intel window. It is archived, not a current signal.</p>
            </div>
            <div className="card card-pad">
              <div className="row"><b className="grow">Source B · {v.background.label}</b><span className="chip yellow">not dated evidence</span></div>
              <div className="quote" style={{ marginTop: 8 }}>“{v.background.quote}”</div>
              <div className="tiny muted" style={{ marginTop: 6 }}>{v.background.section} · retrieved {fmtDate(v.background.retrieved_utc)}</div>
              <p className="small">{v.background.note}</p>
              <a className="small" href={v.background.url} target="_blank" rel="noreferrer">{v.background.url} ↗</a>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
