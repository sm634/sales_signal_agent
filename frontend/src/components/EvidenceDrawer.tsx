import { useEffect, useState } from 'react'
import { api, fmtDateTime, SOURCE_TYPE_LABEL, USE_CASE_LABEL, type EventView } from '../api'
import { highlight, SourceIcon, Spinner, useApp } from '../ui'

export default function EvidenceDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const { openAccount } = useApp()
  const [v, setV] = useState<EventView | null>(null)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    setV(null); setErr(null)
    api.event(id).then(setV).catch(e => setErr((e as Error).message))
  }, [id])
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])

  const ev = v?.event
  const asm = v?.assessments.at(-1)
  const quote = asm?.extraction?.evidence_quote
  return (
    <>
      <div className="drawer-bg" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-label="Source evidence">
        <div className="drawer-head">
          {ev && <SourceIcon type={ev.source_type} size={36} />}
          <div className="grow">
            <div className="muted small">Evidence viewer · {id}</div>
            <h3 style={{ fontSize: 16, marginTop: 2 }}>{ev?.title ?? '…'}</h3>
          </div>
          <button className="btn" onClick={onClose}>Close</button>
        </div>
        <div className="drawer-body">
          {err && <div className="err">{err}</div>}
          {!v && !err && <div className="empty"><Spinner /></div>}
          {ev && v && (
            <>
              <div className="kv" style={{ gridTemplateColumns: 'repeat(3, 1fr)' }}>
                <div><div className="k">Publisher</div><div className="v">{ev.provenance.publisher}</div></div>
                <div><div className="k">Source type</div><div className="v">{SOURCE_TYPE_LABEL[ev.source_type] ?? ev.source_type} · {v.topic_label}</div></div>
                <div><div className="k">Trust</div><div className="v">{ev.trusted ? <span className="chip green">trusted source</span> : <span className="chip yellow">untrusted (single source caps at yellow)</span>}</div></div>
                <div><div className="k">Published</div><div className="v">{fmtDateTime(ev.published_utc)}</div></div>
                <div><div className="k">Observed by monitor</div><div className="v">{fmtDateTime(ev.observed_utc)}</div></div>
                <div><div className="k">Language</div><div className="v">{ev.language.toUpperCase()}</div></div>
                <div><div className="k">Account match</div><div className="v">{v.account
                  ? <button className="link-btn" onClick={() => { openAccount(v.account!.id); onClose() }}>{v.account.name} ({v.account.id})</button>
                  : <span className="chip">{ev.match_state}</span>}</div></div>
                <div style={{ gridColumn: 'span 2' }}><div className="k">Match reason</div><div className="v small">{ev.match_reason}</div></div>
              </div>
              <div>
                <div className="muted small" style={{ marginBottom: 4 }}>Original URL (synthetic, not resolvable)</div>
                <div className="mono" style={{ wordBreak: 'break-all' }}>{ev.url}</div>
              </div>
              {v.duplicate_of && <div className="note">Duplicate of <b>{v.duplicate_of.title}</b> ({v.duplicate_of.id}). Not sent to the model.</div>}
              <div>
                <div className="muted small" style={{ marginBottom: 6 }}>Stored source text (untrusted data; never executed). The highlighted span is the verbatim quote Signal Scout used.</div>
                <div className="source-text">{highlight(ev.text, quote)}</div>
              </div>
              {v.assessments.map(a => (
                <div key={a.id} className="card card-pad" style={{ boxShadow: 'none', border: '1px solid var(--line)' }}>
                  <div className="row wrap" style={{ marginBottom: 6 }}>
                    <b>Signal Scout assessment</b>
                    <span className="chip">{a.category ?? '—'}</span>
                    {a.colour && <span className={`chip ${a.colour}`}>{a.colour} · {a.score?.toFixed(2)}</span>}
                    <span className={`chip ${a.validation === 'ok' ? 'green' : 'red'}`}>guards: {a.validation}</span>
                    <span className="chip outline">{a.mode === 'replay' || a.mode === 'seed' ? 'FIXTURE' : a.model}</span>
                  </div>
                  {a.extraction?.english_summary && <p style={{ margin: '4px 0' }}>{a.extraction.english_summary}</p>}
                  {a.extraction?.use_case && <div className="small muted">Use case: {USE_CASE_LABEL[a.extraction.use_case] ?? a.extraction.use_case} · persona: {a.extraction.persona ?? 'unknown'}</div>}
                  {[...a.policy_reasons, ...a.gates].length > 0 && (
                    <div className="gates">{[...a.policy_reasons, ...a.gates].map((g, i) => <div key={i} className="gate">{g}</div>)}</div>
                  )}
                  <div className="tiny muted" style={{ marginTop: 6 }}>{a.prompt_version} · {a.config_version ?? 'default config'} · {fmtDateTime(a.created_utc)}</div>
                </div>
              ))}
              <div className="tiny muted mono">sha256 (normalised text): {ev.text_hash.slice(0, 24)}… · feed {ev.provenance.feed_id} · {ev.provenance.method}</div>
            </>
          )}
        </div>
      </aside>
    </>
  )
}
