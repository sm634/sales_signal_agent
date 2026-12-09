# Live demo run sheet: "What changed across Marta's banks, and what should she do?"

This run sheet follows the six steps on the demo slide (`docs/demo scenario creatio.pptx`), then closes on PKO Bank
Polski. It takes about six minutes.

- **Persona:** Marta Nowak, AE for Poland, with 10 banks.
- **Mode:** Replay (fixtures) for the portfolio; Live (gpt-4.1) for the PKO close and for chat.

Everything listed under **Expect** below was checked against the current build.

---

## Before the session (5 minutes, off screen)

1. Start the server from the repo root with `uvicorn api:app --port 8000`. Restart it if it was already running, so it
   picks up the latest code. Open http://localhost:8000.
2. In the top bar, click **↺ Reset** for a clean Day 0.
3. Set the AE selector to **Marta Nowak**, and the mode to **Replay (fixtures)**.
4. In the chat panel, click **New** so the conversation starts empty.
5. Optional dry run: go through the whole sequence once, then **↺ Reset** again. The Live calls (chat, PKO) take
   about 3–10 seconds each, so you will know the pace.
6. Keep a second tab open on **PKO history**. Close it again if you prefer to navigate live.

**Click plan:** **Run scan** (Day 1) → **Next day** (Day 2) → steps 2 and 3 → **Next day** (Day 3) → steps 4, 5 and 6 →
PKO.

The Day 3 click comes **before** step 4 for two reasons:
- On Day 2, tuning moves nothing for Marta. Amber's dated tender stays red even under "conservative", which is by
  design.
- On Day 3 the same click both brings in Linden (the red that tuning moves) and withdraws Amber (step 6).

You narrate the withdrawal at step 6.

---

## Step 1: Run a scan

**Do**
- On **Home**, click **Run scan**. The clock shows *Day 1 · Mon 07 Dec 2026 09:00 UTC*.
- Then click **Next day**, which moves to Day 2 · Tue 08 Dec.
- Optional: open **Sources** for 15 seconds, then return to Home.

**Expect**
- **Day 1:** Marta has 0 red, 1 yellow (**Amber Demo Bank**, 2.20: the Retail COO announces a loan-origination
  redesign) and 9 green.
- **Day 2:** Amber moves to **red, 2.80, "Lending bids close in 7 days"**. Nine banks stay green.
- The "What changed · last 3 days" strip lists Amber's move.
- **Sources** groups the feeds by the case-study information types. In the evidence stream, a syndicated copy of
  Amber's tender has the outcome *duplicate*.

**Say**
- "Every morning, Scout scans 30 feeds across four markets: regulators, results, newsrooms, procurement, careers pages
  and saved-lead alerts."
- "Most of what banks publish is noise. Results, sponsorships and routine hiring are discarded, but counted."
- "On Day 1 Amber only announces intent, so it's yellow. On Day 2 a formal tender appears, so it's red."
- "The syndicated copy of the tender never reached the model. It was recognised as a duplicate first."

---

## Step 2: Open a red

**Do**
1. Click the **Amber Demo Bank** card.
2. Click the **Score** tile, then the **Timing** tile.
3. Click **Open source ↗**, then **Close**.
4. Click the **Sources** tab, then go back to **Insights**.

**Expect**
- The chevron path runs **pending → yellow → red**.
- **Tiles:** change 3, fit 3, timing 3, access 2. Score **2.80**, confidence **0.90**. Clicking a tile shows the maths:
  weights 0.3 / 0.3 / 0.2 / 0.2.
- **Main signal (highlighted):**
  - Verbatim Polish quote: *"dostawa i wdrożenie platformy do obsługi procesu udzielania kredytów detalicznych"*
  - Source: *Demo Public Procurement & Supplier Portal (PL)*, trusted
  - Deadline **15 Dec 2026, 7 days left**
- **Why this score?** "score 2.80 vs standard thresholds red 2.40 / yellow 1.40 → red".
- **Where to start:** "Check bid eligibility with the lending specialists; the COO sponsors the programme."
- **What is missing:** "Estimated value, evaluation criteria and incumbent not stated."
- **Open source ↗** shows the full notice with the quote highlighted.
- The **Sources** tab lists the tender and also the 7 Dec newsroom announcement. Lineage is kept.
- The **FIXTURE** chip marks a Replay assessment.

**Say**
- "Every red answers four questions in under a minute: what changed, why now, who should act, and what evidence."
- "The quote is in the original language and checked word for word against the source. If the model paraphrases,
  the item is quarantined, not shown."
- "The model scores four dimensions. Python decides the colour, so it is explainable and the AE can tune it."
- "It also says what we don't know: value, criteria and incumbent. Those are hypotheses to verify, not facts."

---

## Step 3: Act on the alert

**Do**
1. Open **Inbox**, which shows Marta's mail.
2. Open **[RED] Amber Demo Bank | Lending bids close in 7 days**.
3. Download the `.eml` file.
4. Go back to Amber and click **👍 Useful**. Enter a reason, e.g. *"Bid team engaged; checking eligibility"*, and
   choose the outcome **Meeting**. Click **Save feedback**.

**Expect**
- The alert has these sections:
  - What changed
  - Why now
  - Score breakdown
  - Verbatim evidence with an evidence-viewer link
  - Deadline (7 days remaining)
  - Persona: COO
  - Where to start
  - Missing
- It ends with: **"NEXT STEP: check existing CRM activity before contacting anyone (last contact 2026-11-19, no open
  opportunity recorded). This system never contacts prospects."**
- There are also daily **[DIGEST]** messages: one red, zero yellow and nine green on Day 2.
- The toast reads: "Thanks: kept as a reviewed case for future comparisons."

**Say**
- "This is what lands in Marta's Outlook. The recipient comes only from the CRM owner field, never from the article."
- "Scout proposes the next step and the opening question. Marta decides. Nothing goes to the bank."
- "Her feedback becomes a reviewed case that Scout sees next time. It does not quietly change the rules."

> **Gap to be aware of.** The slide says "propose a task". The build proposes the *next step* ("Where to start" and
> the CRM check) but has **no "Create task" button**. Present it as: *"In the target state, this is a Teams card with
> a Create task button that writes the task to Creatio after Marta confirms."* Alternatively, the button can be
> added to the build before the session.

---

## Transition: the next morning

**Do:** on **Home**, click **Next day**. The clock moves to Day 3 · Wed 09 Dec.

**Expect**
- **Linden Demo Bank** turns **red, 2.50, "Executive change"**.
- **Amber** drops back to **green**.
- **Harbour** gets an intel item: a strategy update that stays green.
- The what-changed strip shows all three.

**Say:** "Overnight, two things happened. A new red, and something about Amber. We'll come back to Amber at the end."

---

## Step 4: Tune relevance

**Do**
1. Open **Signal Scout** in the left navigation. Marta's config shows **v0**.
2. Change **Sensitivity** from *standard* to **conservative**.
3. Read the **Now → Draft** preview.
4. Click **Discard**. Or click **Save as v1** with the note *"fewer interruptions"* to show versioning; Linden then
   stays yellow for the rest of the demo.
5. Optional: scroll down to **Signal types I care about** and **My instructions to Signal Scout**.

**Expect**
- The preview shows **Linden Demo Bank: red → yellow**, at score 2.50 against a conservative red threshold of 2.60.
  Nothing else moves.
- If saved, the toast says the rules were re-applied to stored assessments with **no new model calls**. The move also
  appears in Linden's **History** tab and in **Version history**.

**Say**
- "This is the signal definition from the Signal Scout prompt, exposed to the AE: weights, thresholds per account
  state, gates, the signal types she cares about, personas and use cases."
- "She sees exactly which banks would change colour before she saves. A leadership change with no buying window
  drops to yellow."
- "A dated tender would have stayed red. Verified windows are protected."
- "Every save is a version, so we can always explain why a bank was red last Tuesday."

---

## Step 5: Ask the assistant

**Do:** ask these questions in order in the chat panel. Then click a citation chip, which opens the evidence drawer.

1. **"What changed across my banks over the past 3 days?"**
   You can also use the **✦ Summarise changes** button on Home.
2. **"Where exactly did the Linden information come from, and what is still unknown?"**
3. **"Should I still work on the Amber tender?"**

**Expect** (checked live on gpt-4.1)
1. **Linden:** green → red (new CIO from 1 Jan 2027, with a 100-day review of customer-service processes). **Amber:**
   yellow → red → green (tender withdrawn). **Harbour:** a context update. Each line has an evidence chip. The tool chip
   shows `changes_since`.
2. A trusted press release from the Linden newsroom, 9 Dec 2026, with the Polish quote and an English gloss. Unknown:
   budget, and whether a vendor review is planned.
3. "No". The tender was withdrawn or cancelled and the account is now green. It cites the cancellation notice.

**Say**
- "The assistant only answers from Scout's own data, through read-only tools. Every fact carries a citation I can
  open."
- "It can preview a tuning change, but it can't save one or contact anyone."

---

## Step 6: Handle an update

**Do**
1. Open **Inbox** and the **[WITHDRAWN] Amber Demo Bank | Lending tender withdrawn; linked signal closed** message.
2. Open the account, then its **History** tab, then its **Audit** tab.

**Expect**
- **The withdrawal email:**
  - **What changed:** "Amber Demo Bank cancelled tender PL-2026-LOR-01 and dropped the lending redesign programme in
    its current form", plus "This withdraws the earlier alert… Stop bid preparation for it."
  - **Evidence:** the cancellation notice's own verbatim quote, *"informuje o unieważnieniu postępowania"*, with its link.
  - **Withdrawn signal (kept in history):** the original tender, with its link.
  - **Where to start:** "Ask whether the redesign is paused, re-scoped or replaced; do not chase the tender."
- **History:** pending → yellow → red → green, each step with its reason. The last reason is *"superseded:
  withdrawn/cancelled per pl-proc-PL-2026-LOR-01-cancel"*.
- **Closed or superseded** lists both the programme item and the tender item. Nothing is deleted.

**Say**
- "A withdrawal reaches everyone who received the original alert, here Marta, so nobody keeps preparing a bid that no
  longer exists."
- "The account goes back to green, but the history stays, with the evidence for every step."

---

## Close: real evidence (PKO Bank Polski)

**Do**
1. Switch the top-bar mode to **Live (gpt-4.1)**.
2. Open **PKO history** and click **Run historical replay**. It takes about 5 seconds.
3. Afterwards, switch the mode back to **Replay (fixtures)**.

**Expect**
- The replay clock is **24 Oct 2024**. The live model assesses report 55/2024 as **intel (green)**: "Management Board
  approved the group strategy for 2025-2027".
- The assessment shows model `gpt-4.1` and mode `live`.
- The official report and the strategy page are shown as **separate sources**; the strategy page is labelled
  background.
- **On today's clock**, it is archived as historical.

**Say**
- "Same pipeline, same guards, real document, live model."
- "A strategy approval with no named programme is context, not a sales trigger. Scout doesn't over-read it."
- "Everything else you saw is synthetic, so we could replay a realistic week on demand."

**Then name what remains unproven:**
- coverage and recall on real feeds
- model accuracy across Polish, Romanian, Czech and Hungarian at volume
- source licensing
- Microsoft tenant permissions and delivery
- commercial impact

---

## If something goes wrong

| Problem | Recovery |
|---|---|
| A screen looks wrong or out of order | **↺ Reset**, then **Run scan** and **Next day** to the step you need. It takes about 10 seconds; Replay is deterministic |
| Chat is slow or offline | Use **✦ Summarise changes** once. If it is still down, use the Inbox digest and the account **History** tab to make the same point |
| Live mode is unavailable (no network or key) | Run the PKO replay in **Replay**. The result and sources are the same, and the assessment is labelled as a fixture |
| An odd chat answer | Click **New** in the chat panel and ask again; each thread has its own memory |

## Backup material for questions (only if asked)

- **"What if a feed fails?"** Use the top-bar feed-outage simulator, e.g. the HU regulator, then **Next day**. The
  affected banks keep their colour with a *stale* badge and are never shown as green. Missed items arrive on recovery.
- **"Can it be fooled?"** Turn on the **Negative cases** toggle and **Next day**:
  - the prompt-injection attempt and the fabricated quote are quarantined
  - the leasing subsidiary is quarantined at the match step
  - the EU-wide rule matches no bank

  All of them are listed in **Audit & review → Review queue**.
- **"Can Marta change what counts?"** Open **Scout Lab** and **Load four-minute demo**:
  - **Run:** Red 2.8
  - **Append Maya's remit** and **Run:** Green
  - add the freeze item and **Run:** Yellow
  - tick **Manual override: ignore the anti-signal cap** and **Run:** Red
- **"Is the colour reproducible?"** In **Audit & review**, each assessment shows its model, prompt version and config
  version.
