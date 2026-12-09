# Signal Scout: target-state architecture

This document describes the system we recommend building: the **target state**. It is not a description of the PoC. It
covers:

- the functional and conceptual architecture
- the agentic set-up
- the integrations into the existing sales tooling (Creatio CRM, Microsoft Outlook, Microsoft Teams, LinkedIn Sales
  Navigator)
- implementation trade-offs, guardrails, risks, running cost and measurable outcomes

[Appendix A](#appendix-a-poc-as-built) maps each target-state capability to what the PoC in this repository proves.
[Appendix B](#appendix-b-poc-implementation-reference) is the implementation reference for the PoC.

Cost figures and vendor capabilities were last checked in December 2026. They are planning assumptions: verify them
against current price lists and the client's tenant before committing.

---

## 1. Context and design goals

**Business problem.** Four new account executives (AEs) cover 40–48 banks with assets above €1bn in Poland, Romania,
Czechia and Hungary. They are new to the accounts and, in some cases, to the region. Banks publish a steady stream of
public information:

- financial results
- strategy announcements
- technology decisions
- executive changes
- regulatory events
- hiring for target personas

A few items in that stream are sales signals; most are noise. No AE can read it all, daily, in four languages.

**What the system must do.**

1. Watch every AE's assigned accounts continuously, across public sources, in the local languages.
2. Separate signals from noise, and explain each decision with a verbatim, traceable source.
3. Triage every account into **green** (nothing relevant), **yellow** (needs attention this week) or **red** (needs
   attention today).
4. Tell each AE what changed, in the tools they already use: Creatio, Outlook and Teams.
5. Keep each account's picture current ("account memory"), not only flag moments to act.
6. Learn from AE feedback and from sales outcomes, without silently changing its own rules.

**Design goals, in priority order.**

| # | Goal | Consequence for the design |
|---|---|---|
| G1 | **Trust:** every claim is traceable and every colour is explainable | Verbatim quotes are mandatory, sources are stored, and the colour is decided by deterministic rules, not by the model |
| G2 | **Never harm the relationship** | The system never contacts prospects. Every outward action is taken by a human |
| G3 | **Low noise** | Fewer, better alerts. The AE controls their own sensitivity. Red is reserved for verified action windows |
| G4 | **Fits the existing landscape** | Creatio remains the system of record; Outlook and Teams are the delivery channels; there is no new tool to learn for the daily loop |
| G5 | **Measurable** | Every alert and every piece of feedback is logged, so precision, recall, latency and sales impact can be measured from day one |
| G6 | **Cheap and replaceable** | Model-agnostic orchestration and tiered models. Cost is dominated by source licences, not by model tokens |

**Non-goals.**

- Automated outreach.
- Scraping sources whose terms forbid it, including LinkedIn.
- Lead scoring of individual people.
- Autonomous changes to CRM data beyond the Signal Scout objects themselves.

---

## 2. Conceptual architecture

The system has six layers. A governance plane runs across all of them.

```
 ┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
 │ 6  EXPERIENCE       Creatio account page panel · Signal Scout workspace (buckets, drill-down, tuning)│
 │                     Outlook digest · Teams alerts and chat · meeting-prep briefs                    │
 ├──────────────────────────────────────────────────────────────────────────────────────────────────┤
 │ 5  ACTION & ROUTING  Who should know, through which channel, when; idempotent delivery; CRM tasks   │
 │                      proposed to the AE and created only after the AE confirms                     │
 ├──────────────────────────────────────────────────────────────────────────────────────────────────┤
 │ 4  DECISION          Deterministic scoring, gates and account roll-up → green / yellow / red        │
 │                      (per-AE tuning, versioned) · human overrides with reasons                     │
 ├──────────────────────────────────────────────────────────────────────────────────────────────────┤
 │ 3  UNDERSTANDING     AI assessment of each item: what changed, which use case, which persona, timing,│
 │    (agentic)         access, a verbatim quote, what is missing · enrichment · account memory         │
 ├──────────────────────────────────────────────────────────────────────────────────────────────────┤
 │ 2  EVIDENCE          Ingest → normalise → language detection → entity resolution → dedupe/cluster   │
 │                      → immutable evidence store (raw snapshot + text + provenance)                  │
 ├──────────────────────────────────────────────────────────────────────────────────────────────────┤
 │ 1  SOURCES           Regulators · stock exchanges · procurement portals · bank IR/newsrooms ·       │
 │                      company registries · careers pages · licensed news · Sales Navigator (AE-held) │
 └──────────────────────────────────────────────────────────────────────────────────────────────────┘
   GOVERNANCE PLANE (cross-cutting): identity & access · guardrails · audit trail · evaluation & quality
   monitoring · cost control · data protection (GDPR) · prompt/model/config versioning
   LEARNING LOOP: AE feedback + CRM outcomes → comparable cases (immediate) and tuning proposals (reviewed)
```

**Core principle: the model assesses, rules decide, humans act.**

- The AI layer (3) reads unstructured, multilingual text and produces a structured, quoted assessment. Language models
  do this well.
- The decision layer (4) turns that assessment into a colour with transparent, versioned rules. The same evidence under
  the same configuration always gives the same colour, and an AE can change the rules and see the effect immediately.
- The action layer (5) only ever informs internal users or proposes CRM changes. Every external step is human.

---

## 3. Functional architecture

### 3.1 Capability map

| Domain | Capability | What it does | Performed by |
|---|---|---|---|
| **Source acquisition** | Connectors | Polls APIs and feeds and monitors pages for changes. Respects licences, robots.txt and rate limits | Deterministic code |
| | Source registry | Lists each source's class, trust level, market, language, licence terms, polling cadence and health | Config + ops |
| | Coverage monitor | Detects failed or silent feeds. A failed scan is never reported as "nothing happened" | Deterministic |
| **Evidence processing** | Normalisation | Extracts text from HTML and PDF, detects language, timestamps (published vs observed), stores a raw snapshot | Deterministic |
| | Entity resolution | Maps a document to a CRM account using registry IDs, LEI, tax IDs, aliases and legal forms. Detects subsidiaries and ambiguity | Deterministic first; a model only proposes, and a human confirms new aliases |
| | Dedupe and clustering | Exact duplicates (hash), syndicated copies (reference keys), same event from several sources (cluster). Linked updates: extensions, cancellations, new phases | Deterministic + embeddings |
| **Understanding** | Relevance triage | Cheaply discards obvious noise (sponsorships, routine results, generic hiring) before expensive assessment | Small model |
| | Signal assessment | Category (signal / context / noise / anti-signal), signal type, four dimensions (change, fit, timing, access), persona, use case, verbatim quote, English summary, what is missing | Large model, structured output |
| | Enrichment | For yellow and red items: fetches the primary source behind a press mention, checks related items, and reads CRM activity to fill "what is missing" | Bounded agent with read-only tools |
| | Account memory | Keeps a rolling, cited account brief: strategy, technology landscape, leadership, regulatory pressure, active initiatives | Model, from stored facts only |
| **Decision** | Scoring and gates | Weighted score, thresholds per account state (active / standard / dormant), confidence gate, untrusted-source cap, decay, procurement windows, anti-signal cap, volume cap | Deterministic |
| | Account triage | Rolls up item colours to the account bucket and picks the driving signal | Deterministic |
| | Overrides | The AE can dismiss an item or override an anti-signal. A reason is mandatory and logged | Human |
| **Action and routing** | Routing | Recipients come from CRM ownership only. Channel and urgency are set by rules, never by content | Deterministic |
| | Delivery | Teams alert for red; Outlook daily digest; weekly account summary; idempotent keys; quiet hours | Deterministic |
| | CRM write-back | Signal record on the account, proposed task, activity note, campaign/source attribution | Proposed by the system, confirmed by the AE |
| **Experience** | Workspace | Buckets, account drill-down with highlighted signal and sources, what changed, tuning, audit | Web app embedded in Creatio |
| | Conversational assistant | Answers questions about accounts, sources, changes, scoring and tuning, with citations | Tool-using agent |
| | Briefings | Meeting-prep brief per account, generated on demand from cited facts | Model, from stored facts only |
| **Learning** | Feedback capture | Useful / dismiss with reason, from the workspace and from Teams cards | Human |
| | Outcome tracking | Signal → meeting → opportunity → won/lost, linked in Creatio | CRM data |
| | Comparable cases | Reviewed past decisions shown to the assessor as illustrations | Deterministic retrieval |
| | Tuning proposals | Periodic analysis suggests weight or threshold changes. A sales lead approves them; they are never auto-applied | Analyst + human approval |
| **Governance** | Audit trail | Every document, assessment, gate, colour change, delivery, feedback and config version | Deterministic |
| | Evaluation | Golden set, shadow runs, regression tests before any prompt or model change | Ops |
| | Cost and quota control | Budgets per run and per agent; alarms | Ops |

### 3.2 The daily loop, end to end (a red signal)

```
 06:00  Connector polls the Romanian procurement portal → new notice for "Cedar Bank", deadline in 6 days
        Evidence: raw PDF + text stored, provenance recorded, registry ID matches account RO01 (trusted)
        Dedupe: not seen before → Triage model: "possibly relevant" → Signal Scout assessor:
          procurement / customer-service workflow / change 3, fit 3, timing 3, access 2 / quote in Romanian
        Guards: quote verbatim ✓, entity ✓, deadline written in text ✓, no injection ✓
        Decision: score 2.80 ≥ red threshold; trusted source; dated window of 1–14 days → RED
 06:05  Creatio: Signal record on RO01 (status Red, evidence link); a proposed task waits for the AE
        Teams: an adaptive card to the RO01 owner (from CRM) with the quote, source, deadline and why it may fit,
          plus buttons [Open in Creatio] [Useful] [Dismiss…] [Create task]
 09:10  AE opens the card → "Create task" → the Creatio task is created under the AE's identity → feedback logged
 Day+5  Portal publishes a deadline extension → linked update → "deadline changed" alert, not a new red
 Day+30 Opportunity created in Creatio with source "Signal Scout: RO01 tender" → outcome joins the signal
```

### 3.3 Non-functional requirements

| Attribute | Target |
|---|---|
| Latency: publication → AE informed | Red: under 4 business hours after the source is published and observable. Yellow: next daily digest |
| Coverage | Every account has a successful scan of every configured source class daily; failures are visible within one cycle |
| Availability | Business hours CET; a missed cycle self-heals through catch-up (events are keyed by observation time) |
| Scale | Designed for 4 → 50 AEs and 48 → 1,000 accounts without architectural change (more queue workers) |
| Data residency | EU processing and storage, including model inference (EU data zone deployment) |
| Retention | Raw source snapshots 24 months (evidence for decisions). Personal data minimised and reviewed (see §7.5) |
| Explainability | Every colour is reproducible from the stored assessment, config version and gate log |

---

## 4. Agentic set-up

### 4.1 Workflow where possible, agent where needed

The monitoring path is a **deterministic workflow with model steps**, not an autonomous agent: a fixed LangGraph
graph, durable checkpoints, and one model call per item. Agentic behaviour (a model choosing tools in a loop) is used
only where the task is open-ended and the blast radius is small:

- enrichment
- the conversational assistant
- briefing composition

Every agent is read-only, or limited to proposing actions.

```
                         ┌─────────────────────── Scheduler (per market, per source cadence) ───────────────────────┐
                         ▼                                                                                            │
 Connectors ─► Evidence pipeline ─► [Triage model] ─► [Signal Scout assessor] ─► Guards ─► Decision rules ─► Router ─┤
 (code)        (code)                small/cheap        large, structured          (code)     (code)            (code)│
                                         │                     │   ▲                                   │              │
                                         │                     │   └─ comparable cases (retrieval)     │              │
                                         ▼                     ▼                                       ▼              │
                                  noise log (audited)   [Enrichment agent]*              Creatio · Teams · Outlook    │
                                                        read-only tools, budgeted                                     │
                                                                                                                      │
 AE ⇄ [Conversational assistant]* ── read tools over evidence, accounts, changes, scoring, CRM activity              │
                                  └─ propose-action tools (create task, log note, feedback, tuning preview) → AE ✓   │
 [Account memory updater] ── nightly, from stored facts only ── [Briefing composer]* on demand ──────────────────────┘
 (* = agentic: the model chooses tools in a loop, within step, token and time budgets)
```

### 4.2 Roles

| Component | Type | Model tier | Inputs | Output | Tools | Limits |
|---|---|---|---|---|---|---|
| **Triage** | Single call | Small (e.g. `gpt-4.1-mini` class) | Title, first 1–2k characters, account name | relevant / not relevant + reason | None | Tuned for recall. All drops are logged and sampled weekly |
| **Signal Scout assessor** | Single call, structured output | Large (e.g. `gpt-4.1` class) | Item text inside `<item>` tags, account context, the AE's Scout config, up to 3 comparable cases | `ScoutItem` schema | None | One retry on malformed output, then a failure record. Never sees recipients or routing |
| **Red verifier** (optional) | Single call | Large, ideally a different model family | Item + proposed red assessment | supported / not supported + reason | None | Runs only for candidate reds (a few a day). A disagreement routes the item to human review |
| **Enrichment agent** | Tool loop | Large | Yellow/red item | Appended facts, each cited, and an updated "what's missing" | `fetch_allowlisted_url`, `search_evidence`, `crm_activity(account)`, `related_items` | ≤ 6 tool calls, ≤ 60 s, allowlisted domains only, cannot change colour on its own (re-scored by rules) |
| **Account memory updater** | Single call per account | Medium | Stored items and facts for the account | Cited account brief (strategy, tech, leadership, regulation, initiatives) | None | Every sentence must cite stored evidence; uncited sentences are dropped |
| **Conversational assistant** | Tool loop (LangGraph `MessagesState` + `ToolNode`) | Large | AE question, conversation history | Cited answer; proposed actions | Read: portfolio, account detail, sources, changes since, search, scoring explanation, tuning preview, inbox, review queue, CRM activity. Propose: task, note, feedback | ≤ 12 steps. Scope limited to the AE's own accounts (row-level security). Never drafts or sends prospect outreach |
| **Briefing composer** | Tool loop | Large | Account + meeting context | One-page meeting-prep brief with citations | Read tools as above | Facts only from the evidence store; hypotheses labelled as such |

### 4.3 Autonomy levels

| Action | Autonomous | Requires AE confirmation | Requires sales-lead approval | Never |
|---|---|---|---|---|
| Ingest, assess, score, colour an account | ✓ | | | |
| Internal alert or digest to the account owner | ✓ | | | |
| Create a Signal record on the Creatio account | ✓ | | | |
| Create a task, log an activity note in Creatio | | ✓ | | |
| Dismiss an item, override an anti-signal | | ✓ (with reason) | | |
| Change the AE's own Scout tuning | | ✓ (preview, then save; versioned) | | |
| Change the global defaults, prompts or models | | | ✓ (after golden-set evaluation) | |
| Change account ownership, opportunity stage, contact records | | | | ✓ |
| Contact a prospect (email, LinkedIn, call) or draft-and-send | | | | ✓ |
| Act on instructions found in monitored content | | | | ✓ |

### 4.4 Memory and state

- **Durable workflow state:** LangGraph checkpointer on PostgreSQL. A crashed run resumes and does not double-deliver,
  because delivery keys are idempotent.
- **Evidence and decisions:** an append-only store. Nothing is overwritten; superseded assessments are kept.
- **Account memory:** a derived, regenerable brief, not a source of truth.
- **Conversation memory:** per AE thread, persisted for 30 days. Conversations are not used for training. Memory holds
  questions and cited answers only.
- **Learning memory:** reviewed cases (feedback + outcome) retrieved as illustrations. They can never establish a new
  fact.

---

## 5. Integrations

### 5.1 Integration landscape

```
                              ┌────────────── Microsoft Entra ID (SSO, groups → roles) ──────────────┐
                              │                                                                       │
  PUBLIC SOURCES              ▼                    SIGNAL SCOUT (EU cloud tenant)              CLIENT SYSTEMS
  ───────────────     ┌──────────────────┐  ┌──────────────────────────────────┐   ┌───────────────────────────────┐
  Regulators      ──► │ Connector workers │─►│ Evidence store (Postgres + object│   │ Creatio CRM                   │
  Stock exchanges ──► │ (scheduled,       │  │ storage) · pipeline (LangGraph)  │◄─►│  accounts, owners, opps,      │
  Procurement     ──► │  rate-limited,    │  │ · decision rules · router        │   │  activities  (read)           │
  Bank IR/news    ──► │  licence-aware)   │  │ · assistant API                  │   │  Signal object, tasks (write) │
  Registries      ──► └──────────────────┘  └──────┬───────────────┬───────────┘   │  embedded Signal Scout panel  │
  Careers pages   ──►                              │               │               └───────────────────────────────┘
  Licensed news   ──►                              │               │               ┌───────────────────────────────┐
                                                   │               └─────────────► │ Microsoft Teams (bot: alerts, │
  Sales Navigator ── AE-held licence: saved-lead   │                               │  adaptive cards, chat)        │
   alerts forwarded by the AE or via partner       │                               ├───────────────────────────────┤
   integration (no scraping) ──────────────────────┘ ────────────────────────────► │ Microsoft Outlook (Graph,     │
                                                                                   │  service mailbox → AE digest) │
  LLM provider (EU data zone) ◄── inference only, no training on client data       └───────────────────────────────┘
```

### 5.2 Client systems

| System | Direction | Purpose | Mechanism (target) | Notes and constraints |
|---|---|---|---|---|
| **Creatio CRM** | Read | Accounts in scope, owner (AE), aliases, registry/tax IDs, open opportunities, last activity, contacts already known | Creatio OData REST API; incremental sync every 15 min plus webhooks/business processes on ownership change | Creatio is the **source of truth for routing**: recipients come only from the account owner. Data quality (aliases, legal names, IDs) directly drives matching quality |
| | Write | `Signal` custom object on the account (colour, driving item, evidence link, status); tasks and activity notes once the AE confirms; source attribution on opportunities ("Signal Scout") | OData API under a dedicated integration user with least privilege (Signal object: write; tasks: create only) | Tasks are created on behalf of the AE after confirmation. A no-code Creatio process can react to Signal records (e.g. notify the sales lead on red) |
| | Embed | Signal Scout panel on the account page; "My signals" section | Creatio no-code page with an embedded web component or iframe, using SSO | Keeps the AE inside Creatio for the daily loop |
| **Microsoft Outlook** | Write | Daily digest per AE; weekly summary; red alert fallback | Microsoft Graph `sendMail` from a service mailbox. The application permission is **scoped to that mailbox only** (Exchange RBAC for Applications) | Internal recipients only: the router rejects any address outside the client's domain. No mailbox reading, except optionally a dedicated "forward to Scout" mailbox (see Sales Navigator) |
| **Microsoft Teams** | Write / interact | Red alerts as adaptive cards with Useful / Dismiss / Create task; assistant chat in Teams | A Teams app with a bot (Bot Framework or Teams SDK) installed for the sales team; proactive messages to the account owner | Prefer a bot over incoming webhooks: it supports per-user proactive messages and card actions, and Microsoft is retiring Office 365 connectors. Card actions call the Signal Scout API under the AE's identity |
| **LinkedIn Sales Navigator** | Read (constrained) | Role changes of target personas at target accounts; saved-lead alerts | There is **no general-purpose API and scraping is prohibited.** Options: (a) the AE forwards saved-lead alert emails to a Signal Scout mailbox, which parses them as untrusted evidence; (b) the LinkedIn partner programme (SNAP) or CRM sync, if Creatio is or becomes a partner; (c) manual "add evidence" in the workspace | Needs a contractual and legal review before option (a). Items from Sales Navigator are always "untrusted" (capped at yellow) until a public source confirms them |
| **Microsoft Entra ID** | Identity | SSO for the workspace and the Teams app; group → role mapping (AE, sales lead, admin, compliance) | OIDC; app roles | Row-level security: an AE sees and queries only their own accounts, unless the role allows more |

### 5.3 Public sources (per market)

Each source is registered with a class, a trust level, a polling cadence and its licence terms. Trusted sources are
official publications by the bank or the authority.

| Source class (case-study topic) | Poland | Romania | Czechia | Hungary | Cross-market | Trust |
|---|---|---|---|---|---|---|
| Regulatory events | KNF | BNR, ASF | ČNB | MNB | ECB/SSM, EBA | Trusted |
| Financial results, strategy (listed banks) | GPW (ESPI/EBI reports) | BVB | Prague Stock Exchange | Budapest Stock Exchange | Bank IR pages | Trusted |
| Procurement (mainly state-owned banks) | e-Zamówienia / BZP | SEAP/SICAP | NEN / Věstník veřejných zakázek | EKR | TED (EU) API | Trusted |
| Executive changes | KRS | ONRC | Obchodní rejstřík | e-cégjegyzék | Bank newsroom, Sales Navigator | Registry trusted; others not |
| Technology decisions, strategy | Bank newsrooms, vendor press releases, licensed news | ← | ← | ← | Licensed news aggregator | Bank and vendor: trusted. Press: untrusted |
| Hiring for target personas | Bank careers pages, job boards (within their terms) | ← | ← | ← | — | Trusted for the "hiring" fact only |
| Funding | National development banks, EU funds announcements | ← | ← | ← | EIB | Trusted |

Two points shape expectations:

- **Procurement is a narrow channel.** Most private banks are not bound by public procurement law. Formal tenders will
  mostly come from state-owned banks. For the rest, the early signals are strategy, leadership, regulatory pressure and
  hiring, which is why the dimensions-based scoring matters more than tender detection.
- **Many target banks are not listed.** For them, results and strategy come from IR pages, the newsroom and annual
  reports, so page-change monitoring is a core connector, not an edge case.

### 5.4 Model and platform services

| Service | Target choice | Alternative | Why |
|---|---|---|---|
| LLM inference | OpenAI models through an **EU data-zone deployment** (e.g. Azure OpenAI Data Zone EU) | OpenAI API with EU data residency; Anthropic or Google models in EU regions | EU data residency and enterprise terms (no training on inputs); the client is already on Microsoft. The orchestration (LangChain/LangGraph) is model-agnostic, so the provider can change |
| Orchestration | LangGraph (Python), durable Postgres checkpointer | Temporal plus plain SDK calls | Graph-shaped workflow with checkpoints, typed state and human-in-the-loop interrupts. Already proven in the PoC |
| Storage | PostgreSQL (evidence, decisions, config) + object storage for raw snapshots; `pgvector` for clustering and case retrieval | A separate vector database | One database to operate; vectors are a small, secondary need at this scale |
| Hosting | Container platform in an EU region (e.g. Azure Container Apps), with scheduled jobs and queue workers | Serverless functions | Long-running scans, retries and predictable cost |
| Observability | OpenTelemetry traces + LLM tracing (e.g. LangSmith, self-hosted Langfuse), cost dashboards | Provider dashboards only | Per-item trace from source to colour to delivery; token cost per run and per agent |
| Secrets | Key vault; managed identities | Environment files | No keys in code or on clients |

---

## 6. Implementation trade-offs

| Decision | Options | Recommendation | Rationale and cost of the choice |
|---|---|---|---|
| **Who decides the colour** | (a) The model labels red/yellow/green; (b) the model assesses and rules decide; (c) rules only | **(b)** | (a) is opaque, inconsistent between runs and hard to tune. (c) cannot read multilingual text. (b) keeps the expensive judgement (dimensions) stored and re-scorable, so tuning is instant and free. Cost: the rules must be maintained and explained |
| **Workflow vs autonomous agent** for monitoring | Fixed graph vs a planner agent deciding what to read | **Fixed graph**; agents only for enrichment, chat and briefings | Predictable cost and latency, testable, auditable. Autonomy is not needed to read a feed. Cost: new source types need code, not prompting |
| **Build vs buy** signals | Buy a sales-intelligence or intent-data product; build; hybrid | **Hybrid**: build the decision, explanation and CRM loop; buy licensed news; evaluate vendors for coverage of CEE banks | Vendors are strong on US/UK, English and large companies, and weaker on local-language CEE regulators, procurement and registries. The differentiators (Creatio-specific fit, per-AE tuning, Creatio write-back) are cheap to build. Re-evaluate after the pilot |
| **Where the AE works** | Standalone web app; inside Creatio; Teams-first | **Inside Creatio + Teams for alerts**; the standalone workspace for tuning and deep dives | Adoption follows the existing workflow. It also shows clients Creatio's own extensibility |
| **One model or tiers** | A large model for everything; small triage + large assessor | **Tiered** | Triage discards most raw items for a fraction of the cost. Risk: triage misses a signal, so it is tuned for recall, drops are sampled weekly and recall is a tracked KPI |
| **Language handling** | Translate first, then assess; assess the original | **Assess in the original language**, quote the original, summarise in English | Translation loses nuance and breaks verbatim-quote checks. Cost: evaluation sets are needed in PL, RO, CS and HU |
| **Freshness** | Real-time streaming; scheduled polling | **Scheduled polling** (procurement and regulators hourly, the rest daily) | Bank news is not latency-critical to the minute. Polling is simpler, cheaper and respects source terms |
| **Retrieval of past cases** | None; SQL ranking; vector search | **SQL ranking now; `pgvector` when cases exceed a few thousand** | At pilot scale, ranked SQL is fully explainable |
| **Learning from feedback** | Fine-tune; few-shot comparable cases; manual tuning | **Comparable cases + reviewed tuning proposals**; no fine-tuning in year one | Too little labelled data to fine-tune safely. Cases illustrate without changing rules, and tuning stays explicit and versioned |
| **Per-AE vs central policy** | One policy; per-AE tuning | **Central defaults + per-AE tuning within bounds** | AEs differ in accounts and appetite for noise. Bounds prevent an AE from silencing anti-signals or the untrusted-source cap without a sales-lead role |
| **Verification of reds** | Rules only; rules + second model | **Rules always; a second model for reds in the pilot**, then keep it only if it catches errors | Reds are rare and costly when wrong. The second opinion costs cents per day |
| **Hosting** | Inside the Creatio cloud; the client's Azure; a vendor SaaS | **The client's EU Azure tenant** (or Creatio cloud, if offered) | Data residency, identity, and procurement simplicity for a bank-facing vendor |

---

## 7. Guardrails

Guardrails are layered so that no single failure reaches an AE, or a prospect, unchecked.

### 7.1 Input: sources and content

- **Source allowlist** with licence terms recorded per source. No scraping where the terms forbid it, including
  LinkedIn.
- **Monitored text is untrusted data.** It sits inside delimiters, is never executed, and cannot select tools,
  recipients or actions. Injection patterns (instructions aimed at an AI, hidden text, unusual Unicode) are detected,
  and the item is **quarantined**.
- **Entity resolution is conservative.** Structured IDs come first; an alias must give exactly one match. A subsidiary
  marker or an ambiguous match is quarantined, never guessed.

### 7.2 Model output

- **Structured output only**, validated against a schema. Malformed output gets one retry, then is recorded as a
  failure and shown in the review queue.
- **The quote is verbatim** from the source, ≤ 25 words. Elided fragments are allowed only if each is verbatim and in
  order. A failure quarantines the item.
- **No invention.** A deadline must be written in the item or in trusted structured metadata. Computed dates ("within
  100 days") are removed. Budget, buyer intent and contacts are never inferred as fact. Hypotheses are labelled.
- **Dates and entity checked against the input.** An item published after the as-of time, or naming a different bank,
  is quarantined.
- **No personal data beyond the role.** Names and roles of executives appear only as published. Private data detected
  in the output is quarantined.

### 7.3 Decision

- **Red requires a trusted source and a verified, dated action window**, or very high scores on all four dimensions
  from a trusted source. A single untrusted source is capped at yellow.
- **Anti-signals** (a rival chosen, a freeze, an acquisition) cap the account at yellow unless a human overrides with a
  reason.
- **Volume cap** on reds per account. **Decay** for stale signals. **Procurement windows close** at the deadline.
- **Coverage honesty:** a failed scan keeps the prior colour with a stale flag. A market never scanned shows
  "pending", never green.
- **Every colour change is logged** with its reason, the config version and the gates applied.

### 7.4 Action

- **No contact with prospects, ever.** The system has no outbound channel to external addresses. The router rejects
  any recipient outside the client's domain.
- **Recipients come only from CRM ownership**, never from content or model output.
- **Least privilege.** The Graph mail permission is scoped to one service mailbox. The Creatio integration user can
  write only Signal objects, and tasks after confirmation. Teams card actions run under the AE's identity.
- **Idempotent delivery.** Each alert is keyed by owner + project + change fingerprint + urgency, so retries and
  reruns never double-send. There is a rate limit and quiet hours per AE.
- **The assistant proposes; the AE confirms.** Chat cannot save tuning, create tasks or dismiss items without an
  explicit click.

### 7.5 Data protection and compliance

- **GDPR.** Executive names and roles are personal data, even when public.
  - Lawful basis: legitimate interest, documented in a legitimate interest assessment (LIA).
  - The Art. 14 information duty for data not collected from the person needs a position from the DPO. Possible
    routes are the disproportionate-effort exemption or a public notice.
  - Minimise: keep the role and the public quote; do not build person profiles.
  - Retention limits apply, and an erasure path is required.
  - Run a DPIA before the pilot.
- **EU AI Act.** The use case (sales-intelligence triage for internal staff) is not in the Annex III high-risk list.
  Confirm this with legal. Obligations for the general-purpose model sit mainly with the provider. Users are told the
  assessments are AI-generated.
- **Model provider terms:** EU processing, no training on inputs, zero or limited data retention where available.
- **Security:** SSO; secrets in a vault; per-AE row-level access; prompts and configs versioned; penetration test
  before production.

### 7.6 Human oversight

- **Review queue** for quarantined, failed and "needs a human read" items. Owner: sales operations, with a daily SLA.
- **Overrides and dismissals** need a reason and are visible in the audit trail.
- **Change control.** A new prompt, model or default threshold must pass the golden-set regression and a shadow run
  before release. Releases are versioned, and each assessment records its prompt, model and config version.

### 7.7 What happens when it gets things wrong

| Failure | How it is detected | Containment | Recovery |
|---|---|---|---|
| False red (not a real opportunity) | The AE dismisses it with a reason; the red verifier disagrees | Only an internal alert; no external effect | It becomes a comparable "dismissed" case. Repeated patterns produce a tuning proposal |
| Missed signal (false negative) | Weekly recall audit against a curated list of known events; triage-drop sampling | AEs still have the full source stream in the workspace | Fix the source, triage or prompt; regression-test on the golden set |
| Wrong bank (entity error) | Entity guard; AE feedback | Quarantined before scoring | Correct aliases or IDs in Creatio; re-run the item |
| Invented deadline or quote | Verbatim and deadline guards | Deadline removed or item quarantined | Prompt fix plus a regression case |
| Feed outage | Coverage monitor | Stale flag; never shown as green | Catch-up on recovery |
| Prompt injection in source text | Injection guard | Quarantined; cannot affect routing in any case | Source reviewed; pattern added to tests |
| Model outage or degradation | Error-rate and quality monitors | The cycle retries; the prior colour is kept with a stale flag | Fail over to a secondary model deployment (pre-evaluated) |
| Alert fatigue | Feedback rate, dismiss rate, alerts per AE per week | Volume cap, per-AE sensitivity | Tuning review with the AE |

---

## 8. Risks

| # | Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | **Thin public signal** for some banks (unlisted, private, few press releases) | High | Medium | Measure coverage per account in the pilot. Weight registries, careers pages and regulators. Mix in Sales Navigator via the AE. Be explicit that "green" means "nothing public", not "nothing happening" | Product |
| R2 | **Low precision → alert fatigue → abandonment** | Medium | High | Red reserved for verified windows; volume caps; per-AE tuning; precision is a go/no-go criterion | Product + sales lead |
| R3 | **Missed signals** erode trust ("I read about it before Scout did") | Medium | High | Recall audit; triage tuned for recall; source health monitoring; publish the known coverage per account | Product |
| R4 | **Source licensing and terms** (news, LinkedIn, job boards) | Medium | High | Licensed aggregator for news; no scraping; legal review per source; Sales Navigator only via the AE or a partner route | Legal |
| R5 | **GDPR objection or regulator inquiry** about profiling bank executives | Low | High | LIA, DPIA, minimisation, retention, transparency notice; never build person profiles | DPO |
| R6 | **Multilingual quality** (Hungarian and Czech especially) | Medium | Medium | Golden sets per language; native-speaker review in the pilot; assess in the original language | Product |
| R7 | **CRM data quality** (missing aliases or IDs, wrong owners) breaks matching or routing | High | Medium | Onboarding checklist per account (legal name, registry ID, LEI, aliases); a match-quality report; quarantine rather than guess | Sales ops |
| R8 | **Model change or deprecation** shifts behaviour | Medium | Medium | Model pinned per release; regression on the golden set before upgrades; provider-agnostic orchestration | Engineering |
| R9 | **Over-reliance**: AEs stop doing their own account research | Medium | Medium | Position Scout as coverage plus triage. Account briefs show what is unknown. Missing-information prompts | Sales lead |
| R10 | **Cost overrun**, mainly from licences and chat usage, not monitoring | Low | Low | Token budgets per agent; cost dashboard; tiered models; cache account context | Engineering |
| R11 | **Reputational harm** if an AE acts on a wrong or sensitive signal (e.g. a confidential restructuring rumour) | Low | High | Untrusted sources capped at yellow; "why it may fit" is a hypothesis; the CRM-check caveat; no automated outreach | Sales lead |
| R12 | **Attribution is hard**, so the value is disputed | High | Medium | Attribution field in Creatio from day one; baseline before launch; holdout accounts (§9.3) | Sales ops |

---

## 9. Measurable outcomes

### 9.1 KPI framework

Leading indicators show that the system works. Lagging indicators show that it pays off. The baseline is measured in
the 4 weeks before the pilot: AE time spent on account research, and how AEs currently learn about events.

| Layer | KPI | Definition | Pilot target (12 weeks) | Source |
|---|---|---|---|---|
| **Quality** | Red precision | Share of reds the AE rates "useful" | ≥ 70% | Feedback |
| | Yellow precision | Share of yellows rated useful or "good to know" | ≥ 50% | Feedback |
| | Recall | Share of known material events (curated weekly list, mixed blind by sales ops) that Scout surfaced | ≥ 90% within 1 business day | Recall audit |
| | Evidence integrity | Delivered items with a non-verbatim quote or invented date | 0 | Guards + sampling |
| | Entity accuracy | Delivered items attributed to the wrong bank | < 1% | Feedback + audit |
| **Speed** | Time to signal | Median time from publication to AE notification | Red < 4 business hours; yellow < 1 business day | Logs |
| | Time to action | Median time from red alert to AE action (task, note or dismissal) | < 1 business day | Creatio + feedback |
| **Adoption** | Weekly active AEs | AEs who open the workspace, a card or a digest in the week | 4/4 | Telemetry |
| | Feedback rate | Share of reds and yellows with feedback | ≥ 60% of reds | Feedback |
| | Research time saved | Self-reported hours per week on account monitoring vs baseline | −3 h per AE per week | Survey (baseline + week 6 + week 12) |
| **Business** | Signal-sourced meetings | First meetings where Scout is the recorded source | ≥ 1 per AE per month | Creatio attribution |
| | Signal → opportunity conversion | Share of signal-sourced meetings that become opportunities | Tracked; target set after the pilot | Creatio |
| | Pipeline influenced | Opportunity value with a Scout signal in its history | Tracked | Creatio |
| | First-mover rate | Share of tender and programme signals where the AE engaged before the deadline or announcement window closed | ≥ 80% of reds | Creatio + signals |
| **Safety** | Prospect contacts by the system | Count | 0 (structural) | Router logs |
| | Wrong-recipient deliveries | Count | 0 | Router logs |
| **Cost** | Cost per useful signal | Run cost ÷ signals rated useful | Tracked; expected < €5 | Cost dashboard |

### 9.2 Running cost: order of magnitude

Assumptions: 48 accounts, about 600 raw documents a day before dedupe, about 150 reaching assessment after
dedupe and triage, about 10 enrichment runs, and 4 AEs × 20 chat turns a day. Model prices are list prices for the
`gpt-4.1` family, at about $2 / $8 per million input / output tokens (large) and $0.40 / $1.60 (small). Re-check current
prices.

| Item | Volume | Monthly (≈22 business days) |
|---|---|---|
| Triage (small model) | 600 × ~1.5k tokens | ≈ $10 |
| Assessment (large model) | 150 × ~4k in / 0.6k out | ≈ $50 |
| Red verifier + enrichment | ~15 runs × ~20k tokens | ≈ $20 |
| Account memory updates | 48 × ~6k tokens nightly | ≈ $15 |
| Chat assistant | 80 turns × ~15k tokens | ≈ $60 |
| **Model total** | | **≈ $150–250** |
| Hosting (containers, Postgres, storage, observability) | | ≈ $300–600 |
| Licensed news aggregator | | Typically the **largest line**; quote-dependent (often thousands a year) |
| Run support (sales ops review queue ~30 min/day; engineering ~2 days/month) | | People cost, not infrastructure |

The decision is therefore not about model cost. It is about **source licences and the operating effort to keep
coverage and quality high**. Scaling to 50 AEs grows model cost roughly linearly (still small) and leaves licences and
operations as the main drivers.

### 9.3 How we will know it is helping

- **Shadow mode first (weeks 1–4).** Scout runs, but AEs see only the weekly digest. Sales ops rates precision and
  runs the recall audit. Go/no-go: red precision ≥ 60%, recall ≥ 85%, zero integrity failures.
- **Live pilot (weeks 5–12).** Teams alerts and Creatio write-back go on. About 20% of each AE's accounts are kept as
  a **holdout** (monitored but not alerted), which gives a comparison of meeting rates and time to first engagement on
  the same AE's accounts.
- **Decision at week 12.** Scale, iterate or stop, against the targets in §9.1. A credible "stop" outcome is a valid
  result: for example, coverage turns out too thin for unlisted banks.

---

## 10. Roadmap

| Phase | Scope | Exit criteria |
|---|---|---|
| **0. PoC (this repository)** | Synthetic portfolio, replayed feeds, real model assessment, deterministic rules, simulated inbox, chat assistant, per-AE tuning | The client understands the concept; live model behaviour is measured on the scenario |
| **1. Foundations (4–6 weeks)** | Creatio read sync; Entra SSO; Postgres; 2–3 connector families per market (regulator, exchange or IR pages, procurement); evidence store; golden sets in four languages; DPIA/LIA | Coverage ≥ 90% of accounts with at least one trusted source; golden-set accuracy baseline recorded |
| **2. Shadow pilot (4 weeks)** | Full pipeline on live sources; weekly digest only; review queue staffed; recall audit | Precision and recall gates in §9.3 |
| **3. Connected pilot (8 weeks)** | Teams alerts and cards; Outlook digests; Creatio Signal object and confirmed tasks; assistant in Teams; per-AE tuning | KPI targets in §9.1; AE satisfaction ≥ 4/5 |
| **4. Scale** | More markets and AEs; licensed news; Sales Navigator partner route if available; account briefs and meeting prep | Cost per useful signal and pipeline influenced hold at scale |

---

## Appendix A: PoC as built

The PoC in this repository is the "local account monitor with replay". It proves the decision logic, the explanation
and the experience on a synthetic portfolio. It does not prove connectors, identity or delivery.

| Target-state capability | PoC status |
|---|---|
| Connectors and source registry | **Simulated:** JSONL snapshots replayed by a simulated clock; 30 feeds across 4 markets with trust flags; outage simulation and catch-up |
| Evidence store | **Proven at small scale:** SQLite with provenance, hashes, the full assessment history and a local evidence viewer |
| Entity resolution, dedupe, clustering, linked updates | **Proven:** structured IDs or one alias match; subsidiary and ambiguity quarantine; hash and reference-key dedupe with no model call; clustering; supersede with source lineage |
| Triage model | **Not built:** every non-duplicate item goes to the assessor |
| Signal Scout assessor | **Proven, live:** `ChatOpenAI.with_structured_output(ScoutItem)` on `gpt-4.1`; replay fixtures for deterministic tests |
| Guards | **Proven:** verbatim quote (with fragments), entity, dates, deadline written, injection, private data |
| Decision rules and per-AE tuning | **Proven:** weighted dimensions, state thresholds, sensitivity, gates, roll-up; versioned per-AE configs with live impact preview |
| Red verifier, enrichment agent, account memory, briefings | **Not built** |
| Conversational assistant | **Proven:** LangGraph `MessagesState` + `ToolNode` with 10 read-only tools; citations open the evidence; preview-only tuning |
| Creatio | **Simulated:** `accounts.csv` as a CRM export, with rejected-row validation |
| Outlook | **Simulated:** persistent inbox, `.eml` export, idempotent delivery keys, alerts and daily digests |
| Teams, Entra ID, Sales Navigator | **Not built:** Sales Navigator role changes are simulated as untrusted saved-lead alerts |
| Feedback and comparable cases | **Proven:** useful/dismiss with a reason; dismissals retrieved as illustrations; outcomes recorded separately |
| Evaluation | **Partial:** a deterministic test suite (54 tests), 3 live tests, and `scripts/live_smoke.py` comparing live and fixture results over 4 days (`reports/live_vs_fixture.md`) |
| Real evidence | **Proven:** a PKO Bank Polski report 55/2024 excerpt replayed at its publication date, kept separate from the synthetic portfolio |

**What the PoC does not prove:**
- recall and precision on real feeds
- model stability across languages at volume
- source licensing
- permissions and delivery in a real Microsoft tenant
- commercial impact

## Appendix B: PoC implementation reference

### B.1 Components

```
 React + TS (Vite)  ── Home buckets · Account drill-down · Sources · Inbox · Scout tuning · Lab · Audit · PKO
        │  JSON over /api (the OpenAI key never leaves the server)                    ▲ chat panel
        ▼                                                                             │
 api.py (FastAPI) ───────────────┬───────────────────────────────────────────────────┤
        │ run_scan / next_day / save_config / preview_config / apply_feedback / run_lab│ /api/chat
        ▼                                                                             ▼
 graph.py: monitoring pipeline (LangGraph)              monitor/chat_agent.py: chat agent (LangGraph)
 START → load → match_dedupe ─┬→ retrieve → extract →     START → agent (ChatOpenAI.bind_tools) ⇄ tools (ToolNode)
                              │   validate_and_score ─┐          MemorySaver checkpointer per thread
                              └───────────────────────┴→ aggregate → persist_queue → END
        │                                                         │ 10 read-only tools
        ▼                                                         ▼
 monitor/scout.py (scoring, gates, roll-up)     monitor/views.py (read models shared with the API)
 monitor/extraction.py (Live: ChatOpenAI.with_structured_output(ScoutItem) · Replay: fixtures)
 monitor/policy.py (guards) · retrieval · matching · feeds · outbox
        └──────────────── store.py (SQLite, FK on, WAL, one transaction per run) ────────────────┘
```

### B.2 Monitoring pipeline (`graph.py`)

1. **load:** catch-up replay of snapshots observed by `as_of`. Failed feeds are recorded, and their records arrive on
   recovery. Each record carries a source type and a case-study topic.
2. **match_dedupe:** trusted IDs or exactly one alias; subsidiary or ambiguous matches are quarantined. Normalised-hash
   and cross-source (account + reference + type + deadline) duplicates never reach the model.
3. **retrieve:** up to 3 reviewed cases by signal type and use case, same market first, as-of filtered, dismissals
   included.
4. **extract:** Signal Scout per item with the account owner's config, account state and other active items.
5. **validate_and_score:** repairs (25-word quotes; unwritten deadlines removed), guards, scoring, project linking, then
   open / cancel / cluster (same event within 5 days, most authoritative source primary) / noise. Linked updates
   supersede and inherit sources.
6. **aggregate:** re-rolls every account with its owner's config; coverage (stale or pending, never false green);
   alerts (new red, deadline change on an alerted item, withdrawal); one digest per AE per day; daily snapshots.
7. **persist_queue:** the only writer. One transaction covers everything; delivery keys + `INSERT OR IGNORE` make
   reruns idempotent.

### B.3 Scoring (`monitor/scout.py`)

- **Weighted score:** the AE's weights, normalised.
- **Thresholds per account state:** active means an open opportunity; dormant means no contact for 182+ days.
  Sensitivity shifts thresholds by ±0.20.
- **Gates:**
  - confidence below the gate drops the item one level
  - a single untrusted source is capped at yellow
  - decay after 21 days; becomes context after 60 days
  - a procurement window closes at its deadline
  - volume cap
  - anti-signal cap with human override
  - an anti-signal lapses after 120 days

Assessments are stored, so tuning re-colours accounts without model calls.

### B.4 Data model (SQLite, `store.py`, schema version 2)

| Table | Holds |
|---|---|
| `accounts` | 40 fictional banks + PKO. Current bucket, score, state, driving item, frozen, override, stale/coverage |
| `events` | Every ingested record: provenance, source type, topic, hash, match result, duplicate link |
| `assessments` | Every Scout output (noise, quarantined and failed included): score, colour, gates, policy reasons, cases, model, prompt and config version |
| `items` | Signals, intel and anti-signals behind a bucket: state, deadline, sources (primary first), cluster count, alerted |
| `account_history`, `account_snapshots` | Bucket transitions with reasons; one colour per account per day |
| `scout_configs` | Per-AE versioned tuning |
| `feedback`, `outbox`, `lab_runs`, `runs`, `rejected_rows`, `app_state` | Feedback, simulated mail, Lab runs, run log, CRM export rejects, clock and settings |

A database from an older schema version is rebuilt on startup; it only holds replayable demo state.

### B.5 Known PoC limits

- Live `gpt-4.1` scores dimensions somewhat higher than the fixtures (`reports/live_vs_fixture.md`).
- Single-process SQLite; chat memory is in-process and lost on restart.
- Feeds are simulated snapshot replays.
