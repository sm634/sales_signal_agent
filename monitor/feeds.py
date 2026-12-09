"""Evidence feeds: manifest, timestamped JSONL snapshots, failure injection and catch-up.

Snapshot text is untrusted data. It is stored and shown, never executed or used to route anything.
"""
from __future__ import annotations

import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from monitor.clock import parse_utc

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
SNAPSHOTS = {
    "fictional": ["snapshots/day1.jsonl", "snapshots/day2.jsonl", "snapshots/day3.jsonl", "snapshots/day4.jsonl"],
    "real_historical": ["real_evidence/pko_2024.jsonl"],
}
NEGATIVES = "snapshots/negatives.jsonl"

# Prompt §2 source_type vocabulary, from the feed's source class.
SOURCE_TYPE = {"results": "earnings", "official_results": "filing", "newsroom": "press_release", "careers": "job_ad",
               "procurement": "procurement", "regulator": "regulatory", "sales_navigator": "linkedin", "press": "news"}
# Case-study information types shown in the UI.
TOPICS = {
    "financial_results": "Financial results",
    "strategy": "Strategy announcements",
    "technology": "Technology decisions",
    "executive_change": "Executive changes",
    "regulatory": "Regulatory events",
    "hiring": "Hiring (target personas)",
    "procurement": "Procurement & tenders",
    "funding": "Funding & grants",
    "corporate": "Corporate news",
}
DEFAULT_TOPIC = {"results": "financial_results", "official_results": "strategy", "procurement": "procurement",
                 "regulator": "regulatory", "sales_navigator": "executive_change", "careers": "hiring",
                 "newsroom": "corporate", "press": "corporate"}


class FeedUnavailable(Exception):
    """Simulated outage of one feed (failure toggle)."""


@lru_cache(maxsize=1)
def _manifest_all() -> dict[str, dict]:
    data = json.loads((FIXTURES / "feeds.json").read_text(encoding="utf-8"))
    return {f["feed_id"]: f for f in data["feeds"]}


def load_manifest(scope: str | None = None) -> dict[str, dict]:
    return {k: v for k, v in _manifest_all().items() if scope is None or v["scope"] == scope}


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_records(scope: str, include_negatives: bool = False) -> list[dict]:
    files = list(SNAPSHOTS[scope]) + ([NEGATIVES] if include_negatives and scope == "fictional" else [])
    records = [r for f in files for r in read_jsonl(FIXTURES / f)]
    return sorted(records, key=lambda r: (r["observed_utc"], r["published_utc"], r["source_id"]))


def poll(scope: str, as_of: datetime, ingested: set[str], failed_feeds: set[str],
         include_negatives: bool = False) -> tuple[list[dict], dict[str, str]]:
    """Return new records observed by as_of from healthy feeds, plus per-feed status.

    Records from a failed feed stay un-ingested and are caught up on the first healthy run.
    """
    manifest = load_manifest(scope)
    status: dict[str, str] = {}
    for feed_id in manifest:
        try:
            if feed_id in failed_feeds:
                raise FeedUnavailable(f"{feed_id}: simulated HTTP 503 from source")
            status[feed_id] = "ok"
        except FeedUnavailable as exc:
            status[feed_id] = f"failed: {exc}"
    out = []
    for r in load_records(scope, include_negatives):
        if r["source_id"] in ingested or parse_utc(r["observed_utc"]) > as_of:
            continue
        feed = manifest.get(r["feed_id"])
        if feed is None or status[r["feed_id"]] != "ok":
            continue
        background = []
        if ref := r.get("metadata", {}).get("background_ref"):
            background = [json.loads((FIXTURES / ref).read_text(encoding="utf-8"))]
        md = r.get("metadata", {})
        out.append(r | {"source_class": feed["source_class"], "trusted": feed["trusted"], "background": background,
                        "source_type": SOURCE_TYPE.get(feed["source_class"], "other"),
                        "topic": md.get("topic") or DEFAULT_TOPIC.get(feed["source_class"], "corporate"),
                        "provenance": {"publisher": feed["publisher"], "feed_id": feed["feed_id"],
                                       "trusted": feed["trusted"], "simulated": feed["simulated"],
                                       "method": feed["method"]}})
    return out, status
