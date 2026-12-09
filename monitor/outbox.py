"""Simulated Outlook delivery: immediate alerts and daily digests rendered as RFC 5322 .eml.

Recipients always come from the accounts table (owner_email). Nothing here sends anything externally.
"""
from __future__ import annotations

import hashlib
import os
from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid

from monitor.clock import days_remaining, parse_date

SENDER = "Signal Scout <signals@example.invalid>"
USE_CASE_TITLE = {"crm": "CRM", "workflow_automation": "Workflow", "no_code": "No-code", "customer_service": "Servicing",
                  "onboarding": "Onboarding", "loan_origination": "Lending", "loan_servicing": "Loan servicing",
                  "internal_service": "Internal service", "none": "General"}


def base_url() -> str:
    return os.environ.get("APP_BASE_URL", "http://localhost:8000")


def fingerprint(*parts: object) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12]


def alert_key(recipient: str, project_key: str | None, change_type: str, deadline: str | None, event_id: str, urgency: str) -> str:
    return f"alert|{recipient}|{project_key or '-'}|{fingerprint(change_type, deadline, event_id)}|{urgency}"


def digest_key(recipient: str, as_of: datetime) -> str:
    return f"digest|{recipient}|{as_of.date().isoformat()}"


def to_eml(*, recipient: str, subject: str, body: str, as_of: datetime, delivery_key: str) -> bytes:
    msg = EmailMessage()
    msg["From"] = SENDER
    msg["To"] = recipient
    msg["Subject"] = subject
    msg["Date"] = format_datetime(as_of)
    msg["Message-ID"] = make_msgid(idstring=fingerprint(delivery_key), domain="example.invalid")
    msg["X-Simulated-Delivery"] = "true; local demo outbox, no external send"
    msg["X-Delivery-Key"] = delivery_key
    msg.set_content(body)
    return bytes(msg)


def headline(item: dict, as_of: datetime | None = None) -> str:
    """Short 'what changed' line for an item."""
    st = item.get("signal_type")
    d = parse_date(item.get("deadline"))
    uc = USE_CASE_TITLE.get(item.get("use_case") or "none", "General")
    if st in ("procurement", "procurement_update") and d:
        left = f"{days_remaining(d, as_of)} days" if as_of else str(d)
        return f"{uc} bids close in {left}" if as_of else f"{uc} tender, bids due {d}"
    return item.get("event") or "Signal"


def _crm_line(account: dict) -> str:
    opp = "an open opportunity exists" if account.get("open_opportunity") else "no open opportunity recorded"
    return (f"NEXT STEP: check existing CRM activity before contacting anyone (last contact "
            f"{account.get('last_contact') or 'unknown'}, {opp}). This system never contacts prospects.")


def compose_alert(*, change_type: str, account: dict, item: dict, event: dict, as_of: datetime,
                  previous: dict | None = None) -> dict:
    name = account["name"]
    d = parse_date(item.get("deadline"))
    left = days_remaining(d, as_of) if d else None
    if change_type == "new_red":
        subject = f"[RED] {name} | {headline(item, as_of)}"
    elif change_type == "material_change":
        subject = f"[UPDATE] {name} | deadline moved {previous.get('deadline') if previous else '?'} → {item.get('deadline')} ({left} days left)"
    else:
        subject = f"[WITHDRAWN] {name} | {USE_CASE_TITLE.get(item.get('use_case') or 'none', 'General')} tender withdrawn; linked signal closed"
    if change_type == "withdrawal":
        body = _withdrawal_body(account, item, event, previous or item)
        key = alert_key(account["owner_email"], item.get("project_key"), change_type, item.get("deadline"), event["id"], "withdrawal")
        return {"delivery_key": key, "kind": "alert", "account_id": account["id"], "recipient": account["owner_email"],
                "subject": subject, "body": body,
                "eml": to_eml(recipient=account["owner_email"], subject=subject, body=body, as_of=as_of, delivery_key=key)}
    dims = item.get("dimensions") or {}
    lines = [
        f"Account: {name} ({account['id']}, {account['country']}). Owner: {account['owner']}. State: {account.get('account_state', 'standard')}.",
        "",
        "WHAT CHANGED",
        f"  {item.get('english_summary')}",
    ]
    if change_type == "withdrawal" and previous:
        lines.append(f"  This withdraws the earlier alert: {previous.get('headline')}")
    lines += [
        "",
        f"WHY NOW: {item.get('rationale')}",
        f"  Signal Scout score {item.get('score', 0):.2f} (change {dims.get('change')}, fit {dims.get('fit')}, "
        f"timing {dims.get('timing')}, access {dims.get('access')}); confidence {float(item.get('confidence') or 0):.2f}.",
        "",
        "EVIDENCE",
        f"  \"{item.get('evidence_quote')}\" ({event['language']}, verbatim)",
        f"  Source: {event['provenance']['publisher']} ({event.get('source_type')}) | published {event['published_utc']}",
        f"  Evidence viewer: {base_url()}/?evidence={event['id']}",
        f"  Original (synthetic) URL: {event['url']}",
        "",
        f"DEADLINE: {item.get('deadline') or 'none stated'}" + (f" ({left} days remaining)" if left is not None and change_type != "withdrawal" else ""),
        f"PERSONA: {item.get('persona') or 'unknown'}",
        f"WHERE TO START: {item.get('suggested_angle')}",
        f"MISSING: {item.get('missing')}",
        "",
        _crm_line(account),
        "",
        f"-- Simulated delivery (Outlook; Teams-ready). Mode {item.get('mode')}, model {item.get('model')}, {item.get('prompt_version')}.",
    ]
    body = "\n".join(lines)
    urgency = "red" if change_type == "new_red" else item.get("colour", "info") if change_type == "material_change" else "withdrawal"
    key = alert_key(account["owner_email"], item.get("project_key"), change_type, item.get("deadline"), event["id"], urgency)
    return {"delivery_key": key, "kind": "alert", "account_id": account["id"], "recipient": account["owner_email"],
            "subject": subject, "body": body,
            "eml": to_eml(recipient=account["owner_email"], subject=subject, body=body, as_of=as_of, delivery_key=key)}


def _withdrawal_body(account: dict, notice_item: dict, event: dict, previous: dict) -> str:
    """A withdrawal leads with the cancellation notice's own evidence; the original alert is referenced, not repeated."""
    n = notice_item.get("_notice") or {}
    return "\n".join([
        f"Account: {account['name']} ({account['id']}, {account['country']}). Owner: {account['owner']}.",
        "",
        "WHAT CHANGED",
        f"  {n.get('english_summary') or 'The linked tender was withdrawn or cancelled.'}",
        f"  This withdraws the earlier alert: {previous.get('headline')}. Stop bid preparation for it.",
        "",
        "EVIDENCE",
        f"  \"{n.get('evidence_quote')}\" ({event['language']}, verbatim)",
        f"  Source: {event['provenance']['publisher']} ({event.get('source_type')}) | published {event['published_utc']}",
        f"  Evidence viewer: {base_url()}/?evidence={event['id']}",
        f"  Original (synthetic) URL: {event['url']}",
        "",
        "WITHDRAWN SIGNAL (kept in history)",
        f"  {previous.get('english_summary')}",
        f"  Evidence viewer: {base_url()}/?evidence={previous.get('event_id')}",
        "",
        f"WHERE TO START: {n.get('suggested_angle') or 'Ask whether the programme is paused, re-scoped or replaced.'}",
        f"MISSING: {n.get('missing') or 'Reason for the withdrawal not stated.'}",
        "",
        _crm_line(account),
        "",
        f"-- Simulated delivery (Outlook; Teams-ready). Mode {previous.get('mode')}, model {previous.get('model')}.",
    ])


def compose_digest(*, owner: str, recipient: str, accounts: list[dict], items_by_account: dict[str, list[dict]],
                   as_of: datetime, coverage_note: str, discarded: dict[str, int]) -> dict:
    reds, yellows, intel, anti, human, greens, pending, stale = [], [], [], [], [], 0, 0, 0
    for a in accounts:
        stale += int(a["stale"])
        for it in items_by_account.get(a["id"], []):
            if it.get("needs_human_read"):
                human.append(f"  - {a['name']}: {it.get('human_read_reason')}")
            if it["category"] == "anti_signal":
                anti.append(f"  - {a['name']}: {it.get('anti_signal_note') or it.get('event')}")
            elif it.get("_effective") == "context":
                intel.append(f"  - {a['name']}: {it.get('english_summary')}")
        drv = next((it for it in items_by_account.get(a["id"], []) if it["id"] == a.get("driving_item_id")), None)
        if a["current_status"] == "red" and drv:
            reds.append(f"  - {a['name']} ({a['id']}) · score {a['current_score']:.2f}: {headline(drv, as_of)} | "
                        f"{base_url()}/?evidence={drv['event_id']}")
        elif a["current_status"] == "yellow" and drv:
            yellows.append(f"  - {a['name']} ({a['id']}) · score {a['current_score']:.2f}: {drv.get('english_summary')}")
        elif a["current_status"] == "green":
            greens += 1
        else:
            pending += 1
    n_red = sum(1 for a in accounts if a["current_status"] == "red")
    n_yellow = sum(1 for a in accounts if a["current_status"] == "yellow")
    subject = f"[DIGEST] {owner} | {as_of:%a %d %b %Y}: {n_red} red · {n_yellow} yellow · {greens} green"
    body = "\n".join([
        f"Daily Signal Scout digest for {owner}, as of {as_of:%Y-%m-%d %H:%M} UTC.",
        f"Coverage: {coverage_note}",
        "",
        "RED (act within 48h; immediate alerts already sent):", *(reds or ["  none"]),
        "",
        "YELLOW (this week, no interruption):", *(yellows or ["  none"]),
        "",
        "SUPPRESS (anti-signals):", *(anti or ["  none"]),
        "",
        "INTEL (context for the account narrative):", *(intel or ["  none"]),
        "",
        "NEEDS A HUMAN READ:", *(human or ["  none"]),
        "",
        f"GREEN: {greens} accounts with no active signal after a successful scan.",
        f"PENDING COVERAGE: {pending} · STALE (feed failure, prior status retained): {stale}",
        f"Discarded today: {discarded.get('noise', 0)} noise, {discarded.get('duplicates', 0)} duplicates collapsed.",
        "",
        "Check existing CRM activity before contacting anyone. This system never contacts prospects.",
        "-- Simulated delivery. No external send.",
    ])
    key = digest_key(recipient, as_of)
    return {"delivery_key": key, "kind": "digest", "account_id": None, "recipient": recipient, "subject": subject,
            "body": body, "eml": to_eml(recipient=recipient, subject=subject, body=body, as_of=as_of, delivery_key=key)}
