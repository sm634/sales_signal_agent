import { useEffect, useState } from 'react'
import { api, fmtDateTime } from '../api'
import { Spinner, useApp } from '../ui'

type R = Record<string, unknown>
const s = (v: unknown) => (v === null || v === undefined ? '—' : typeof v === 'object' ? JSON.stringify(v) : String(v))

export default function Audit() {
  const { refreshKey, openEvidence, openAccount } = useApp()
  const [d, setD] = useState<Record<string, R[]> | null>(null)
  const [tab, setTab] = useState('review')
  useEffect(() => { api.audit().then(setD) }, [refreshKey])
  if (!d) return <div className="empty"><Spinner /></div>

  const tabs: Record<string, string> = { review: 'Review queue', assessments: 'Assessments', history: 'Bucket history', runs: 'Runs & coverage', feedback: 'Feedback', configs: 'Tuning versions', rejected_rows: 'Rejected CRM rows' }
  return (
    <div className="page">
      <div className="page-head"><div><h1>Audit & review</h1><div className="sub">Everything Signal Scout did, kept for review: nothing is deleted.</div></div></div>
      <div className="card">
        <div className="tabs">{Object.entries(tabs).map(([k, l]) => <button key={k} className={`tab${tab === k ? ' active' : ''}`} onClick={() => setTab(k)}>{l} ({d[k]?.length ?? 0})</button>)}</div>
        <div style={{ padding: 14, overflowX: 'auto' }}>
          {tab === 'review' && (
            <table className="tbl"><thead><tr><th>Kind</th><th>Item</th><th>Why held</th></tr></thead><tbody>
              {d.review.map((r, i) => (
                <tr key={i}>
                  <td><span className={`chip ${r.kind === 'human_read' ? 'dark' : 'red'}`}>{r.kind === 'match' ? 'match quarantine' : r.kind === 'human_read' ? 'needs human read' : s(r.validation)}</span></td>
                  <td><button className="link-btn" onClick={() => openEvidence(String(r.event_id))}>{s(r.title ?? r.summary)}</button>
                    {r.account_id ? <div className="tiny"><button className="link-btn" onClick={() => openAccount(String(r.account_id))}>{s(r.account_id)}</button></div> : null}</td>
                  <td className="small">{Array.isArray(r.policy_reasons) ? (r.policy_reasons as string[]).join(' · ') : s(r.match_reason ?? r.reason ?? r.error)}</td>
                </tr>
              ))}
            </tbody></table>
          )}
          {tab === 'assessments' && (
            <table className="tbl"><thead><tr><th>When</th><th>Account</th><th>Item</th><th>Category</th><th>Result</th><th>Reasons / gates</th><th>Model · prompt · config</th></tr></thead><tbody>
              {d.assessments.map(r => (
                <tr key={String(r.id)}>
                  <td style={{ whiteSpace: 'nowrap' }}>{fmtDateTime(String(r.created_utc))}</td>
                  <td>{s(r.account_id)}</td>
                  <td><button className="link-btn" onClick={() => openEvidence(String(r.event_id))}>{s(r.english_summary ?? r.event_id)}</button><div className="tiny muted">{s(r.source_type)} · {s(r.topic)}</div></td>
                  <td>{s(r.category)}<div className="tiny muted">{s(r.signal_type)}</div></td>
                  <td>{r.colour ? <span className={`chip ${r.colour}`}>{s(r.colour)} {Number(r.score ?? 0).toFixed(2)}</span> : <span className="chip red">{s(r.validation)}</span>}{r.superseded_by ? <div className="tiny muted">superseded</div> : null}</td>
                  <td className="small">{[...(r.policy_reasons as string[] ?? []), ...(r.gates as string[] ?? [])].join(' · ')}</td>
                  <td className="tiny">{r.mode === 'replay' || r.mode === 'seed' ? 'FIXTURE' : s(r.model)}<div className="muted">{s(r.prompt_version)} · {s(r.config_version)}</div></td>
                </tr>
              ))}
            </tbody></table>
          )}
          {tab === 'history' && (
            <table className="tbl"><thead><tr><th>When</th><th>Account</th><th>Change</th><th>Reason</th></tr></thead><tbody>
              {d.history.map(r => <tr key={String(r.id)}><td style={{ whiteSpace: 'nowrap' }}>{fmtDateTime(String(r.at_utc))}</td><td>{s(r.account_id)}</td><td style={{ whiteSpace: 'nowrap' }}>{s(r.old_colour)} → {s(r.new_colour)}</td><td className="small">{s(r.reason)}</td></tr>)}
            </tbody></table>
          )}
          {tab === 'runs' && (
            <table className="tbl"><thead><tr><th>Run</th><th>As of</th><th>Mode</th><th>Totals</th><th>Discarded</th><th>Coverage</th><th>Errors</th></tr></thead><tbody>
              {d.runs.map(r => {
                const c = (r.counts ?? {}) as Record<string, number>
                return <tr key={String(r.id)}><td className="mono">{s(r.id)}</td><td>{fmtDateTime(String(r.as_of))}</td><td>{s(r.mode)}</td>
                  <td>{c.red ?? 0} red · {c.yellow ?? 0} yellow · {c.green ?? 0} green{c.pending ? ` · ${c.pending} pending` : ''}</td>
                  <td className="small">{s(r.discarded)}</td><td className="small">{s(r.coverage)}</td><td className="small">{(r.errors as unknown[] ?? []).length}</td></tr>
              })}
            </tbody></table>
          )}
          {tab === 'feedback' && (
            <table className="tbl"><thead><tr><th>When</th><th>Account</th><th>Reviewer</th><th>Verdict</th><th>Reason</th><th>Outcome</th></tr></thead><tbody>
              {d.feedback.map(r => <tr key={String(r.id)}><td>{fmtDateTime(String(r.at_utc))}</td><td>{s(r.account_id)}</td><td>{s(r.reviewer)}</td><td>{s(r.verdict)}</td><td>{s(r.reason)}</td><td>{s(r.outcome)}</td></tr>)}
            </tbody></table>
          )}
          {tab === 'configs' && (
            <table className="tbl"><thead><tr><th>AE</th><th>Version</th><th>Note</th><th>Saved</th></tr></thead><tbody>
              {d.configs.map((r, i) => <tr key={i}><td>{s(r.owner)}</td><td>v{s(r.version)}</td><td>{s(r.note)}</td><td>{fmtDateTime(String(r.created_utc))}</td></tr>)}
            </tbody></table>
          )}
          {tab === 'rejected_rows' && (
            <table className="tbl"><thead><tr><th>Line</th><th>Row</th><th>Reason</th></tr></thead><tbody>
              {d.rejected_rows.map(r => <tr key={String(r.id)}><td>{s(r.line)}</td><td className="mono">{s((r.raw as R)?.id)} · {s((r.raw as R)?.name)}</td><td>{s(r.reason)}</td></tr>)}
            </tbody></table>
          )}
          {(d[tab]?.length ?? 0) === 0 && <div className="empty">Nothing here yet.</div>}
        </div>
      </div>
    </div>
  )
}
