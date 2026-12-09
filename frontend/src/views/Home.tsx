import { useEffect, useState } from 'react'
import { api, fmtDay, initials, type Card, type Changes, type Colour, type Portfolio } from '../api'
import { Avatar, Dot, Spinner, Trail, useApp } from '../ui'

const BUCKET_INFO: Record<'red' | 'yellow' | 'green', { title: string; hint: string }> = {
  red: { title: 'Red · act within 48h', hint: 'Immediate alert sent' },
  yellow: { title: 'Yellow · this week', hint: 'In the daily digest' },
  green: { title: 'Green · no action', hint: 'Quiet, intel only or suppressed' },
}

const STATE_LABEL: Record<string, string> = { active: 'open opp', dormant: 'dormant', standard: '' }

function AccountCard({ c }: { c: Card }) {
  const { openAccount } = useApp()
  return (
    <button className="acard" onClick={() => openAccount(c.id)}>
      <div className="top">
        <Avatar text={initials(c.name)} colour={c.colour} />
        <div className="grow">
          <div className="name">{c.name}</div>
          <div className="meta">{c.id} · {c.country} · {c.owner}</div>
        </div>
        <div className="score"><b>{c.score.toFixed(2)}</b><span>score</span></div>
      </div>
      {c.headline && <div className="headline">{c.headline}{c.days_left !== null && c.days_left !== undefined ? ` · ${c.days_left} days left` : ''}</div>}
      {c.summary && <div className="summary">{c.summary}</div>}
      <div className="row">
        <div className="chips grow">
          {c.changed_today && <span className="chip blue">new today</span>}
          {STATE_LABEL[c.state] && <span className="chip outline">{STATE_LABEL[c.state]}</span>}
          {c.frozen && <span className="chip red">anti-signal</span>}
          {c.needs_human_read && <span className="chip dark">human read</span>}
          {c.stale && <span className="chip yellow">stale feed</span>}
          {c.n_items > 1 && <span className="chip">{c.n_items} items</span>}
        </div>
        <Trail points={c.trail} />
      </div>
    </button>
  )
}

function GreenList({ cards }: { cards: Card[] }) {
  const { openAccount } = useApp()
  const notable = cards.filter(c => c.n_items > 0)
  const quiet = cards.filter(c => c.n_items === 0)
  return (
    <>
      {notable.map(c => (
        <button key={c.id} className="acard" onClick={() => openAccount(c.id)}>
          <div className="top">
            <Avatar text={initials(c.name)} colour="green" />
            <div className="grow"><div className="name">{c.name}</div><div className="meta">{c.id} · {c.owner}</div></div>
            {c.frozen ? <span className="chip red">suppress</span> : <span className="chip blue">intel</span>}
          </div>
          {c.headline && <div className="headline">{c.headline}</div>}
          {c.summary && <div className="summary">{c.summary}</div>}
        </button>
      ))}
      {quiet.length > 0 && <div className="muted tiny" style={{ padding: '4px 2px' }}>{quiet.length} accounts with no active item after a successful scan</div>}
      <div className="green-compact">
        {quiet.map(c => (
          <button key={c.id} className="gmini" onClick={() => openAccount(c.id)} title={c.reason}>
            <Avatar text={initials(c.name)} colour="green" />
            <span className="grow">{c.name.replace(' Demo Bank', '')}</span>
            {c.state === 'dormant' && <span className="tiny muted">dormant</span>}
            {c.stale && <span className="chip yellow">stale</span>}
          </button>
        ))}
      </div>
    </>
  )
}

export default function Home() {
  const { owner, refreshKey, openAccount, openEvidence, app, ask } = useApp()
  const [p, setP] = useState<Portfolio | null>(null)
  const [ch, setCh] = useState<Changes | null>(null)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    api.portfolio(owner).then(setP).catch(e => setErr(String(e)))
    api.changes(owner, 3).then(setCh).catch(() => setCh(null))
  }, [owner, refreshKey])

  if (err) return <div className="page"><div className="err">{err}</div></div>
  if (!p) return <div className="empty"><Spinner /></div>
  const notScanned = !app?.clock.last_run_id

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>{owner ? `${owner}'s accounts` : 'All accounts'}</h1>
          <div className="sub">Signal Scout buckets each bank by its strongest live signal, after your tuning and gates. Click an account to drill down.</div>
        </div>
        <div className="right">
          <button className="btn" onClick={() => ask('What changed in my accounts over the past 3 days?')}>✦ Summarise changes</button>
        </div>
      </div>

      {notScanned && (
        <div className="note" style={{ marginBottom: 14 }}>
          No scan yet on <b>{app?.clock.label}</b>. Press <b>Run scan</b>, then <b>Next day</b> to replay Days 2–4. Accounts stay
          <b> pending</b> until their market is scanned successfully; a failed scan is never shown as green.
        </div>
      )}

      <div className="kpis">
        {(['red', 'yellow', 'green'] as const).map(k => (
          <div key={k} className={`card kpi ${k}`}><span className="n">{p.counts[k]}</span><span className="l">{BUCKET_INFO[k].title}</span></div>
        ))}
        <div className="card kpi"><span className="n">{p.counts.pending}</span><span className="l">Pending coverage</span></div>
        <div className="card kpi"><span className="n">{p.counts.stale}</span><span className="l">Stale (feed failure)</span></div>
      </div>

      {ch && (ch.status_changes.length > 0 || ch.closed_items.length > 0) && (
        <div className="card changes-strip">
          <h3>What changed · last 3 days <span className="muted small" style={{ fontWeight: 400 }}>since {fmtDay(ch.since)}</span></h3>
          <div className="change-list">
            {ch.status_changes.map(c => (
              <div key={c.id} className="change" onClick={() => openAccount(c.account_id)} title={c.reason}>
                <span className="tiny muted">{fmtDay(c.at_utc)}</span>
                <b>{c.account_name.replace(' Demo Bank', '')}</b>
                <Dot c={c.old_colour} /><span className="arrow">→</span><Dot c={c.new_colour} />
              </div>
            ))}
            {ch.closed_items.filter(x => x.state === 'superseded' && x.closed_reason.startsWith('withdrawn')).map(x => (
              <div key={x.id} className="change" onClick={() => openEvidence(x.event_id)} title={x.closed_reason}>
                <span className="tiny muted">{fmtDay(x.closed_utc)}</span><b>{x.account_name.replace(' Demo Bank', '')}</b> withdrawn
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="buckets">
        {(['red', 'yellow', 'green'] as Array<Exclude<Colour, 'pending'>>).map(k => (
          <section key={k} className={`bucket ${k}`}>
            <div className="bucket-head">
              <div><h2>{BUCKET_INFO[k].title}</h2><span className="hint">{BUCKET_INFO[k].hint}</span></div>
              <span className="count">{p.buckets[k].length}</span>
            </div>
            <div className="bucket-body">
              {k === 'green'
                ? <GreenList cards={p.buckets.green} />
                : p.buckets[k].length === 0
                  ? <div className="empty small">No accounts</div>
                  : p.buckets[k].map(c => <AccountCard key={c.id} c={c} />)}
            </div>
          </section>
        ))}
      </div>
      {p.buckets.pending.length > 0 && (
        <div className="card card-pad" style={{ marginTop: 14 }}>
          <b>Pending coverage ({p.buckets.pending.length})</b>
          <div className="row wrap" style={{ marginTop: 8 }}>
            {p.buckets.pending.map(c => <span key={c.id} className="chip">{c.name}</span>)}
          </div>
        </div>
      )}
    </div>
  )
}
