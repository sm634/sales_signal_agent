import { useEffect, useState } from 'react'
import { api, COLOUR_LABEL, fmtDate, SOURCE_TYPE_LABEL, type LabItemIn, type LabResult } from '../api'
import { DIMS, DimTile, SourceIcon, Spinner, useApp } from '../ui'

interface Row extends LabItemIn { on: boolean }
const TYPES = ['news', 'earnings', 'procurement', 'press_release', 'regulatory', 'job_ad', 'linkedin', 'filing']
const daysAgoIso = (asOf: string, d: number) => new Date(new Date(asOf).getTime() - d * 86400000).toISOString().replace(/\.\d+Z$/, 'Z')

export default function Lab() {
  const { app, owner, toast } = useApp()
  const [account, setAccount] = useState({ name: 'Danube Bank', state: 'standard', override_anti_signal: false })
  const [rows, setRows] = useState<Row[]>([])
  const [instructions, setInstructions] = useState('')
  const [remit, setRemit] = useState('')
  const [mode, setMode] = useState<'replay' | 'live'>('replay')
  const [busy, setBusy] = useState(false)
  const [runs, setRuns] = useState<Array<{ label: string; r: LabResult }>>([])
  const asOf = app?.clock.as_of ?? new Date().toISOString()

  const loadDemo = async () => {
    const d = await api.labDemo()
    setAccount({ name: d.account.name, state: String(d.account.state ?? 'standard'), override_anti_signal: false })
    setRows(d.items.map(i => ({ ...i, on: !i.optional })))
    setRemit(d.remit_instruction)
    setInstructions('')
    setRuns([])
  }
  useEffect(() => { void loadDemo() }, [])

  const run = async () => {
    const items = rows.filter(r => r.on).map(({ on: _on, ...r }) => ({ ...r, published_at: daysAgoIso(asOf, r.days_ago ?? 0) }))
    setBusy(true)
    try {
      const r = await api.labRun({ owner, account: { id: 'LAB', name: account.name, aliases: [account.name], state: account.state, override_anti_signal: account.override_anti_signal }, items, custom_instructions: instructions, mode })
      const label = `Run ${runs.length + 1}: ${items.length} item${items.length === 1 ? '' : 's'}${instructions.trim() ? ' + instructions' : ''}${account.override_anti_signal ? ' + override' : ''}`
      setRuns(rs => [{ label, r }, ...rs].slice(0, 6))
    } catch (e) { toast(`⚠ ${(e as Error).message}`) } finally { setBusy(false) }
  }

  const upd = (i: number, patch: Partial<Row>) => setRows(rs => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  const last = runs[0]?.r

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Scout Lab</h1>
          <div className="sub">A sandbox for mock ingestion: paste items for a test account, adjust instructions, and rerun. Lab runs never touch the portfolio, the inbox or anyone's live configuration.</div>
        </div>
        <div className="right">
          <button className="btn" onClick={loadDemo}>Load four-minute demo</button>
        </div>
      </div>
      <div className="lab-grid">
        <div>
          <div className="card card-pad" style={{ marginBottom: 12 }}>
            <div className="row wrap" style={{ gap: 14 }}>
              <div className="field grow"><label>Test account</label><input value={account.name} onChange={e => setAccount({ ...account, name: e.target.value })} /></div>
              <div className="field"><label>Account state</label>
                <select value={account.state} onChange={e => setAccount({ ...account, state: e.target.value })}>
                  <option value="active">active (open opp)</option><option value="standard">standard</option><option value="dormant">dormant</option>
                </select></div>
              <div className="field"><label>Mode</label>
                <select value={mode} onChange={e => setMode(e.target.value as 'replay' | 'live')}>
                  <option value="replay">Replay (demo fixtures)</option>
                  <option value="live" disabled={!app?.live_available}>Live ({app?.model})</option>
                </select></div>
            </div>
            <label className="toggle" style={{ marginTop: 10 }}>
              <input type="checkbox" checked={account.override_anti_signal} onChange={e => setAccount({ ...account, override_anti_signal: e.target.checked })} />
              Manual override: ignore the anti-signal cap
            </label>
          </div>

          {rows.map((r, i) => (
            <div key={i} className={`lab-item${r.on ? '' : ' off'}`}>
              <div className="row" style={{ marginBottom: 6 }}>
                <input type="checkbox" checked={r.on} onChange={e => upd(i, { on: e.target.checked })} style={{ width: 'auto' }} />
                <b className="small grow">Item {i + 1}</b>
                <span className="tiny muted">published {fmtDate(daysAgoIso(asOf, r.days_ago ?? 0))}</span>
                <button className="link-btn tiny" onClick={() => setRows(rs => rs.filter((_, j) => j !== i))}>remove</button>
              </div>
              <div className="grid">
                <select value={r.source_type} onChange={e => upd(i, { source_type: e.target.value })}>
                  {TYPES.map(t => <option key={t} value={t}>{SOURCE_TYPE_LABEL[t] ?? t}</option>)}
                </select>
                <input value={r.title} onChange={e => upd(i, { title: e.target.value })} placeholder="Title" />
                <select value={r.days_ago ?? 0} onChange={e => upd(i, { days_ago: Number(e.target.value) })} title="Published">
                  {[0, 1, 2, 3, 7, 14, 30].map(d => <option key={d} value={d}>{d === 0 ? 'today' : `${d}d ago`}</option>)}
                </select>
              </div>
              <textarea value={r.body} onChange={e => upd(i, { body: e.target.value })} placeholder="Body text" />
              <input value={r.url} onChange={e => upd(i, { url: e.target.value })} placeholder="https://example.org/…" style={{ marginTop: 6 }} />
            </div>
          ))}
          <button className="btn" onClick={() => setRows(rs => [...rs, { source_type: 'news', title: '', body: '', url: 'https://example.org/', days_ago: 0, on: true }])}>+ Add item</button>

          <div className="card card-pad" style={{ marginTop: 12 }}>
            <div className="field"><label>Custom instructions appended to the Scout prompt</label>
              <textarea rows={4} value={instructions} onChange={e => setInstructions(e.target.value)} placeholder="e.g. only post-approval loan servicing qualifies as a signal" /></div>
            <div className="row wrap" style={{ marginTop: 8 }}>
              {remit && <button className="btn" onClick={() => setInstructions(remit)}>Append Maya's remit</button>}
              <button className="btn" onClick={() => setInstructions('')}>Restore original prompt</button>
              <button className="btn primary" style={{ marginLeft: 'auto' }} disabled={busy || !rows.some(r => r.on)} onClick={run}>{busy ? <Spinner /> : '▶'} Run Signal Scout</button>
            </div>
            {mode === 'replay' && <div className="tiny muted" style={{ marginTop: 8 }}>Replay answers come from labelled fixtures for the demo items (and the remit variant). Edited or new items need Live mode.</div>}
          </div>
        </div>

        <div>
          {!last && <div className="card empty">Run Signal Scout to see the verdict.</div>}
          {runs.length > 1 && (
            <div className="card card-pad" style={{ marginBottom: 12 }}>
              <b className="small">Runs</b>
              {runs.map((x, i) => (
                <div key={i} className="row small" style={{ padding: '4px 0' }}>
                  <span className={`verdict-badge ${x.r.roll_up.colour}`} style={{ padding: '2px 8px', fontSize: 11 }}>{COLOUR_LABEL[x.r.roll_up.colour]}</span>
                  <span className="grow">{x.label}</span><span className="muted tiny">{x.r.mode === 'replay' ? 'FIXTURE' : x.r.model}</span>
                </div>
              ))}
            </div>
          )}
          {last && (
            <div className="card card-pad">
              <div className="row">
                <span className={`verdict-badge ${last.roll_up.colour}`}>{last.account.name}: {COLOUR_LABEL[last.roll_up.colour]} · {last.roll_up.score.toFixed(2)}</span>
                {last.roll_up.frozen && <span className="chip red">anti-signal cap</span>}
                {last.account.override_anti_signal && <span className="chip yellow">override</span>}
                <span className="chip outline" style={{ marginLeft: 'auto' }}>{last.account.account_state} · red ≥ {last.roll_up.thresholds.red.toFixed(2)}</span>
              </div>
              <p style={{ lineHeight: 1.5 }}>{last.roll_up.narrative}</p>
              {last.items.map(it => {
                const x = it.assessment
                const v = it.verdict
                return (
                  <div key={it.event.id} className="oitem" style={{ marginBottom: 10 }}>
                    <div className="row">
                      <SourceIcon type={it.event.source_type} size={24} />
                      <b className="small grow">{it.input.title}</b>
                      {v?.colour ? <span className={`chip ${v.colour}`}>{x?.category} · {v.colour}{x?.category === 'signal' ? ` ${v.score.toFixed(2)}` : ''}</span>
                        : <span className="chip red">{it.error ? 'failed' : v?.effective}</span>}
                    </div>
                    {it.error && <div className="err">{it.error}</div>}
                    {x && (
                      <>
                        {x.category === 'signal' && x.dimensions && (
                          <div className="row" style={{ gap: 6 }}>
                            {DIMS.map(d => <div key={d} style={{ width: 62 }}><DimTile dim={d} value={x.dimensions![d]} /></div>)}
                          </div>
                        )}
                        <div className="quote">“{x.evidence_quote}”</div>
                        <div className="tiny muted">Source: {SOURCE_TYPE_LABEL[it.event.source_type] ?? it.event.source_type} · <span className="mono">{it.event.url}</span> · {fmtDate(it.event.published_utc)} · {it.event.trusted ? 'trusted' : 'untrusted'}</div>
                        <div className="small">{x.rationale}</div>
                        {x.anti_signal_note && <div className="small" style={{ color: 'var(--red)' }}>⛔ {x.anti_signal_note}</div>}
                        {x.missing && x.category === 'signal' && <div className="tiny muted">Missing: {x.missing}</div>}
                        {v && v.gates.length > 0 && <div className="gates">{v.gates.map((g, k) => <div key={k} className="gate">{g}</div>)}</div>}
                        {it.issues && it.issues.length > 0 && <div className="err">{it.issues.join('; ')}</div>}
                      </>
                    )}
                  </div>
                )
              })}
              <div className="tiny muted">{last.mode === 'replay' ? 'FIXTURE assessments' : `Live: ${last.model}`} · {last.prompt_version} · as of {fmtDate(last.as_of)}</div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
