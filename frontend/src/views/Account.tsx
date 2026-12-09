import { useEffect, useState } from 'react'
import { api, COLOUR_LABEL, fmtDate, fmtDateTime, fmtDay, initials, SOURCE_TYPE_LABEL, USE_CASE_LABEL, type AccountView, type Item } from '../api'
import { ConfidenceTile, DIMS, DimTile, dimName, Dot, ScoreTile, SourceIcon, Spinner, useApp } from '../ui'

const CAT_LABEL: Record<string, string> = { signal: 'Signal', context: 'Intel', anti_signal: 'Anti-signal', noise: 'Noise' }

function Feedback({ item, onDone }: { item: Item; onDone: () => void }) {
  const { owner, toast } = useApp()
  const [verdict, setVerdict] = useState<'useful' | 'dismissed' | null>(null)
  const [reason, setReason] = useState('')
  const [outcome, setOutcome] = useState('unknown')
  const submit = async () => {
    try {
      await api.feedback({ assessment_id: item.assessment_id, reviewer: owner ?? 'AE', verdict: verdict!, reason, outcome })
      toast(verdict === 'dismissed' ? 'Dismissed: item closed for you and the account re-rolled. Scout rules unchanged.' : 'Thanks: kept as a reviewed case for future comparisons.')
      setVerdict(null); setReason(''); onDone()
    } catch (e) { toast(`⚠ ${(e as Error).message}`) }
  }
  return (
    <div style={{ marginTop: 14 }}>
      <div className="row">
        <span className="small muted">Was this useful?</span>
        <button className="btn" onClick={() => setVerdict('useful')}>👍 Useful</button>
        <button className="btn" onClick={() => setVerdict('dismissed')}>✕ Dismiss</button>
      </div>
      {verdict && (
        <div className="row wrap" style={{ marginTop: 8 }}>
          <input className="grow" style={{ border: '1px solid var(--line)', borderRadius: 7, padding: '6px 9px', minWidth: 240 }}
            placeholder={`Reason (required), e.g. ${verdict === 'useful' ? '"booked a discovery call"' : '"remit is app-only, not onboarding"'}`}
            value={reason} onChange={e => setReason(e.target.value)} autoFocus />
          {verdict === 'useful' && (
            <select value={outcome} onChange={e => setOutcome(e.target.value)} style={{ border: '1px solid var(--line)', borderRadius: 7, padding: 6 }}>
              <option value="unknown">Outcome: unknown</option><option value="meeting">Meeting</option>
              <option value="opportunity">Opportunity</option><option value="lost">Lost</option>
            </select>
          )}
          <button className="btn primary" disabled={!reason.trim()} onClick={submit}>Save {verdict === 'useful' ? 'feedback' : 'dismissal'}</button>
          <button className="btn ghost" onClick={() => setVerdict(null)}>Cancel</button>
          <div className="tiny muted" style={{ width: '100%' }}>Feedback is stored as a reviewed case and shown to Scout as an illustrative comparison. It never silently changes scoring rules.</div>
        </div>
      )}
    </div>
  )
}

function MainSignal({ item, v, onChanged }: { item: Item; v: AccountView; onChanged: () => void }) {
  const { openEvidence, ask } = useApp()
  const [sel, setSel] = useState<string>('score')
  const isSignal = item.category === 'signal'
  const prim = item.source_list?.find(s => s.primary)
  const explain: Record<string, string> = {
    score: `Weighted score = ${DIMS.map(d => `${(v.config.weights[d] * 100).toFixed(0)}% × ${dimName(d).toLowerCase()} ${item.dimensions[d]}`).join(' + ')} = ${item.score.toFixed(2)}. ` +
      `For a ${v.account.account_state} account (${v.config.sensitivity} sensitivity) red needs ≥ ${v.config.account_threshold.red.toFixed(2)} and yellow ≥ ${v.config.account_threshold.yellow.toFixed(2)}.`,
    confidence: `Signal Scout is ${Math.round(item.confidence * 100)}% confident in this classification. Below ${v.config.confidence_gate.toFixed(2)} an item is downgraded one level.`,
    change: 'Change: 0 business-as-usual → 3 a clear, dated inflection (new leader, tender, mandate).',
    fit: 'Fit: 0 unrelated → 3 directly addresses a process Creatio automates (CRM, onboarding, servicing, lending, workflow).',
    timing: 'Timing: 0 no window → 3 a deadline or mandate is already dated.',
    access: 'Access: 0 anonymous → 3 a named persona with authority is attached.',
  }
  return (
    <div className="insights">
      {isSignal && (
        <div className="tiles">
          {DIMS.map(d => <DimTile key={d} dim={d} value={item.dimensions[d]} selected={sel === d} onClick={() => setSel(d)} />)}
          <ScoreTile score={item.score} colour={item.colour} selected={sel === 'score'} onClick={() => setSel('score')} />
          <ConfidenceTile value={item.confidence} gate={v.config.confidence_gate} selected={sel === 'confidence'} onClick={() => setSel('confidence')} />
        </div>
      )}
      {isSignal && <div className="note" style={{ marginBottom: 14 }}>{explain[sel]}</div>}

      <div className="row" style={{ marginBottom: 10 }}>
        <h2 style={{ fontSize: 18, fontWeight: 500 }}>{item.event}</h2>
        <span className={`chip ${item.category === 'anti_signal' ? 'red' : item.colour}`}>{CAT_LABEL[item.category]}{isSignal ? ` · ${COLOUR_LABEL[item.colour]}` : ''}</span>
        {item.signal_type_label && <span className="chip outline">{item.signal_type_label}</span>}
        <span className="chip outline">{item.topic_label}</span>
        {item.mode === 'replay' && <span className="chip dark" title="Prewritten assessment (Replay mode)">FIXTURE</span>}
      </div>

      <div className="signal-block">
        <div style={{ paddingLeft: 0 }}>
          <div className={`tile ${isSignal ? `score-${item.colour}` : item.category === 'anti_signal' ? 's0' : 's2'}`}>
            <span className="L">{isSignal ? item.score.toFixed(1) : item.category === 'anti_signal' ? '⛔' : 'i'}</span>
            <span className="lbl">{isSignal ? 'score' : CAT_LABEL[item.category]}</span>
          </div>
          {item.days_left !== null && (
            <div style={{ marginTop: 12, textAlign: 'center' }}>
              <div style={{ fontSize: 22, fontWeight: 600, color: item.days_left <= 7 ? 'var(--red)' : 'var(--ink)' }}>{item.days_left}</div>
              <div className="tiny muted">days to deadline<br />{fmtDate(item.deadline)}</div>
            </div>
          )}
        </div>
        <div className="why">
          <p>{item.english_summary}</p>
          <h4>Verbatim evidence ({item.language?.toUpperCase()})</h4>
          <div className="quote">“{item.evidence_quote}”</div>
          <div className="row small" style={{ marginTop: 8, alignItems: 'flex-start' }}>
            {prim && <SourceIcon type={prim.source_type} size={22} />}
            <div className="grow">
              <div className="muted">{SOURCE_TYPE_LABEL[item.source_type]} · {item.publisher} · {fmtDate(item.published_utc)}</div>
              <button className="link-btn small" onClick={() => openEvidence(item.event_id)}>Open source ↗</button>
            </div>
          </div>
          <h4>Why this score?</h4>
          <p>{item.rationale}</p>
          {item.gates?.length > 0 && <div className="gates">{item.gates.map((g, i) => <div key={i} className="gate">{g}</div>)}</div>}
          {item.anti_signal_note && <><h4>Suppression</h4><p>{item.anti_signal_note}</p></>}
        </div>
        <div className="next">
          <h3>{item.category === 'anti_signal' ? 'Hold outreach on this account.' : item.colour === 'red' ? 'Act within 48 hours.' : item.colour === 'yellow' ? 'Plan for this week.' : 'Keep for the account narrative.'}</h3>
          <div className="step">
            <span className="link-btn">Where to start</span>
            <p>{item.suggested_angle}</p>
          </div>
          <div className="step">
            <span className="link-btn">Buyer persona and use case</span>
            <p>{item.persona ?? 'Unknown persona'} · {USE_CASE_LABEL[item.use_case] ?? item.use_case}</p>
          </div>
          {item.needs_human_read && (
            <div className="step"><span className="link-btn" style={{ color: 'var(--red)' }}>Needs a human read</span><p>{item.human_read_reason}</p></div>
          )}
          <div className="step"><span className="link-btn">What is missing</span><p>{item.missing}</p></div>
          <div className="step">
            <span className="link-btn">Before contacting anyone</span>
            <p>Check existing CRM activity (last contact {fmtDate(v.account.last_contact)}{v.account.open_opportunity ? ', open opportunity' : ''}). Signal Scout never contacts prospects.</p>
          </div>
          <button className="btn" onClick={() => ask(`Explain why ${v.account.name} is ${v.account.current_status} and where each fact came from.`)}>✦ Ask Signal Scout</button>
        </div>
      </div>
      <Feedback item={item} onDone={onChanged} />
    </div>
  )
}

function OtherItem({ it, onSelect, active }: { it: Item; onSelect: () => void; active: boolean }) {
  return (
    <div className={`oitem ${it.category === 'anti_signal' ? 'anti' : it.category === 'context' ? 'ctx' : ''}`} style={active ? { borderColor: 'var(--link)' } : undefined}>
      <div className="row">
        <SourceIcon type={it.source_type} size={24} />
        <b className="grow small">{it.event}</b>
        <span className={`chip ${it.category === 'anti_signal' ? 'red' : it.colour}`}>{CAT_LABEL[it.category]}{it.category === 'signal' ? ` ${it.score.toFixed(2)}` : ''}</span>
      </div>
      <div className="small">{it.english_summary}</div>
      <div className="row tiny muted"><span className="grow">{it.publisher} · {fmtDate(it.published_utc)}{it.duplicate_count ? ` · +${it.duplicate_count} source` : ''}</span>
        {!active && <button className="link-btn tiny" onClick={onSelect}>View details</button>}</div>
    </div>
  )
}

export default function AccountPage({ id }: { id: string }) {
  const { refreshKey, go, openEvidence, toast, owner, refresh } = useApp()
  const [v, setV] = useState<AccountView | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [tab, setTab] = useState<'insights' | 'sources' | 'history' | 'audit'>('insights')
  const [selId, setSelId] = useState<string | null>(null)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    setErr(null)
    api.account(id).then(r => { setV(r); setSelId(s => (s && r.items.some(i => i.id === s) ? s : r.driving_item_id ?? r.items[0]?.id ?? null)) })
      .catch(e => setErr((e as Error).message))
  }, [id, refreshKey, tick])

  if (err) return <div className="page"><div className="err">{err}</div></div>
  if (!v) return <div className="empty"><Spinner /></div>
  const a = v.account
  const item = v.items.find(i => i.id === selId) ?? null
  const reload = () => { setTick(t => t + 1); refresh() }
  const anti = v.items.some(i => i.category === 'anti_signal')

  const toggleOverride = async () => {
    const reason = prompt(a.override_anti_signal ? 'Reason for restoring the anti-signal cap:' : 'Reason for overriding the anti-signal cap (required):')
    if (!reason?.trim()) return
    try {
      await api.override(a.id, { override: !a.override_anti_signal, reviewer: owner ?? 'AE', reason })
      toast(a.override_anti_signal ? 'Anti-signal cap restored.' : 'Anti-signal cap lifted by a human override (logged).')
      reload()
    } catch (e) { toast(`⚠ ${(e as Error).message}`) }
  }

  const trail = v.card.trail
  return (
    <div style={{ padding: 12 }}>
      <div className="card">
        <div className="acc-head">
          <div className="acc-title">
            <button className="back" onClick={() => go('home')} title="Back to buckets">←</button>
            <h1>{a.id} / {a.name}</h1>
            <span className={`verdict-badge ${a.current_status}`}>{COLOUR_LABEL[a.current_status]} · {(a.current_score ?? 0).toFixed(2)}</span>
            {a.frozen && <span className="chip red">anti-signal cap</span>}
            {a.override_anti_signal && <span className="chip yellow">human override</span>}
            {a.stale && <span className="chip yellow">stale: feed failed</span>}
          </div>
          <div className="acc-sub">
            <span>🏷 {a.country} · {a.owner}</span>
            <span>Account state: <b>{a.account_state}</b> (red ≥ {v.config.account_threshold.red.toFixed(2)}, yellow ≥ {v.config.account_threshold.yellow.toFixed(2)})</span>
            <span>Scout config: {v.config.owner} v{v.config.version}</span>
          </div>
          <div className="chevrons" title="Bucket per scanned day">
            {trail.length === 0 && <div className="chev pending">Not scanned yet</div>}
            {trail.map(t => (
              <div key={t.as_of} className={`chev ${t.colour}`}>
                {fmtDay(t.as_of)}<span className="s">{COLOUR_LABEL[t.colour]}{t.score ? ` ${t.score.toFixed(2)}` : ''}{t.stale ? ' · stale' : ''}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="acc-grid" style={{ padding: '12px 0 0' }}>
        <div className="info-col">
          <div className="card">
            <h3>Verdict</h3>
            <p style={{ margin: 0, lineHeight: 1.5, fontSize: 13 }}>{a.status_reason}</p>
            <div className="kv" style={{ marginTop: 12 }}>
              <div><div className="k">Since</div><div className="v">{fmtDay(a.status_since)}</div></div>
              <div><div className="k">Last scan</div><div className="v">{fmtDay(a.last_scan_utc)}</div></div>
              <div><div className="k">Active items</div><div className="v">{v.items.length}</div></div>
              <div><div className="k">Coverage</div><div className="v">{a.coverage_state}</div></div>
            </div>
            {(anti || a.override_anti_signal) && (
              <button className="btn" style={{ marginTop: 12, width: '100%' }} onClick={toggleOverride}>
                {a.override_anti_signal ? 'Restore anti-signal cap' : 'Override anti-signal cap…'}
              </button>
            )}
          </div>
          <div className="card">
            <h3>Account info</h3>
            <div className="row" style={{ gap: 12, alignItems: 'flex-start' }}>
              <span className="big-avatar">{initials(a.name)}</span>
              <div>
                <div style={{ fontSize: 15 }}>{a.name}</div>
                <div className="small muted">{a.aliases.slice(1).join(' · ')}</div>
                <div className="small muted">{a.country} · €{a.assets_eur_bn ?? '—'}bn assets</div>
              </div>
            </div>
            <div className="kv" style={{ marginTop: 12 }}>
              <div><div className="k">Last CRM contact</div><div className="v">{fmtDate(a.last_contact)}</div></div>
              <div><div className="k">Open opportunity</div><div className="v">{a.open_opportunity ? 'Yes' : 'No'}</div></div>
              <div><div className="k">Owner</div><div className="v">{a.owner}</div></div>
              <div><div className="k">Alerts sent</div><div className="v">{v.alerts.filter(x => x.kind === 'alert').length}</div></div>
            </div>
          </div>
          {v.items.length > 0 && (
            <div className="card">
              <h3>Sources behind this account</h3>
              <div className="src-list">
                {v.items.flatMap(i => i.source_list ?? []).map(s => (
                  <div key={s.event_id} className="src" style={{ cursor: 'pointer' }} onClick={() => openEvidence(s.event_id)}>
                    <SourceIcon type={s.source_type} />
                    <div className="grow"><div className="small"><b>{SOURCE_TYPE_LABEL[s.source_type]}</b></div><div className="tiny muted">{s.publisher} · {fmtDate(s.published_utc)}</div></div>
                    {!s.trusted && <span className="chip yellow">untrusted</span>}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="card" style={{ minWidth: 0 }}>
          <div className="tabs">
            {(['insights', 'sources', 'history', 'audit'] as const).map(t => (
              <button key={t} className={`tab${tab === t ? ' active' : ''}`} onClick={() => setTab(t)}>
                {{ insights: 'Signal insights', sources: 'Sources', history: 'History', audit: 'Audit' }[t]}
              </button>
            ))}
          </div>

          {tab === 'insights' && (
            <>
              {item ? <MainSignal key={item.id} item={item} v={v} onChanged={reload} /> : (
                <div className="insights">
                  <h2 style={{ fontSize: 18, fontWeight: 500 }}>No active signal</h2>
                  <p className="muted">{a.status_reason}</p>
                </div>
              )}
              {v.items.length > 1 && (
                <div style={{ padding: '0 18px 18px' }}>
                  <div className="section-title" style={{ marginTop: 6 }}>Other items on this account</div>
                  <div className="other-items">
                    {v.items.filter(i => i.id !== item?.id).map(i => <OtherItem key={i.id} it={i} active={false} onSelect={() => setSelId(i.id)} />)}
                  </div>
                </div>
              )}
              {v.closed_items.length > 0 && (
                <div style={{ padding: '0 18px 18px' }}>
                  <div className="section-title" style={{ marginTop: 6 }}>Closed or superseded</div>
                  <table className="tbl"><tbody>
                    {v.closed_items.map(c => (
                      <tr key={c.id}><td style={{ width: 110 }}><span className="chip">{c.state}</span></td><td><b>{c.event}</b><div className="muted small">{c.closed_reason}</div></td>
                        <td style={{ width: 110 }} className="small muted">{fmtDay(c.closed_utc)}</td>
                        <td style={{ width: 90 }}><button className="link-btn small" onClick={() => openEvidence(c.event_id)}>Source ↗</button></td></tr>
                    ))}
                  </tbody></table>
                </div>
              )}
            </>
          )}

          {tab === 'sources' && (
            <div style={{ padding: 18 }}>
              {v.items.length === 0 && <div className="empty">No active items.</div>}
              {v.items.map(i => (
                <div key={i.id} style={{ marginBottom: 18 }}>
                  <div className="row" style={{ marginBottom: 8 }}><b>{i.event}</b><span className="chip outline">{i.topic_label}</span>
                    {(i.source_list?.length ?? 0) > 1 && <span className="chip blue">{i.source_list!.length} sources: primary first, then corroborating or earlier linked items</span>}</div>
                  <div className="src-list">
                    {i.source_list?.map(s => (
                      <div key={s.event_id} className="src">
                        <SourceIcon type={s.source_type} />
                        <div className="grow">
                          <div><b>{s.title}</b> {s.primary ? <span className="chip green">primary</span> : <span className="chip">earlier / corroborating</span>}</div>
                          <div className="tiny muted">{s.publisher} · {SOURCE_TYPE_LABEL[s.source_type]} · {s.language.toUpperCase()} · published {fmtDateTime(s.published_utc)}</div>
                          <div className="tiny mono muted" style={{ wordBreak: 'break-all' }}>{s.url}</div>
                        </div>
                        <span className={`chip ${s.trusted ? 'green' : 'yellow'}`}>{s.trusted ? 'trusted' : 'untrusted'}</span>
                        <button className="btn" onClick={() => openEvidence(s.event_id)}>View</button>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === 'history' && (
            <div style={{ padding: 18 }}>
              <table className="tbl">
                <thead><tr><th>When</th><th>Change</th><th>Reason</th></tr></thead>
                <tbody>
                  {v.history.map(h => (
                    <tr key={h.id}><td style={{ whiteSpace: 'nowrap' }}>{fmtDay(h.at_utc)}</td>
                      <td style={{ whiteSpace: 'nowrap' }}><Dot c={h.old_colour} /> → <Dot c={h.new_colour} /> {h.new_colour}</td><td>{h.reason}</td></tr>
                  ))}
                </tbody>
              </table>
              {v.alerts.length > 0 && <>
                <div className="section-title">Emails about this account</div>
                {v.alerts.map(x => <div key={x.id} className="small" style={{ padding: '4px 0' }}>{fmtDay(x.created_utc)} · {x.subject}</div>)}
              </>}
            </div>
          )}

          {tab === 'audit' && (
            <div style={{ padding: 18, overflowX: 'auto' }}>
              <div className="note" style={{ marginBottom: 10 }}>Every assessment is kept, including noise, quarantined and superseded ones. Comparable reviewed cases are shown to Scout as illustrations only.</div>
              <table className="tbl">
                <thead><tr><th>When</th><th>Item</th><th>Category</th><th>Result</th><th>Guards / gates</th><th>Model</th><th>Feedback</th></tr></thead>
                <tbody>
                  {v.assessments.map(x => (
                    <tr key={x.id}>
                      <td style={{ whiteSpace: 'nowrap' }}>{fmtDay(x.created_utc)}</td>
                      <td><button className="link-btn" onClick={() => openEvidence(x.event_id)}>{x.title}</button>
                        <div className="tiny muted">{SOURCE_TYPE_LABEL[x.source_type]} · {x.extraction?.english_summary}</div>
                        {x.evidence_refs?.length > 0 && <div className="tiny muted">Compared with: {x.evidence_refs.map(r => `${r.account_name} (${r.verdict}: ${r.reason})`).join('; ')}</div>}</td>
                      <td>{x.category ?? '—'}<div className="tiny muted">{x.signal_type}</div></td>
                      <td>{x.colour ? <span className={`chip ${x.colour}`}>{x.colour} {x.score?.toFixed(2)}</span> : <span className="chip red">{x.validation}</span>}
                        {x.superseded_by && <div className="tiny muted">superseded</div>}</td>
                      <td className="small">{[...x.policy_reasons, ...x.gates].join(' · ')}</td>
                      <td className="tiny">{x.mode === 'replay' || x.mode === 'seed' ? 'FIXTURE' : x.model}<div className="muted">{x.prompt_version}</div></td>
                      <td className="small">{x.feedback.map(f => `${f.verdict} by ${f.reviewer}: ${f.reason}`).join('; ') || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
