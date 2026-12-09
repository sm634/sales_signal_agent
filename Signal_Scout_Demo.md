# Signal Scout | Four-minute live demo

Before presenting, use a test account with standard thresholds and English inputs. Save the original prompt. Use a fresh run for each test and disable real notifications. The fixtures below are fictional. Use mock ingestion with example.org URLs, not live fetching. Map the account ID to an assigned demo account. If the app requires live sources, use slide 4 instead.

## 0:00 — Ask the room
“Which of these headlines would you stop your morning for?” Show slide 1. On slide 4 switch to the PoC and run the first three records. Use today's date for the notice, yesterday for earnings and two days ago for the appointment.

| Source type | Title | Body | Mock URL |
|---|---|---|---|
| news | Danube Bank names a new CIO | The board named a new CIO. No investment mandate or timetable was announced. | https://example.org/cio |
| earnings | Quarterly earnings meet expectations | Operating costs and guidance remain unchanged. | https://example.org/results |
| procurement | Bank seeks proposals to automate loan applications | The lending operations team invites proposals for loan application workflow automation. Submissions close in 12 days. | https://example.org/tender |
| press_release | Bank freezes software purchases | All new software purchases are on hold. The freeze applies to open tenders pending review. | https://example.org/freeze |

## 0:45 — Inspect the Red alert
Open the account verdict. Point to the quote, source and deadline. Ask “What can Maya do with 12 days?” She can check bid eligibility with lending specialists. The illustrative 2.8 score assumes 3/3/3/2. Live scoring can vary.

## 1:45 — Change Maya’s remit
Append this to the configurable prompt and rerun the same three items.

> For Danube Bank, only post-approval loan servicing qualifies as a signal. Exclude origination-only tenders. Treat leadership changes without a servicing mandate as context only. Retain all evidence and suppression rules.

Expect Green with no urgent task. Show that the public evidence stayed the same. Ask which processes the audience would track.

## 2:45 — Test the exception
Restore the original prompt. Add the fourth item dated today and rerun all four. The freeze itself is Green with an anti_signal tag. The strong tender should leave the account at Yellow unless manually overridden. Check the reason before proceeding. If the live run differs, inspect confidence, tier and evidence rather than claiming the scripted result.

## 3:45 — Close
“Which mistake would cost us more here, missing the tender or chasing it during a freeze?” Return to slide 5. Reset the test configuration.
