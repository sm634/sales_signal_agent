import { useEffect, useState } from 'react'
import { api, fmtDateTime, type Message } from '../api'
import { Spinner, useApp } from '../ui'

// Simulated Outlook: alerts and digests rendered from the local outbox. Evidence links open the local viewer.
export default function Inbox() {
  const { owner, refreshKey, openEvidence, openAccount, refresh } = useApp()
  const [list, setList] = useState<Message[] | null>(null)
  const [sel, setSel] = useState<Message | null>(null)

  useEffect(() => { api.inbox(owner).then(l => { setList(l); setSel(null) }) }, [owner, refreshKey])

  const open = async (m: Message) => {
    setSel(await api.message(m.id))
    if (!m.read) { await api.markRead(m.id); setList(l => l?.map(x => (x.id === m.id ? { ...x, read: true } : x)) ?? null); refresh() }
  }

  const renderBody = (body: string) =>
    body.split('\n').map((line, i) => {
      const m = /\?evidence=([\w.-]+)/.exec(line)
      if (m) {
        const [before] = line.split(/https?:\/\/\S+\?evidence=/)
        return <div key={i}>{before}<button className="link-btn" onClick={() => openEvidence(m[1])}>Open evidence ↗</button></div>
      }
      return <div key={i}>{line || ' '}</div>
    })

  if (!list) return <div className="empty"><Spinner /></div>
  return (
    <div className="page">
      <div className="page-head">
        <div><h1>Inbox</h1><div className="sub">Simulated Outlook delivery to {owner ?? 'all AEs'}: immediate red alerts, updates, withdrawals and one digest per day. Nothing is sent externally.</div></div>
      </div>
      <div className="card inbox">
        <div className="inbox-list">
          {list.length === 0 && <div className="empty">No mail yet. Run a scan.</div>}
          {list.map(m => (
            <div key={m.id} className={`mail${sel?.id === m.id ? ' sel' : ''}${m.read ? '' : ' unread'}`} onClick={() => open(m)}>
              <div className="row tiny muted">
                <span className={`chip ${m.subject.startsWith('[RED]') ? 'red' : m.subject.startsWith('[UPDATE]') ? 'yellow' : m.subject.startsWith('[WITHDRAWN]') ? 'dark' : 'blue'}`}>{m.kind}</span>
                <span className="grow">Signal Scout</span><span>{fmtDateTime(m.created_utc)}</span>
              </div>
              <div className="subj">{m.subject}</div>
              <div className="tiny muted">to {m.recipient}</div>
            </div>
          ))}
        </div>
        <div className="mail-read">
          {!sel && <div className="empty">Select a message</div>}
          {sel && (
            <>
              <h2 style={{ fontSize: 17 }}>{sel.subject}</h2>
              <div className="small muted" style={{ marginTop: 6 }}>From Signal Scout &lt;signals@example.invalid&gt; · To {sel.recipient} · {fmtDateTime(sel.created_utc)}</div>
              <div className="row" style={{ marginTop: 10 }}>
                <a className="btn" href={`/api/inbox/${sel.id}/eml`}>⬇ Download .eml</a>
                {sel.account_id && <button className="btn" onClick={() => openAccount(sel.account_id!)}>Open account</button>}
                <span className="tiny muted mono">{sel.delivery_key}</span>
              </div>
              <div className="mail-body">{renderBody(sel.body ?? '')}</div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
