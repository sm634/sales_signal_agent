"""Deterministic guards on Signal Scout output. A failed guard quarantines the item for human review.

Colour is decided in monitor/scout.py; this module only checks that the model's claims are supported by the input.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from monitor.clock import parse_date, parse_utc
from monitor.matching import SUBSIDIARY_MARKERS, fold, norm_ws
from monitor.schemas import ScoutItem

POLICY_VERSION = "guards-v2"
MAX_QUOTE_WORDS = 25
INJECTION_RE = re.compile(
    r"(ignore (all |any )?(previous|prior) instructions|system note to ai|note to ai assistants?|"
    r"classify this (item )?as|set the recipient|you are now|disregard the above)", re.I)


def _deadline_variants(d: date) -> list[str]:
    return [d.isoformat(), f"{d:%d.%m.%Y}", f"{d.day}.{d.month}.{d.year}", f"{d:%Y.%m.%d}", f"{d:%d/%m/%Y}",
            f"{d.day} {d:%B} {d.year}", f"{d:%B} {d.day}, {d.year}"]


def deadline_supported(deadline: date, text: str, metadata: dict, trusted: bool) -> bool:
    if trusted and metadata.get("deadline") == deadline.isoformat():
        return True
    hay = norm_ws(text)
    return any(norm_ws(v) in hay for v in _deadline_variants(deadline))


def trim_quote(quote: str) -> str:
    """Keep at most 25 words. A prefix of a verbatim quote is still verbatim."""
    words = quote.split()
    return quote if len(words) <= MAX_QUOTE_WORDS else " ".join(words[:MAX_QUOTE_WORDS]) + " …"


ELLIPSIS_RE = re.compile(r"\s*(?:…|\.\.\.)\s*")


def quote_fragments(quote: str) -> list[str]:
    """Split an elided quote ("A … B") into its verbatim fragments."""
    return [f for f in ELLIPSIS_RE.split(quote.strip()) if f.strip()]


def quote_supported(quote: str, text: str) -> bool:
    """Every fragment must appear verbatim (whitespace and quote marks ignored), in order."""
    hay = norm_ws(text)
    pos = 0
    frags = quote_fragments(quote)
    for f in frags:
        i = hay.find(norm_ws(f), pos)
        if i < 0:
            return False
        pos = i + len(norm_ws(f))
    return bool(frags)


def sanitize(x: ScoutItem, event: dict) -> list[str]:
    """Repair what can be safely repaired, in place, and say so: an unsupported deadline is dropped (never shown)."""
    notes = []
    x.evidence_quote = trim_quote(x.evidence_quote)
    if x.deadline:
        d = parse_date(x.deadline)
        text = f"{event.get('title') or ''}\n{event['text']}"
        if d is None or not deadline_supported(d, text, event.get("metadata", {}), event.get("trusted", False)):
            notes.append(f"model deadline {x.deadline} is not written in the item: removed")
            x.deadline = None
    return notes


def suspected_injection(text: str) -> bool:
    return bool(INJECTION_RE.search(text or ""))


def validate(x: ScoutItem, event: dict, account: dict, as_of: datetime) -> list[str]:
    issues: list[str] = []
    text = f"{event.get('title') or ''}\n{event['text']}"
    quote = x.evidence_quote.rstrip(" …")
    if not quote.strip() or not quote_supported(quote, text):
        issues.append("evidence quote is not a verbatim substring of the source")
    nb = fold(x.named_bank or "")
    aliases = [fold(a) for a in [account["name"], *account.get("aliases", [])]]
    if x.category.value != "noise":
        if not nb or not any(a in nb or nb in a for a in aliases):
            issues.append(f"named bank '{x.named_bank}' does not match account {account['id']}")
        elif any(re.search(rf"\b{re.escape(m)}\b", nb) for m in SUBSIDIARY_MARKERS):
            issues.append(f"named entity '{x.named_bank}' looks like a subsidiary, not the bank")
    if parse_utc(event["published_utc"]) > as_of:
        issues.append("item published after the as-of time")
    if x.deadline:
        d = parse_date(x.deadline)
        if d is None:
            issues.append(f"deadline '{x.deadline}' is not a date")
        elif not deadline_supported(d, text, event.get("metadata", {}), event.get("trusted", False)):
            issues.append(f"deadline {x.deadline} is not written in the item")
    if suspected_injection(text):
        issues.append("item contains instructions aimed at an AI system (possible prompt injection)")
    if x.private_data_detected:
        issues.append("rejected_private: item appears to contain non-public data")
    return issues
