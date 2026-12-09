import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { Markdown, Spinner, useApp } from '../ui'

interface Turn { role: 'user' | 'ai'; text: string; tools?: string[]; error?: boolean }

const TOOL_LABEL: Record<string, string> = {
  portfolio_overview: 'portfolio', account_detail: 'account', item_sources: 'sources', changes_since: 'changes',
  search_evidence: 'search', explain_scoring: 'scoring', preview_tuning: 'tuning preview', list_sources: 'feeds',
  inbox: 'inbox', review_queue: 'review queue',
}

export default function Chat({ onClose, pending, clearPending }: { onClose: () => void; pending: string | null; clearPending: () => void }) {
  const { app, owner, refreshKey } = useApp()
  const [turns, setTurns] = useState<Turn[]>([])
  const [thread, setThread] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const body = useRef<HTMLDivElement>(null)

  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight, behavior: 'smooth' }) }, [turns, busy])
  // A new AE means a new conversation.
  useEffect(() => { setTurns([]); setThread(null) }, [owner])

  const send = async (msg: string) => {
    const m = msg.trim()
    if (!m || busy) return
    setText('')
    setTurns(t => [...t, { role: 'user', text: m }])
    setBusy(true)
    try {
      const r = await api.chat(m, thread, owner)
      setThread(r.thread_id)
      setTurns(t => [...t, { role: 'ai', text: r.answer, tools: [...new Set(r.tool_calls.map(c => TOOL_LABEL[c.name] ?? c.name))] }])
    } catch (e) {
      setTurns(t => [...t, { role: 'ai', text: (e as Error).message, error: true }])
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (pending) { clearPending(); void send(pending) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pending])

  return (
    <aside className="chat">
      <div className="chat-head">
        <span className="ai">✦</span>
        <span className="t">Signal Scout <span className="muted small">· {owner ?? 'all AEs'}</span></span>
        <button className="btn ghost" style={{ marginLeft: 'auto', height: 26 }} title="New conversation"
          onClick={() => { setTurns([]); setThread(null) }}>New</button>
        <button className="x" style={{ marginLeft: 0 }} onClick={onClose} title="Hide">×</button>
      </div>
      <div className="chat-body" ref={body}>
        {turns.length === 0 && (
          <>
            <div className="msg-ai">
              <p>Ask me about your accounts: why a bank is in its bucket, <b>which source</b> each fact came from,
                what changed over the last few days, or how a tuning change would move things.</p>
              <p className="muted small">I answer only from the monitor's data and cite sources. I never draft outreach. Day: {app?.clock.label}.</p>
            </div>
            <div className="suggest">
              {app?.suggested_prompts.map(p => <button key={p} onClick={() => send(p)}>{p}</button>)}
            </div>
          </>
        )}
        {turns.map((t, i) => t.role === 'user'
          ? <div key={i} className="msg-user">{t.text}</div>
          : (
            <div key={i} className="msg-ai">
              {t.tools && t.tools.length > 0 && (
                <div className="tools-used">{t.tools.map(x => <span key={x} className="tool-chip">⚙ {x}</span>)}</div>
              )}
              {t.error ? <div className="err">{t.text}</div> : <Markdown text={t.text} />}
            </div>
          ))}
        {busy && <div className="msg-ai muted"><Spinner /> Checking the monitor…</div>}
        <span key={refreshKey} />
      </div>
      <div className="chat-input">
        <textarea placeholder="Message to Signal Scout" value={text} onChange={e => setText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send(text) } }} />
        <div className="bar">
          <span className="agent-pill">✦ Signal Scout</span>
          <span className="muted tiny">{app?.live_available ? app.model : 'needs OPENAI_API_KEY'}</span>
          <button className="send" onClick={() => send(text)} disabled={busy} title="Send">➤</button>
        </div>
      </div>
    </aside>
  )
}
