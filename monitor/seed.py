"""Synthetic Creatio-style account export: generation and validation.

All banks, reps and values are fictional. Run `python -m monitor.seed` to regenerate
fixtures/accounts.csv (the committed copy includes three deliberately invalid rows).
"""
from __future__ import annotations

import csv
import json
from datetime import timedelta
from pathlib import Path

from monitor.clock import DAY1

ROOT = Path(__file__).resolve().parent.parent
ACCOUNTS_CSV = ROOT / "fixtures" / "accounts.csv"

REPS = {
    "PL": ("Marta Nowak", ["Amber", "Vela", "Birch", "Copper", "Beacon", "Linden", "Harbour", "Orion", "Pine", "Summit"]),
    "RO": ("Ana Marin", ["Cedar", "Argo", "Iris", "Silver", "Delta", "Vista", "Maple", "Terra", "Horizon", "Falcon"]),
    "CZ": ("Jan Novak", ["Willow", "Stone", "Aurora", "Meadow", "Bridge", "Aspen", "Prism", "Elm", "Nova", "Compass"]),
    "HU": ("Eva Nagy", ["Oak", "Lotus", "Peak", "Crown", "Atlas", "Reed", "Lake", "Tulip", "Mosaic", "River"]),
}
LEGAL_FORM = {"PL": "S.A.", "RO": "S.A.", "CZ": "a.s.", "HU": "Zrt."}
OPEN_OPPORTUNITIES = {"CZ01", "PL04", "RO03", "HU05"}
# No contact for over six months: Signal Scout treats these as dormant (higher thresholds).
DORMANT = {"PL10", "CZ10", "HU10"}
FIELDS = ["id", "name", "sector", "owner", "owner_email", "country", "assets_eur_bn", "aliases", "last_contact", "open_opportunity"]
MAX_PER_OWNER = 12
MIN_ASSETS_EUR_BN = 1.0


def generate_rows() -> list[dict]:
    rows = []
    for c_idx, (country, (owner, stems)) in enumerate(REPS.items()):
        for ordinal, stem in enumerate(stems, start=1):
            acc_id = f"{country}{ordinal:02d}"
            name = f"{stem} Demo Bank"
            days = 200 + ordinal * 3 if acc_id in DORMANT else 5 + (ordinal * 13 + c_idx * 7) % 80
            last_contact = (DAY1 - timedelta(days=days)).date().isoformat()
            rows.append({
                "id": acc_id,
                "name": name,
                "sector": "banking",
                "owner": owner,
                "owner_email": f"{country.lower()}@example.invalid",
                "country": country,
                "assets_eur_bn": f"{1.5 + ordinal:.1f}",
                "aliases": "|".join([name, f"{name} {LEGAL_FORM[country]}"]),
                "last_contact": last_contact,
                "open_opportunity": "true" if acc_id in OPEN_OPPORTUNITIES else "false",
            })
    # Deliberately invalid rows, as a real CRM export would contain. They must be rejected and logged.
    rows += [
        {"id": "PL11", "name": "Gravel Demo Bank", "sector": "banking", "owner": "Marta Nowak",
         "owner_email": "pl@example.invalid", "country": "PL", "assets_eur_bn": "0.9",
         "aliases": "Gravel Demo Bank", "last_contact": "2026-10-01", "open_opportunity": "false"},
        {"id": "RO03", "name": "Ghost Demo Bank", "sector": "banking", "owner": "Ana Marin",
         "owner_email": "ro@example.invalid", "country": "RO", "assets_eur_bn": "4.0",
         "aliases": "Ghost Demo Bank", "last_contact": "2026-09-14", "open_opportunity": "false"},
        {"id": "CZ11", "name": "Lantern Demo Insurance", "sector": "insurance", "owner": "Jan Novak",
         "owner_email": "cz@example.invalid", "country": "CZ", "assets_eur_bn": "6.2",
         "aliases": "Lantern Demo Insurance", "last_contact": "2026-11-02", "open_opportunity": "false"},
    ]
    return rows


def write_csv(path: Path = ACCOUNTS_CSV) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(generate_rows())


def validate_rows(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return (accepted, rejected). Each rejected item carries the raw row and a reason."""
    accepted: list[dict] = []
    rejected: list[dict] = []
    seen: set[str] = set()
    per_owner: dict[str, int] = {}
    for line_no, raw in enumerate(rows, start=2):
        reason = None
        try:
            assets = float(raw.get("assets_eur_bn") or "nan")
        except ValueError:
            assets = float("nan")
        missing = [k for k in ("id", "name", "owner", "owner_email", "country") if not (raw.get(k) or "").strip()]
        if missing:
            reason = f"missing fields: {', '.join(missing)}"
        elif raw["id"] in seen:
            reason = f"duplicate id {raw['id']}"
        elif (raw.get("sector") or "").strip().lower() != "banking":
            reason = f"sector '{raw.get('sector')}' is not banking"
        elif not assets > MIN_ASSETS_EUR_BN:
            reason = f"assets_eur_bn {raw.get('assets_eur_bn')} not above {MIN_ASSETS_EUR_BN}"
        elif per_owner.get(raw["owner"], 0) >= MAX_PER_OWNER:
            reason = f"owner {raw['owner']} already has {MAX_PER_OWNER} accounts"
        if reason:
            rejected.append({"line": line_no, "row": raw, "reason": reason})
            continue
        seen.add(raw["id"])
        per_owner[raw["owner"]] = per_owner.get(raw["owner"], 0) + 1
        accepted.append({
            "id": raw["id"].strip(),
            "name": raw["name"].strip(),
            "sector": "banking",
            "owner": raw["owner"].strip(),
            "owner_email": raw["owner_email"].strip(),
            "country": raw["country"].strip(),
            "assets_eur_bn": assets,
            "aliases": [a.strip() for a in (raw.get("aliases") or raw["name"]).split("|") if a.strip()],
            "last_contact": raw.get("last_contact") or None,
            "open_opportunity": (raw.get("open_opportunity") or "").lower() == "true",
            "portfolio": "fictional",
        })
    return accepted, rejected


def load_accounts(path: Path = ACCOUNTS_CSV) -> tuple[list[dict], list[dict]]:
    with path.open(encoding="utf-8") as f:
        return validate_rows(list(csv.DictReader(f)))


# Real-evidence account: kept outside the 40 fictional accounts and never matched by fictional feeds.
REAL_ACCOUNTS = [{
    "id": "PKO",
    "name": "PKO Bank Polski",
    "sector": "banking",
    "owner": "Historical replay (no owner)",
    "owner_email": "historical-replay@example.invalid",
    "country": "PL",
    "assets_eur_bn": None,
    "aliases": ["PKO Bank Polski", "PKO Bank Polski S.A.", "PKO BP"],
    "last_contact": None,
    "open_opportunity": False,
    "portfolio": "real_historical",
}]


if __name__ == "__main__":
    write_csv()
    ok, bad = load_accounts()
    print(f"wrote {ACCOUNTS_CSV}: {len(ok)} accepted, {len(bad)} rejected")
    print(json.dumps([{"line": r["line"], "reason": r["reason"]} for r in bad], indent=2))
