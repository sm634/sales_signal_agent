import { useEffect, useState } from 'react'
import { api, fmtDateTime, SOURCE_TYPE_LABEL, type SourcesView } from '../api'
import { SourceIcon, Spinner, TopicIcon, useApp } from '../ui'

const OUTCOME: Record<string, [string, string]> = {
  signal: ['signal', 'blue'], context: ['intel', 'outline'], anti_signal: ['anti-signal', 'red'], noise: ['noise · discarded', ''],
  duplicate: ['duplicate · no model call', ''], unmatched: ['no account named', ''], quarantined: ['quarantined', 'red'],
  failed: ['assessment failed', 'red'], pending: ['pending', ''],
}

export default function Sources() {
  const { owner, refreshKey, openEvidence, openAccount } = useApp()
  const [v, setV] = useState<SourcesView | null>(null)
  const [topic, setTopic] = useState<string | null>(null)
  const [outcome, setOutcome] = useState<string>('')
  const [mine, setMine] = useState(false)

  useEffect(() => { api.sources(mine ? owner : null).then(setV) }, [owner, refreshKey, mine])
  if (!v) return <div className="empty"><Spinner /></div>

  const sel = v.topics.find(t => t.topic === topic)
  const events = v.events.filter(e => (!topic || e.topic === topic) && (!outcome || e.outcome === outcome))
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Sources</h1>
          <div className="sub">Public information Signal Scout monitors for each bank, grouped by information type. All feeds are simulated snapshot replays of fictional publishers.</div>
        </div>
        {owner && (
          <div className="right">
            <label className="toggle"><input type="checkbox" checked={mine} onChange={e => setMine(e.target.checked)} />Only {owner}'s accounts</label>
          </div>
        )}
      </div>
      <div className="topic-grid">
        {v.topics.map(t => (
          <div key={t.topic} className={`card topic${topic === t.topic ? ' sel' : ''}`} onClick={() => setTopic(topic === t.topic ? null : t.topic)}>
            <div className="h"><TopicIcon topic={t.topic} /><b>{t.label}</b><span className="n">{t.events}</span></div>
            <div className="tiny muted" style={{ marginTop: 6 }}>{t.signals} signal{t.signals === 1 ? '' : 's'} · {t.feeds.length} feed{t.feeds.length === 1 ? '' : 's'}</div>
          </div>
        ))}
      </div>

      {sel && (
        <div className="card card-pad" style={{ marginBottom: 14 }}>
          <b>{sel.label}: feeds</b>
          <table className="tbl" style={{ marginTop: 8 }}>
            <thead><tr><th>Feed</th><th>Publisher</th><th>Type</th><th>Markets</th><th>Trust</th><th>Last status</th><th>Items</th></tr></thead>
            <tbody>
              {sel.feeds.map(f => (
                <tr key={f.feed_id}>
                  <td className="mono">{f.feed_id}</td><td>{f.publisher}</td><td>{SOURCE_TYPE_LABEL[f.source_type] ?? f.source_type}</td>
                  <td>{f.markets.join(', ')}</td>
                  <td>{f.trusted ? <span className="chip green">trusted</span> : <span className="chip yellow">untrusted</span>}</td>
                  <td>{f.status.startsWith('failed') ? <span className="chip red">failed</span> : f.status === 'ok' ? <span className="chip green">ok</span> : <span className="chip">{f.status}</span>}</td>
                  <td>{f.items}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="card stream">
        <div className="row" style={{ padding: '12px 14px', borderBottom: '1px solid var(--line)' }}>
          <b className="grow">Evidence stream {topic && `· ${sel?.label}`} <span className="muted small">({events.length})</span></b>
          <select value={outcome} onChange={e => setOutcome(e.target.value)} style={{ border: '1px solid var(--line)', borderRadius: 7, padding: 5 }}>
            <option value="">All outcomes</option>
            {Object.entries(OUTCOME).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </div>
        {events.length === 0 && <div className="empty">{v.events.length === 0 ? 'Nothing ingested yet. Run a scan.' : 'No items match this filter.'}</div>}
        {events.map(e => {
          const [label, cls] = OUTCOME[e.outcome] ?? [e.outcome, '']
          return (
            <div key={e.id} className="ev" onClick={() => openEvidence(e.id)}>
              <SourceIcon type={e.source_type} size={32} />
              <div style={{ minWidth: 0 }}>
                <div className="row"><b className="small">{e.title}</b></div>
                <div className="tiny muted">{e.publisher} · {SOURCE_TYPE_LABEL[e.source_type]} · {e.language.toUpperCase()} · observed {fmtDateTime(e.observed_utc)}</div>
                {e.english_summary && <div className="small" style={{ marginTop: 3 }}>{e.english_summary}</div>}
                {!e.english_summary && <div className="tiny muted" style={{ marginTop: 3 }}>{e.match_reason}</div>}
              </div>
              <div style={{ textAlign: 'right' }}>
                {e.account_name && <button className="link-btn small" onClick={ev => { ev.stopPropagation(); openAccount(e.account_id!) }}>{e.account_name}</button>}
                <div style={{ marginTop: 4 }}><span className={`chip ${cls}`}>{label}</span>
                  {e.colour && e.outcome === 'signal' && <span className={`chip ${e.colour}`} style={{ marginLeft: 4 }}>{e.score?.toFixed(2)}</span>}</div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
