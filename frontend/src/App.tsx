import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, type AppState } from './api'
import { AppCtx, Spinner, type Ctx } from './ui'
import Chat from './components/Chat'
import EvidenceDrawer from './components/EvidenceDrawer'
import Home from './views/Home'
import AccountPage from './views/Account'
import Sources from './views/Sources'
import Inbox from './views/Inbox'
import Scout from './views/Scout'
import Lab from './views/Lab'
import Audit from './views/Audit'
import Pko from './views/Pko'

const NAV = [
  { id: 'home', label: 'Home', icon: '⌂', bg: '#f26b1d' },
  { id: 'sources', label: 'Sources', icon: '◎', bg: '#7b4fd6' },
  { id: 'inbox', label: 'Inbox', icon: '✉', bg: '#2f6fdb' },
  { id: 'scout', label: 'Signal Scout', icon: '⚙', bg: '#2a9d8f' },
  { id: 'lab', label: 'Scout Lab', icon: '⚗', bg: '#d6336c' },
  { id: 'audit', label: 'Audit & review', icon: '☰', bg: '#4a5d7e' },
  { id: 'pko', label: 'PKO history', icon: '⟲', bg: '#b7791f' },
]

const parseHash = () => {
  const h = window.location.hash.replace(/^#\/?/, '')
  const [view, arg] = h.split('/')
  return { view: view || 'home', arg: arg ? decodeURIComponent(arg) : null }
}

export default function App() {
  const [route, setRoute] = useState(parseHash)
  const [app, setApp] = useState<AppState | null>(null)
  const [owner, setOwnerState] = useState<string | null>(() => localStorage.getItem('owner') || 'Marta Nowak')
  const [refreshKey, setRefreshKey] = useState(0)
  const [evidence, setEvidence] = useState<string | null>(() => new URLSearchParams(window.location.search).get('evidence'))
  const [toastMsg, setToastMsg] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [chatOpen, setChatOpen] = useState(true)
  const [pendingAsk, setPendingAsk] = useState<string | null>(null)

  useEffect(() => {
    const on = () => setRoute(parseHash())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])

  useEffect(() => { api.state().then(setApp).catch(e => setToastMsg(String(e))) }, [refreshKey])

  const toast = useCallback((m: string) => {
    setToastMsg(m)
    window.setTimeout(() => setToastMsg(t => (t === m ? null : t)), 4500)
  }, [])

  const ctx: Ctx = useMemo(() => ({
    app, owner, refreshKey, toast,
    setOwner: (o) => { setOwnerState(o); localStorage.setItem('owner', o ?? '') },
    go: (r) => { window.location.hash = `#/${r}` },
    openAccount: (id) => { window.location.hash = `#/account/${encodeURIComponent(id)}` },
    openEvidence: (id) => setEvidence(id),
    ask: (p) => { setChatOpen(true); setPendingAsk(p) },
    refresh: () => setRefreshKey(k => k + 1),
  }), [app, owner, refreshKey, toast])

  const act = async (label: string, fn: () => Promise<unknown>, done?: (r: unknown) => string) => {
    setBusy(label)
    try {
      const r = await fn()
      setRefreshKey(k => k + 1)
      if (done) toast(done(r))
    } catch (e) {
      toast(`⚠ ${(e as Error).message}`)
    } finally {
      setBusy(null)
    }
  }

  const scanMsg = (r: unknown) => {
    const x = r as { counts: Record<string, number>; status_changes: unknown[]; discarded: Record<string, number>; errors: unknown[] }
    return `Scan done: ${x.counts.red} red · ${x.counts.yellow} yellow · ${x.counts.green} green. ` +
      `${x.status_changes.length} bucket changes, ${x.counts.delivered ?? 0} emails delivered, ` +
      `${(x.discarded?.noise ?? 0) + (x.discarded?.duplicates ?? 0)} discarded` + (x.errors.length ? `, ${x.errors.length} errors` : '')
  }

  const s = app?.settings
  const me = app?.owners.find(o => o.name === owner)
  const failed = s?.failed_feeds ?? []

  let page
  switch (route.view) {
    case 'account': page = route.arg ? <AccountPage id={route.arg} /> : <Home />; break
    case 'sources': page = <Sources />; break
    case 'inbox': page = <Inbox />; break
    case 'scout': page = <Scout />; break
    case 'lab': page = <Lab />; break
    case 'audit': page = <Audit />; break
    case 'pko': page = <Pko />; break
    default: page = <Home />
  }

  return (
    <AppCtx.Provider value={ctx}>
      <div className="shell">
        <header className="topbar">
          <div className="brand">
            <svg width="26" height="26" viewBox="0 0 32 32"><circle cx="16" cy="16" r="3.5" fill="#ff7a1a" /><path d="M9 23a10 10 0 0 1 0-14M23 9a10 10 0 0 1 0 14M5 27a15.5 15.5 0 0 1 0-22M27 5a15.5 15.5 0 0 1 0 22" stroke="#4fa3ff" strokeWidth="2.2" fill="none" strokeLinecap="round" /></svg>
            <div>Signal Scout<small>Sales signal monitor · demo</small></div>
          </div>
          <div className="clock" title="Simulated clock. Next day advances it and scans.">🕘 <b>{app?.clock.label ?? '…'}</b></div>
          <button className="tb-btn" disabled={!!busy} onClick={() => act('scan', api.scan, scanMsg)}>
            {busy === 'scan' ? <Spinner /> : '⟳'} Run scan
          </button>
          <button className="tb-btn primary" disabled={!!busy} onClick={() => act('next', api.nextDay, scanMsg)}>
            {busy === 'next' ? <Spinner /> : '▶'} Next day
          </button>
          <div className="spacer" />
          <select className="tb-select" value={s?.mode ?? 'replay'} title="Replay uses labelled fixture assessments; Live calls the OpenAI model"
            onChange={e => act('mode', () => api.settings({ mode: e.target.value as 'replay' | 'live' }), () => `Mode: ${e.target.value}`)}>
            <option value="replay">Replay (fixtures)</option>
            <option value="live" disabled={!app?.live_available}>Live ({app?.model ?? 'OpenAI'})</option>
          </select>
          <span className={`mode-pill ${s?.mode ?? 'replay'}`}>{(s?.mode ?? 'replay').toUpperCase()}</span>
          <select className="tb-select" value={failed[0] ?? ''} title="Simulate a feed outage on the next scan"
            onChange={e => act('fail', () => api.settings({ failed_feeds: e.target.value ? [e.target.value] : [] }),
              () => (e.target.value ? `Outage set: ${e.target.value}` : 'All feeds healthy'))}>
            <option value="">Feeds: all healthy</option>
            {app?.feeds.map(f => <option key={f.feed_id} value={f.feed_id}>Outage: {f.feed_id}</option>)}
          </select>
          <label className="row small" style={{ color: 'var(--shell-text)' }} title="Include the negative test cases (injection, subsidiary, stale tender, fabricated quote)">
            <input type="checkbox" checked={!!s?.include_negatives}
              onChange={e => act('neg', () => api.settings({ include_negatives: e.target.checked }))} /> Negative cases
          </label>
          <select className="tb-select" value={owner ?? ''} onChange={e => ctx.setOwner(e.target.value || null)} title="Account executive">
            <option value="">All AEs</option>
            {app?.owners.map(o => <option key={o.name} value={o.name}>{o.name}</option>)}
          </select>
          <button className="tb-btn" disabled={!!busy} title="Delete the local demo database and start again at Day 1"
            onClick={() => { if (confirm('Reset the demo to Day 1? This deletes the local demo database.')) act('reset', api.reset, () => 'Demo reset to Day 1 (no scan yet)') }}>
            ↺
          </button>
        </header>

        <nav className="sidenav">
          <div className="section">Bank prospecting · CEE</div>
          {NAV.map(n => (
            <button key={n.id} className={`nav-item${route.view === n.id || (n.id === 'home' && route.view === 'account') ? ' active' : ''}`}
              onClick={() => ctx.go(n.id)}>
              <span className="nav-icon" style={{ background: n.bg }}>{n.icon}</span>
              {n.label}
              {n.id === 'inbox' && (me?.unread ?? 0) > 0 && <span className="badge">{me!.unread}</span>}
            </button>
          ))}
          <div className="foot">
            Fictional banks and sources (*.invalid). Nothing here contacts prospects; email is simulated.
            {failed.length > 0 && <div style={{ color: '#ffb36b', marginTop: 6 }}>⚠ Outage simulated: {failed.join(', ')}</div>}
          </div>
        </nav>

        <div className="main">
          <div className="workspace">{app ? page : <div className="empty"><Spinner /> Loading…</div>}</div>
        </div>
        {chatOpen
          ? <Chat onClose={() => setChatOpen(false)} pending={pendingAsk} clearPending={() => setPendingAsk(null)} />
          : <button className="chat-collapsed" onClick={() => setChatOpen(true)}>✦ Ask Signal Scout</button>}
      </div>
      {evidence && <EvidenceDrawer id={evidence} onClose={() => {
        setEvidence(null)
        if (window.location.search) window.history.replaceState(null, '', window.location.pathname + window.location.hash)
      }} />}
      {toastMsg && <div className="toast">{toastMsg}</div>}
    </AppCtx.Provider>
  )
}
