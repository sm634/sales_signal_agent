import { useEffect, useRef, useState } from 'react'
import { api, fmtDateTime, type Preview, type ScoutConfig, type ScoutConfigView } from '../api'
import { Dot, Spinner, useApp } from '../ui'
import { DIMS, dimName } from '../ui'

function Stack({ c, total }: { c: Record<string, number>; total: number }) {
  const w = (n: number) => `${(100 * n) / Math.max(1, total)}%`
  return (
    <div className="stack">
      <div className="r" style={{ width: w(c.red ?? 0) }}>{c.red || ''}</div>
      <div className="y" style={{ width: w(c.yellow ?? 0) }}>{c.yellow || ''}</div>
      <div className="g" style={{ width: w(c.green ?? 0) }}>{c.green || ''}</div>
    </div>
  )
}

function TagEditor({ values, onChange, placeholder }: { values: string[]; onChange: (v: string[]) => void; placeholder: string }) {
  const [t, setT] = useState('')
  return (
    <div className="tags-edit">
      {values.map(v => <span key={v} className="chip outline">{v}<button onClick={() => onChange(values.filter(x => x !== v))} title="Remove">×</button></span>)}
      <input value={t} placeholder={placeholder} onChange={e => setT(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter' && t.trim()) { onChange([...values, t.trim()]); setT('') } }}
        style={{ border: '1px dashed var(--line)', borderRadius: 99, padding: '2px 10px', fontSize: 12, width: 170 }} />
    </div>
  )
}

const SHIFT: Record<string, number> = { conservative: 0.2, standard: 0, aggressive: -0.2 }

export default function Scout() {
  const { app, owner, refreshKey, refresh, toast, openAccount } = useApp()
  const who = owner ?? app?.owners[0]?.name ?? null
  const [view, setView] = useState<ScoutConfigView | null>(null)
  const [draft, setDraft] = useState<ScoutConfig | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [previewErr, setPreviewErr] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [prompt, setPrompt] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => {
    if (!who) return
    api.scoutConfig(who).then(v => { setView(v); setDraft(structuredClone(v.config)); setPrompt(null) })
  }, [who, refreshKey])

  useEffect(() => {
    if (!draft || !who) return
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => {
      api.scoutPreview(who, draft).then(p => { setPreview(p); setPreviewErr(null) }).catch(e => setPreviewErr((e as Error).message))
      if (prompt !== null) api.scoutPrompt(draft).then(r => setPrompt(r.prompt)).catch(() => {})
    }, 350)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft, who])

  if (!view || !draft) return <div className="empty"><Spinner /></div>
  const set = (patch: Partial<ScoutConfig>) => setDraft({ ...draft, ...patch })
  const dirty = JSON.stringify(draft) !== JSON.stringify(view.config)
  const wsum = DIMS.reduce((s, d) => s + draft.weights[d], 0) || 1
  const total = preview ? (preview.before.red ?? 0) + (preview.before.yellow ?? 0) + (preview.before.green ?? 0) : 0

  const save = async () => {
    setSaving(true)
    try {
      const r = await api.scoutSave(who!, draft, note)
      toast(`Saved v${r.version}. ${r.changes.length} account${r.changes.length === 1 ? '' : 's'} moved bucket. Rules re-applied to stored assessments (no new model calls).`)
      setNote(''); refresh()
    } catch (e) { toast(`⚠ ${(e as Error).message}`) } finally { setSaving(false) }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Signal Scout · {who}</h1>
          <div className="sub">Tune what counts as a signal for you. Scout scores four dimensions per item; your weights, thresholds and gates turn
            that into a colour. Changes preview instantly against your accounts and only apply when you save.</div>
        </div>
        <div className="right">
          <span className="chip outline">v{view.version} · {view.prompt_version}</span>
        </div>
      </div>
      {!owner && <div className="note" style={{ marginBottom: 12 }}>No AE selected in the top bar, so you're editing <b>{who}</b>'s configuration.</div>}

      <div className="tune-grid">
        <div>
          <div className="card tune-sec">
            <h3>Sensitivity</h3>
            <div className="desc">Shifts every threshold by ±0.20. Conservative means fewer, stronger alerts.</div>
            <div className="seg">
              {(['conservative', 'standard', 'aggressive'] as const).map(s => (
                <button key={s} className={draft.sensitivity === s ? 'on' : ''} onClick={() => set({ sensitivity: s })}>{s}</button>
              ))}
            </div>
          </div>

          <div className="card tune-sec">
            <h3>Dimension weights</h3>
            <div className="desc">Score = Σ weight × dimension (each 0–3). Weights are normalised to 100%.</div>
            {DIMS.map(d => (
              <div key={d} className="slider-row">
                <span>{dimName(d)}</span>
                <input type="range" min={0} max={100} step={5} value={Math.round(draft.weights[d] * 100)}
                  onChange={e => set({ weights: { ...draft.weights, [d]: Number(e.target.value) / 100 } })} />
                <b>{Math.round((100 * draft.weights[d]) / wsum)}%</b>
              </div>
            ))}
          </div>

          <div className="card tune-sec">
            <h3>Thresholds by account state</h3>
            <div className="desc">Active = open opportunity (lower bar). Dormant = no contact for over {draft.dormant_after_days} days (higher bar).
              Effective values include the sensitivity shift ({SHIFT[draft.sensitivity] >= 0 ? '+' : ''}{SHIFT[draft.sensitivity].toFixed(2)}).</div>
            <table className="tbl th-table">
              <thead><tr><th>State</th><th>Red ≥</th><th>Yellow ≥</th><th>Effective</th></tr></thead>
              <tbody>
                {(['active', 'standard', 'dormant'] as const).map(s => (
                  <tr key={s}>
                    <td>{s}</td>
                    {(['red', 'yellow'] as const).map(k => (
                      <td key={k}><input type="number" step={0.05} min={0} max={3} value={draft.thresholds[s][k]}
                        onChange={e => set({ thresholds: { ...draft.thresholds, [s]: { ...draft.thresholds[s], [k]: Number(e.target.value) } } })} /></td>
                    ))}
                    <td className="small muted">red {Math.min(3, draft.thresholds[s].red + SHIFT[draft.sensitivity]).toFixed(2)} · yellow {Math.max(0, draft.thresholds[s].yellow + SHIFT[draft.sensitivity]).toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="card tune-sec">
            <h3>Gates</h3>
            <div className="desc">Applied after scoring, in Python, so the model can't argue its way past them.</div>
            <div className="slider-row">
              <span>Confidence gate</span>
              <input type="range" min={0} max={1} step={0.05} value={draft.confidence_gate} onChange={e => set({ confidence_gate: Number(e.target.value) })} />
              <b>{draft.confidence_gate.toFixed(2)}</b>
            </div>
            <div className="toggle-list" style={{ marginTop: 10 }}>
              <label className="toggle"><input type="checkbox" checked={draft.anti_signal_cap} onChange={e => set({ anti_signal_cap: e.target.checked })} />Anti-signal caps account at yellow</label>
              <label className="toggle"><input type="checkbox" checked={draft.untrusted_source_cap} onChange={e => set({ untrusted_source_cap: e.target.checked })} />Single untrusted source caps at yellow</label>
              <label className="toggle">Max red per account <input type="number" min={1} max={5} value={draft.volume_cap} style={{ width: 54, marginLeft: 'auto', border: '1px solid var(--line)', borderRadius: 6, padding: 3 }} onChange={e => set({ volume_cap: Number(e.target.value) })} /></label>
              <label className="toggle">Decay one level after (days) <input type="number" min={1} max={120} value={draft.decay_days} style={{ width: 54, marginLeft: 'auto', border: '1px solid var(--line)', borderRadius: 6, padding: 3 }} onChange={e => set({ decay_days: Number(e.target.value) })} /></label>
              <label className="toggle">Becomes intel after (days) <input type="number" min={1} max={365} value={draft.context_after_days} style={{ width: 54, marginLeft: 'auto', border: '1px solid var(--line)', borderRadius: 6, padding: 3 }} onChange={e => set({ context_after_days: Number(e.target.value) })} /></label>
              <label className="toggle">Dormant after (days) <input type="number" min={30} max={730} value={draft.dormant_after_days} style={{ width: 54, marginLeft: 'auto', border: '1px solid var(--line)', borderRadius: 6, padding: 3 }} onChange={e => set({ dormant_after_days: Number(e.target.value) })} /></label>
            </div>
          </div>

          <div className="card tune-sec">
            <h3>Signal types I care about</h3>
            <div className="desc">A switched-off type is kept as intel (green), never discarded.</div>
            <div className="toggle-list">
              {Object.entries(view.signal_types).map(([k, label]) => (
                <label key={k} className="toggle">
                  <input type="checkbox" checked={draft.enabled_signal_types.includes(k)}
                    onChange={e => set({ enabled_signal_types: e.target.checked ? [...draft.enabled_signal_types, k] : draft.enabled_signal_types.filter(x => x !== k) })} />
                  {label}
                </label>
              ))}
            </div>
          </div>

          <div className="card tune-sec">
            <h3>Personas and use cases</h3>
            <div className="desc">Sent to Scout in the prompt to judge fit and access (affects Live assessments).</div>
            <div className="field" style={{ marginBottom: 10 }}><label>Target personas</label>
              <TagEditor values={draft.personas} onChange={v => set({ personas: v })} placeholder="+ add persona, Enter" /></div>
            <div className="field"><label>Use cases</label>
              <TagEditor values={draft.use_cases} onChange={v => set({ use_cases: v })} placeholder="+ add use case, Enter" /></div>
          </div>

          <div className="card tune-sec">
            <h3>My instructions to Signal Scout</h3>
            <div className="desc">Appended to the Scout prompt for your accounts. Example: "Only post-approval loan servicing qualifies as a signal."
              Instructions change Live assessments; Replay fixtures ignore them (try them in Scout Lab).</div>
            <div className="field"><textarea rows={4} value={draft.custom_instructions} onChange={e => set({ custom_instructions: e.target.value })}
              placeholder="Plain-language guidance for Scout. Evidence and suppression rules always apply." /></div>
            <div className="row" style={{ marginTop: 10 }}>
              <button className="btn" onClick={() => (prompt === null ? api.scoutPrompt(draft).then(r => setPrompt(r.prompt)) : setPrompt(null))}>
                {prompt === null ? 'Show the full Scout prompt' : 'Hide prompt'}
              </button>
            </div>
            {prompt !== null && <div className="prompt-box" style={{ marginTop: 10 }}>{prompt}</div>}
          </div>
        </div>

        <div className="sticky">
          <div className="card impact">
            <b>Impact on {who}'s accounts</b>
            <div className="tiny muted">Re-applies your rules to stored assessments. No model calls.</div>
            {previewErr && <div className="err" style={{ marginTop: 8 }}>{previewErr}</div>}
            {preview && (
              <>
                <div className="bars">
                  <div className="bar-row"><span>Now</span><Stack c={preview.before} total={total} /></div>
                  <div className="bar-row"><span>Draft</span><Stack c={preview.after} total={total} /></div>
                </div>
                {preview.changes.length === 0
                  ? <div className="small muted">No bucket changes.</div>
                  : preview.changes.map(c => (
                    <div key={c.account_id} className="row small" style={{ padding: '5px 0', borderTop: '1px solid var(--line)', cursor: 'pointer' }} onClick={() => openAccount(c.account_id)}>
                      <span className="grow">{c.name}</span>
                      <Dot c={c.before} /><span className="arrow">→</span><Dot c={c.after} />
                      <span className="tiny muted">{c.score_after.toFixed(2)}</span>
                    </div>
                  ))}
              </>
            )}
            <div className="field" style={{ marginTop: 12 }}>
              <input placeholder="Note for this version (e.g. fewer interruptions in Q1)" value={note} onChange={e => setNote(e.target.value)} />
            </div>
            <div className="row" style={{ marginTop: 8 }}>
              <button className="btn primary" disabled={!dirty || saving} onClick={save}>{saving ? <Spinner /> : null} Save as v{view.version + 1}</button>
              <button className="btn" disabled={!dirty} onClick={() => setDraft(structuredClone(view.config))}>Discard</button>
              <button className="btn ghost" onClick={() => setDraft(structuredClone(view.defaults))}>Defaults</button>
            </div>
          </div>
          <div className="card impact" style={{ marginTop: 12 }}>
            <b>Version history</b>
            {view.history.length === 0 && <div className="small muted" style={{ marginTop: 6 }}>Using defaults (v0).</div>}
            {view.history.map(h => (
              <div key={h.version} className="small" style={{ padding: '6px 0', borderTop: '1px solid var(--line)' }}>
                <b>v{h.version}</b> · {h.note} <div className="tiny muted">{fmtDateTime(h.created_utc)}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
