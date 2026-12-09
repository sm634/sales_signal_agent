// Typed client for the FastAPI backend. All model calls and secrets stay server-side.

export type Colour = 'red' | 'yellow' | 'green' | 'pending'

export interface Clock { as_of: string; day: number; label: string; last_run_id: string | null }
export interface Owner { name: string; email: string; unread: number }
export interface Settings { mode: 'replay' | 'live'; failed_feeds: string[]; include_negatives: boolean }
export interface FeedRef { feed_id: string; publisher: string; markets: string[]; source_class: string }

export interface AppState {
  clock: Clock
  owners: Owner[]
  settings: Settings
  live_available: boolean
  model: string
  feeds: FeedRef[]
  counts: Record<string, number>
  topics: Record<string, string>
  signal_types: Record<string, string>
  suggested_prompts: string[]
}

export interface TrailPoint { as_of: string; colour: Colour; score: number; stale: boolean }

export interface Card {
  id: string; name: string; country: string; owner: string; colour: Colour; score: number
  state: 'active' | 'standard' | 'dormant'; frozen: boolean; stale: boolean; open_opportunity: boolean
  override_anti_signal: boolean; status_since: string | null; changed_today: boolean; reason: string
  headline: string | null; summary: string | null; signal_type: string | null; topic: string | null
  deadline: string | null; days_left: number | null; n_items: number; n_anti: number; n_intel: number
  needs_human_read: boolean; trail: TrailPoint[]
}

export interface Portfolio {
  clock: Clock; owner: string | null
  counts: Record<string, number>
  buckets: Record<Colour, Card[]>
}

export interface Dimensions { change: number; fit: number; timing: number; access: number }

export interface SourceRef {
  event_id: string; primary: boolean; publisher: string; source_type: string; topic: string; trusted: boolean
  url: string; published_utc: string; title: string; language: string
}

export interface Item {
  id: string; account_id: string; assessment_id: string; event_id: string
  category: 'signal' | 'context' | 'noise' | 'anti_signal'; signal_type: string; signal_type_label: string | null
  topic: string; topic_label: string; event: string; headline: string; english_summary: string
  evidence_quote: string; use_case: string; persona: string | null; dimensions: Dimensions; confidence: number
  rationale: string; suggested_angle: string; tags: string[]; anti_signal_type: string; anti_signal_note: string | null
  needs_human_read: boolean; human_read_reason: string | null; deadline: string | null; days_left: number | null
  linked_project: string | null; missing: string; colour: Colour; score: number; gates: string[]; state: string
  opened_utc: string; last_renewed_utc: string; closed_reason: string | null; closed_utc: string | null
  alerted: boolean; sources: string[]; duplicate_count: number; trusted: boolean; published_utc: string
  url: string; title: string; language: string; source_type: string; publisher: string | null
  mode: string; model: string; prompt_version: string; config_version: string | null
  source_list?: SourceRef[]
}

export interface Account {
  id: string; name: string; country: string; owner: string; owner_email: string; assets_eur_bn: number | null
  aliases: string[]; last_contact: string | null; open_opportunity: boolean; current_status: Colour
  current_score: number; status_reason: string; account_state: string; driving_item_id: string | null
  frozen: boolean; override_anti_signal: boolean; stale: boolean; coverage_state: string; status_since: string | null
  last_scan_utc: string | null; portfolio: string
}

export interface Feedback { reviewer: string; verdict: string; reason: string; outcome: string; at_utc: string }

export interface Assessment {
  id: string; event_id: string; category: string | null; signal_type: string | null; score: number | null
  colour: string | null; validation: string; policy_reasons: string[]; gates: string[]; model: string; mode: string
  prompt_version: string; config_version: string | null; created_utc: string; title: string; source_type: string
  url: string; published_utc: string; trusted: boolean; provenance: { publisher: string }
  extraction: Partial<Item>; evidence_refs: Array<Record<string, string>>; feedback: Feedback[]
  superseded_by: string | null; error: string | null
}

export interface HistoryRow { id: number; account_id: string; old_colour: string; new_colour: string; reason: string; at_utc: string }

export interface AccountView {
  clock: Clock; account: Account; card: Card; driving_item_id: string | null; items: Item[]; closed_items: Item[]
  history: HistoryRow[]; assessments: Assessment[]
  alerts: Array<{ id: number; kind: string; subject: string; created_utc: string }>
  config: {
    owner: string; version: number; weights: Dimensions; sensitivity: string; confidence_gate: number
    thresholds: Record<string, { red: number; yellow: number }>; account_threshold: { red: number; yellow: number }
  }
}

export interface EventView {
  event: {
    id: string; title: string; text: string; url: string; published_utc: string; observed_utc: string; language: string
    source_type: string; topic: string; trusted: boolean; provenance: { publisher: string; feed_id: string; method: string }
    match_state: string; match_reason: string; duplicate_of: string | null; text_hash: string; metadata: Record<string, unknown>
  }
  account: { id: string; name: string; country: string; owner: string } | null
  assessments: Assessment[]
  duplicate_of: { id: string; title: string; url: string } | null
  items: Array<{ id: string; account_id: string; event_id: string }>
  topic_label: string
}

export interface StreamEvent {
  id: string; feed_id: string; source_type: string; topic: string; trusted: boolean; url: string; title: string
  published_utc: string; observed_utc: string; language: string; account_id: string | null; account_name: string | null
  match_state: string; match_reason: string; outcome: string; publisher: string; category: string | null
  signal_type: string | null; colour: string | null; score: number | null; english_summary: string | null
}

export interface SourcesView {
  clock: Clock
  topics: Array<{
    topic: string; label: string; events: number; signals: number
    feeds: Array<{ feed_id: string; publisher: string; source_type: string; markets: string[]; trusted: boolean; status: string; items: number; home: boolean }>
  }>
  events: StreamEvent[]
}

export interface Changes {
  since: string; as_of: string
  status_changes: Array<HistoryRow & { account_name: string }>
  new_items: Array<{ id: string; account_id: string; account_name: string; category: string; signal_type: string; colour: string; score: number; opened_utc: string; event_id: string; english_summary: string; state: string }>
  closed_items: Array<{ id: string; account_id: string; account_name: string; state: string; closed_reason: string; closed_utc: string; event_id: string }>
  alerts: Array<{ subject: string; recipient: string; created_utc: string; account_id: string }>
  daily_totals: Array<{ date: string; counts: Record<string, number> }>
}

export interface Message {
  id: number; kind: 'alert' | 'digest'; account_id: string | null; recipient: string; subject: string
  created_utc: string; read: boolean; delivery_key: string; body?: string
}

export interface ScoutConfig {
  sensitivity: 'conservative' | 'standard' | 'aggressive'
  weights: Dimensions
  thresholds: Record<'active' | 'standard' | 'dormant', { red: number; yellow: number }>
  confidence_gate: number; volume_cap: number; anti_signal_cap: boolean; anti_signal_days: number
  untrusted_source_cap: boolean; decay_days: number; context_after_days: number; dormant_after_days: number
  enabled_signal_types: string[]; personas: string[]; use_cases: string[]; custom_instructions: string
}

export interface ScoutConfigView {
  owner: string; version: number; config: ScoutConfig; defaults: ScoutConfig; signal_types: Record<string, string>
  prompt_version: string; history: Array<{ version: number; note: string; created_utc: string }>
}

export interface Preview {
  owner: string; before: Record<string, number>; after: Record<string, number>
  changes: Array<{ account_id: string; name: string; before: Colour; after: Colour; score_before: number; score_after: number; state: string }>
}

export interface LabItemIn {
  source_type: string; title: string; body: string; url: string; published_at?: string; days_ago?: number; optional?: boolean
}
export interface LabResult {
  as_of: string; mode: string; model: string; prompt_version: string; lab_id?: string
  account: { id: string; name: string; account_state: string; override_anti_signal: boolean }
  roll_up: { colour: Colour; score: number; state: string; frozen: boolean; driving_item_id: string | null; narrative: string; thresholds: { red: number; yellow: number } }
  items: Array<{
    input: LabItemIn; event: { id: string; source_type: string; url: string; published_utc: string; title: string; trusted: boolean }
    assessment?: Partial<Item>; issues?: string[]; error?: string
    verdict?: { colour: Colour | null; score: number; gates: string[]; effective: string }
  }>
}

export interface ChatReply { answer: string; tool_calls: Array<{ name: string; args: Record<string, unknown> }>; thread_id: string }

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`
    try { msg = (await res.json()).detail ?? msg } catch { /* not json */ }
    throw new Error(msg)
  }
  return res.json() as Promise<T>
}

const q = (params: Record<string, string | number | null | undefined>) => {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== '') s.set(k, String(v))
  const str = s.toString()
  return str ? `?${str}` : ''
}

export const api = {
  state: () => req<AppState>('GET', '/api/state'),
  settings: (s: Partial<Settings>) => req<Settings>('POST', '/api/settings', s),
  scan: () => req<Record<string, unknown>>('POST', '/api/scan'),
  nextDay: () => req<Record<string, unknown>>('POST', '/api/next-day'),
  reset: () => req<{ ok: boolean }>('POST', '/api/reset'),
  portfolio: (owner: string | null) => req<Portfolio>('GET', `/api/portfolio${q({ owner })}`),
  account: (id: string) => req<AccountView>('GET', `/api/accounts/${encodeURIComponent(id)}`),
  event: (id: string) => req<EventView>('GET', `/api/events/${encodeURIComponent(id)}`),
  sources: (owner: string | null) => req<SourcesView>('GET', `/api/sources${q({ owner })}`),
  changes: (owner: string | null, days = 3) => req<Changes>('GET', `/api/changes${q({ owner, days })}`),
  review: () => req<Array<Record<string, unknown>>>('GET', '/api/review'),
  feedback: (b: { assessment_id: string; reviewer: string; verdict: string; reason: string; outcome?: string }) =>
    req<{ ok: boolean }>('POST', '/api/feedback', b),
  override: (id: string, b: { override: boolean; reviewer: string; reason: string }) =>
    req<{ changes: unknown[] }>('POST', `/api/accounts/${id}/override`, b),
  inbox: (owner: string | null) => req<Message[]>('GET', `/api/inbox${q({ owner })}`),
  message: (id: number) => req<Message>('GET', `/api/inbox/${id}`),
  markRead: (id: number) => req<{ ok: boolean }>('POST', `/api/inbox/${id}/read`),
  scoutConfig: (owner: string | null) => req<ScoutConfigView>('GET', `/api/scout/config${q({ owner })}`),
  scoutPreview: (owner: string, config: ScoutConfig) => req<Preview>('POST', '/api/scout/preview', { owner, config }),
  scoutSave: (owner: string, config: ScoutConfig, note: string) =>
    req<{ version: number; changes: Array<{ account_id: string; old_colour: string; new_colour: string }> }>('PUT', '/api/scout/config', { owner, config, note }),
  scoutPrompt: (config: ScoutConfig) => req<{ prompt: string; prompt_version: string }>('POST', '/api/scout/prompt', { config }),
  labDemo: () => req<{ account: Record<string, unknown> & { name: string }; items: LabItemIn[]; remit_instruction: string }>('GET', '/api/lab/demo'),
  labRun: (b: { owner: string | null; account: Record<string, unknown>; items: LabItemIn[]; custom_instructions?: string; mode: string; config?: ScoutConfig }) =>
    req<LabResult>('POST', '/api/lab/run', b),
  audit: () => req<Record<string, Array<Record<string, unknown>>>>('GET', '/api/audit'),
  pko: () => req<Record<string, unknown>>('GET', '/api/pko'),
  pkoReplay: () => req<Record<string, unknown>>('POST', '/api/pko/replay'),
  chat: (message: string, thread_id: string | null, owner: string | null) =>
    req<ChatReply>('POST', '/api/chat', { message, thread_id, owner }),
}

// ------------------------------------------------------------------ formatting helpers

export const COLOUR_LABEL: Record<string, string> = { red: 'Red', yellow: 'Yellow', green: 'Green', pending: 'Pending' }
export const SOURCE_TYPE_LABEL: Record<string, string> = {
  earnings: 'Earnings', filing: 'Regulatory filing', press_release: 'Press release', job_ad: 'Job ad',
  procurement: 'Procurement notice', regulatory: 'Regulator decision', linkedin: 'LinkedIn alert', news: 'News / wire', other: 'Other',
}
export const USE_CASE_LABEL: Record<string, string> = {
  crm: 'CRM', workflow_automation: 'Workflow automation', no_code: 'No-code', customer_service: 'Customer service',
  onboarding: 'Onboarding', loan_origination: 'Loan origination', loan_servicing: 'Loan servicing',
  internal_service: 'Internal service', none: '—',
}
export const fmtDate = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' }) : '—'
export const fmtDay = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', timeZone: 'UTC' }) : '—'
export const fmtDateTime = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'UTC' }) + ' UTC' : '—'
export const initials = (name: string) => name.replace(/Demo Bank/, '').trim().split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase()
