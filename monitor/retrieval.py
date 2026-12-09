"""Comparable reviewed cases. Context only: they never set a colour or establish a fact."""
from __future__ import annotations

from monitor.matching import fold

# Feed metadata gives a signal-type hint; this keyword map gives a cheap pre-assessment use-case guess.
USE_CASE_KEYWORDS = [
    ("crm", ["crm"]),
    ("onboarding", ["onboarding", "account opening", "otwieranie rachunku", "deschiderea contului", "otevreni uctu"]),
    ("loan_origination", ["loan origination", "originat", "udzielania kredytow", "originare credite", "kredyt",
                          "credit", "uver", "hitel", "lending"]),
    ("customer_service", ["customer service", "complaint", "obslugi klienta", "serviciului clienti", "panaszkezel",
                          "contact centre", "contact center", "reklamac"]),
    ("workflow_automation", ["workflow", "automation", "back office", "simplif", "process"]),
]


def preclassify(event: dict) -> tuple[str, str]:
    md = event.get("metadata", {})
    signal_type = md.get("signal_type") or "unknown"
    text = f" {fold((event.get('title') or '') + ' ' + event['text'])} "
    use_case = next((uc for uc, kws in USE_CASE_KEYWORDS if any(f" {k}" in text for k in kws)), "unknown")
    return signal_type, use_case


def comparable_cases(cases: list[dict], *, signal_type: str, use_case: str, country: str,
                     exclude_event_id: str | None = None, limit: int = 3) -> list[dict]:
    """Rank reviewed cases (already filtered to time <= as_of by the store).

    Tier 0: same signal type and use case. Tier 1: same use case. Tier 2: same signal type.
    Within a tier: same market first, then most recent feedback. Dismissals are included.
    """
    ranked = []
    for c in cases:
        if c["event_id"] == exclude_event_id:
            continue
        same_type = signal_type != "unknown" and c.get("signal_type") == signal_type
        same_uc = use_case != "unknown" and c.get("use_case") == use_case
        if same_type and same_uc:
            tier, why = 0, "same signal type and use case"
        elif same_uc:
            tier, why = 1, "same use case"
        elif same_type:
            tier, why = 2, "same signal type"
        else:
            continue
        same_market = c["country"] == country
        if same_market:
            why += ", same market"
        ranked.append((tier, 0 if same_market else 1, c["feedback_utc"], c | {"match_reason": why}))
    ranked.sort(key=lambda t: t[2], reverse=True)
    ranked.sort(key=lambda t: (t[0], t[1]))
    return [t[3] for t in ranked[:limit]]
