# Signal Scout: sales signal monitor for bank prospecting (PoC)

A local proof of concept for Task 1 of the Creatio AI consultant case study. An account executive (AE) selling CRM and
workflow automation to banks in Poland, Romania, Czechia and Hungary sees each of 40 fictional banks in a **red /
yellow / green bucket**. They can drill into any bank to see the main signal and the exact source it came from. They can
ask the **Signal Scout** agent questions in a chat panel and **tune the signal definition** for their own accounts.

Under the hood:
- **Backend (Python):** FastAPI, a LangGraph monitoring pipeline, a LangGraph + LangChain tool-using chat agent on
  OpenAI (`gpt-4.1` by default), and SQLite.
- **Frontend:** React + TypeScript (Vite), laid out like `references/Example_UI.png`.
- **Contact:** it never contacts prospects; email is a simulated Outlook inbox.

> Everything in the portfolio is synthetic: banks, people, portals, regulators and `*.invalid` URLs. The only real
> evidence is a short verified excerpt of PKO Bank Polski current report 55/2024, kept in a separate historical replay.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate     # Python 3.11+ (tested on 3.13)
pip install -r requirements.txt
cp .env.example .env                                    # OPENAI_API_KEY=...  (OPENAI_MODEL defaults to gpt-4.1)
(cd frontend && npm install && npm run build)           # Node 24
uvicorn api:app --port 8000                             # open http://localhost:8000
```

Then press **Run scan** and **Next day** to replay Days 1–4.

- **Frontend dev with hot reload:** run `cd frontend && npm run dev` (port 5173, proxies `/api` to :8000).
- **Tests:** `pytest -q` runs 54 deterministic tests: Replay mode, no network. `pytest -m live` runs 3 live OpenAI
  checks.
- **Live versus fixtures over all four days:** `python scripts/live_smoke.py` writes `reports/live_vs_fixture.md`.

The OpenAI key is read only by the server. Demo state lives in `data/demo.db` (gitignored), and **↺ Reset** deletes
only that file. Without a key, everything works except the chat and Live mode, which say so rather than fall back
silently.

## What the AE sees

| Area | What it does |
|---|---|
| **Home** | Three buckets: **Red** (act within 48h, alert sent), **Yellow** (this week, in the digest), **Green** (quiet, intel only or suppressed). Each card shows score, driving signal, days to deadline, a 4-day colour trail and flags (new today, open opp, dormant, anti-signal, human read, stale). A "what changed in the last 3 days" strip sits on top. |
| **Account drill-down** | A chevron path of the bucket per day. A Verdict card and Account info. **Signal insights** shows C / F / T / A tiles (change, fit, timing, access, 0–3), score and confidence (click any tile for the maths). Below them: the **main signal highlighted**, with the verbatim original-language quote, source, deadline, "Why this score?", gates applied, where to start, persona and use case, what's missing, and the CRM check. Useful / Dismiss feedback needs a reason. An anti-signal override needs a reason. Further tabs: Sources (every source and its trust level, including earlier linked notices), History, and Audit. |
| **Signal Scout chat** (right panel) | Ask "what changed over the past 3 days?", "where did that come from?", "why is X red?", "who shouldn't I contact?", "what if I set conservative?". Every fact is cited; click a citation to open the source. Tool chips show which data it read. |
| **Sources** | Public information grouped by the case-study types: financial results, strategy, technology decisions, executive changes, regulatory events, hiring for target personas, plus procurement and funding. Shows feed health and trust, and an evidence stream recording what happened to each item (signal, intel, anti-signal, noise, duplicate, unmatched, quarantined). |
| **Inbox** | Simulated Outlook. It holds red alerts, deadline updates and withdrawals, plus one digest per AE per day. You can download each message as `.eml`, and evidence links open the local viewer. |
| **Signal Scout (tuning)** | The AE's own configuration, based on `references/sales_signifier_prompt.md`. It covers sensitivity, dimension weights, thresholds per account state (active / standard / dormant), and gates (confidence, untrusted source, volume cap, anti-signal cap, decay). It also covers the signal types the AE cares about, personas, use cases and free-text instructions. **The impact on their buckets is previewed live before saving**, and saved configs are versioned. The full rendered prompt is viewable. |
| **Scout Lab** | A sandbox for mock ingestion (the four-minute demo in `Signal_Scout_Demo.md`). Paste items for a test bank, append instructions, toggle the manual override and rerun. Runs are compared side by side. Nothing touches the portfolio or the inbox. |
| **Audit & review** | Review queue (quarantined, failed and "needs a human read" items), every assessment (noise and superseded included), bucket history, runs and coverage, feedback, tuning versions and rejected CRM rows. |
| **PKO history** | Real evidence replayed at 24 Oct 2024. There it is **intel** (a strategy with no named programme). On today's clock it is archived. The official report and the strategy page are kept as separate sources. |

Top bar: simulated clock, **Run scan**, **Next day**, **Replay (fixtures) / Live (OpenAI)**, a feed-outage simulator,
a negative-cases toggle, the AE selector and Reset.

## The four-day scenario (Replay mode, default tuning)

| Day | What arrives | Bucket outcome |
|---|---|---|
| 1 · Mon 7 Dec | Cedar **tender** due 13 Dec (RO) · Amber COO announces lending redesign (PL) · Argo new Head of Digital Onboarding (saved-lead alert, untrusted) · Oak **regulator** orders complaint-handling fix · Peak **Q3 results**: cost/income 48%→53% · Willow signs a **rival CRM** (anti-signal, open opp likely lost) · noise: repeated results, sponsorship, cashier ad | 1 red · 4 yellow · 35 green |
| 2 · Tue | Amber **tender** due 15 Dec (supersedes the programme item) · Aurora replaces core banking with "Corelink Systems", front office next (**technology**) · syndicated and mirrored copies are deduplicated without a model call · industry survey names no bank | 3 · 3 · 34 |
| 3 · Wed | Amber **cancels** the tender (withdrawal email) · Linden appoints a new **CIO** with a 100-day front-office review · Iris **hires** a CRM admin and a loan-origination BA (red only because Iris is an active opportunity) · Aspen to be **acquired** (anti-signal) · Harbour strategy update (intel) | 4 · 3 · 33 |
| 4 · Thu | Cedar **deadline extended** to 20 Dec (update email) · Beacon Head of Customer Onboarding · Silver gets **recovery-fund** SME lending money (press, untrusted) · press follow-up on Peak clustered into the same item · old Elm article resurfaced (noise) | 4 · 5 · 31 |

The **Negative cases** toggle adds:
- an EU rule naming no bank (unmatched)
- an expired tender (window closed)
- a leasing-subsidiary tender (quarantined at match)
- a prompt-injection attempt (quarantined)
- a fabricated quote (quarantined)

**Feed outage** keeps the prior bucket with a stale flag; it is never shown as green. Missed items are caught up on
recovery.

## A five-minute demo

1. **Home → Run scan → Next day ×3.** Watch the buckets and the "what changed" strip.
2. **Click Cedar Demo Bank.** Click the tiles to see the score maths. The quote is Romanian and verbatim; **Open source**
   shows it highlighted. Under **Sources**, the extension notice and the original tender are both listed.
3. **Chat:** "What changed in my accounts over the past 3 days?", then "Where exactly did the Cedar information come
   from?". Click a citation chip.
4. **Signal Scout tuning** as Marta Nowak: set **conservative**, and the preview shows Linden moving red → yellow. Save
   v1, and the move appears in History and the Audit.
5. **Scout Lab → Load four-minute demo → Run**: Red 2.8. Then **Append Maya's remit → Run**: Green. Then tick item 4 (the
   freeze) and restore the prompt → Run: Yellow, capped by the anti-signal. Tick **Manual override → Run**: Red.
6. Optionally switch to **Live (gpt-4.1)** and rerun, or open **Inbox** and download an `.eml`.

## Repository layout

```
api.py                   FastAPI: JSON API + serves frontend/dist
graph.py                 LangGraph pipeline + public operations (scan, next day, tuning, feedback, lab, PKO)
store.py                 SQLite schema, queries, seeding
monitor/
  scout.py               ScoutConfig (AE tuning), weighted scoring, gates, account roll-up, prompt rendering
  prompts/signal_scout.md  Signal Scout system prompt (adapted from references/sales_signifier_prompt.md)
  schemas.py             ScoutItem (structured model output), GraphState
  extraction.py          Live (ChatOpenAI structured output) and Replay (fixture) assessors, Lab fixtures
  policy.py              Guards: verbatim quote, entity/subsidiary, dates, deadline written, injection, private data
  chat_agent.py          Chat agent: LangGraph MessagesState + ToolNode + MemorySaver, 10 read-only tools
  views.py               Read models shared by the API and the chat tools
  feeds.py matching.py retrieval.py outbox.py clock.py seed.py
frontend/                React + TypeScript (Vite)
fixtures/                accounts.csv, feeds.json, snapshots/*.jsonl, extractions/*.json, lab/, real_evidence/
scripts/                 build_fixtures.py (single source of the scenario), live_smoke.py
tests/                   pytest suite (expected buckets in tests/expected_labels.json)
docs/ARCHITECTURE.md     target-state architecture (agents, integrations, guardrails, risks, KPIs) + PoC reference
```

## What is not proven here

- Recall and precision on real feeds.
- Live model stability across runs and languages: see `reports/live_vs_fixture.md`. On our scenario, gpt-4.1 scores
  dimensions slightly higher than the fixtures, and one account lands in a different bucket.
- Deliverability to a real Outlook or Teams tenant.
- Multi-user concurrency: this runs as a single-process demo on SQLite.
