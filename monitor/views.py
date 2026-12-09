"""Read models shared by the HTTP API and the chat agent's tools, so both always tell the same story."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

import store
from monitor import feeds, scout
from monitor.clock import DAY1, days_remaining, iso, label_clock, parse_date, parse_utc
from monitor.scout import SIGNAL_TYPE_LABELS

ACTIVE_ITEM_KEYS = ("id", "account_id", "assessment_id", "event_id", "category", "signal_type", "topic", "event",
                    "headline", "english_summary", "evidence_quote", "use_case", "persona", "dimensions", "confidence",
                    "rationale", "suggested_angle", "tags", "anti_signal_type", "anti_signal_note", "needs_human_read",
                    "human_read_reason", "deadline", "linked_project", "missing", "colour", "score", "gates", "state",
                    "opened_utc", "last_renewed_utc", "closed_reason", "closed_utc", "alerted", "sources",
                    "duplicate_count", "trusted", "published_utc", "url", "title", "language", "source_type",
                    "source_class", "provenance", "mode", "model", "prompt_version", "config_version")


def as_of(conn: sqlite3.Connection) -> datetime:
    return parse_utc(store.get_state(conn, "as_of"))


def clock(conn: sqlite3.Connection) -> dict:
    t = as_of(conn)
    return {"as_of": iso(t), "day": int(store.get_state(conn, "day", 1)), "label": label_clock(t),
            "last_run_id": store.get_state(conn, "last_run_id")}


def _item(it: dict, now: datetime) -> dict:
    out = {k: it.get(k) for k in ACTIVE_ITEM_KEYS}
    d = parse_date(it.get("deadline"))
    out["days_left"] = days_remaining(d, now) if d else None
    out["signal_type_label"] = SIGNAL_TYPE_LABELS.get(it.get("signal_type") or "", None)
    out["topic_label"] = feeds.TOPICS.get(it.get("topic") or "", it.get("topic"))
    out["publisher"] = (it.get("provenance") or {}).get("publisher")
    return out


def _sources(conn: sqlite3.Connection, it: dict) -> list[dict]:
    out = []
    for i, ev_id in enumerate(it.get("sources") or [it["event_id"]]):
        ev = store.get_event(conn, ev_id)
        if ev:
            out.append({"event_id": ev_id, "primary": i == 0, "publisher": ev["provenance"]["publisher"],
                        "source_type": ev["source_type"], "topic": ev["topic"], "trusted": ev["trusted"],
                        "url": ev["url"], "published_utc": ev["published_utc"], "title": ev["title"],
                        "language": ev["language"]})
    return out


def trail(conn: sqlite3.Connection, account_ids: list[str] | None = None) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for s in store.snapshots_for(conn, account_ids):
        out.setdefault(s["account_id"], []).append({"as_of": s["as_of"], "colour": s["colour"], "score": s["score"],
                                                    "stale": s["stale"]})
    return out


def account_card(a: dict, items: list[dict], now: datetime, trail_: list[dict]) -> dict:
    drv = next((it for it in items if it["id"] == a.get("driving_item_id")), None)
    anti = [it for it in items if it["category"] == "anti_signal"]
    intel = [it for it in items if it["category"] == "context" or "→ context" in " ".join(it.get("gates") or [])]
    d = parse_date(drv.get("deadline")) if drv else None
    return {
        "id": a["id"], "name": a["name"], "country": a["country"], "owner": a["owner"],
        "colour": a["current_status"], "score": a.get("current_score") or 0.0, "state": a.get("account_state"),
        "frozen": bool(a.get("frozen")), "stale": bool(a["stale"]), "open_opportunity": bool(a["open_opportunity"]),
        "override_anti_signal": bool(a.get("override_anti_signal")),
        "status_since": a.get("status_since"), "changed_today": (a.get("status_since") or "")[:10] == iso(now)[:10],
        "reason": a.get("status_reason"),
        "headline": (drv.get("event") if drv else None) or (anti[-1]["event"] if anti else None)
        or (intel[-1].get("event") if intel else None),
        "summary": drv.get("english_summary") if drv else (anti[-1].get("anti_signal_note") if anti else
                                                            (intel[-1].get("english_summary") if intel else None)),
        "signal_type": drv.get("signal_type") if drv else None,
        "topic": drv.get("topic") if drv else None,
        "deadline": drv.get("deadline") if drv else None, "days_left": days_remaining(d, now) if d else None,
        "n_items": len(items), "n_anti": len(anti), "n_intel": len(intel),
        "needs_human_read": any(it.get("needs_human_read") for it in items),
        "trail": trail_,
    }


def portfolio(conn: sqlite3.Connection, owner: str | None = None) -> dict:
    now = as_of(conn)
    accounts = store.list_accounts(conn, owner=owner)
    ids = [a["id"] for a in accounts]
    by_acc: dict[str, list[dict]] = {}
    for it in store.items_for(conn, ids):
        by_acc.setdefault(it["account_id"], []).append(it)
    tr = trail(conn, ids)
    cards = [account_card(a, by_acc.get(a["id"], []), now, tr.get(a["id"], [])) for a in accounts]
    order = {"red": 0, "yellow": 1, "green": 2, "pending": 3}
    cards.sort(key=lambda c: (order.get(c["colour"], 9), c["days_left"] if c["days_left"] is not None else 999,
                              -c["score"], c["id"]))
    buckets = {k: [c for c in cards if c["colour"] == k] for k in ("red", "yellow", "green", "pending")}
    counts = {k: len(v) for k, v in buckets.items()} | {"stale": sum(c["stale"] for c in cards)}
    return {"clock": clock(conn), "owner": owner, "counts": counts, "buckets": buckets}


def account_view(conn: sqlite3.Connection, account_id: str) -> dict | None:
    a = store.get_account(conn, account_id)
    if a is None:
        return None
    now = as_of(conn)
    cfg, cfg_v = store.scout_config(conn, a["owner"] if a["portfolio"] == "fictional" else None)
    all_items = store.items_for(conn, [account_id], states=None)
    active = [it for it in all_items if it["state"] == "active"]
    items = [_item(it, now) | {"source_list": _sources(conn, it)} for it in active]
    order = {"signal": 0, "anti_signal": 1, "context": 2}
    items.sort(key=lambda it: (it["id"] != a.get("driving_item_id"), order.get(it["category"], 3), -(it["score"] or 0)))
    closed = [_item(it, now) for it in all_items if it["state"] != "active"]
    asm = store.assessments_for(conn, account_id)
    for x in asm:
        x["feedback"] = store.feedback_for(conn, x["id"])
    th = {s: cfg.threshold(s).model_dump() for s in ("active", "standard", "dormant")}
    return {
        "clock": clock(conn),
        "account": a,
        "card": account_card(a, active, now, trail(conn, [account_id]).get(account_id, [])),
        "driving_item_id": a.get("driving_item_id"),
        "items": items,
        "closed_items": closed,
        "history": store.history_for(conn, account_id),
        "assessments": asm,
        "alerts": [{k: o[k] for k in ("id", "kind", "subject", "created_utc", "delivery_key")}
                   for o in store.outbox_for(conn) if o["account_id"] == account_id],
        "config": {"owner": a["owner"], "version": cfg_v, "weights": cfg.weights, "thresholds": th,
                   "sensitivity": cfg.sensitivity, "confidence_gate": cfg.confidence_gate,
                   "account_threshold": cfg.threshold(a.get("account_state") or "standard").model_dump()},
    }


def event_view(conn: sqlite3.Connection, event_id: str) -> dict | None:
    ev = store.get_event(conn, event_id)
    if ev is None:
        return None
    asm = store.rows(conn.execute("SELECT * FROM assessments WHERE event_id = ? ORDER BY created_utc", (event_id,)))
    acc = store.get_account(conn, ev["account_id"]) if ev["account_id"] else None
    dup_of = store.get_event(conn, ev["duplicate_of"]) if ev["duplicate_of"] else None
    clustered_into = store.rows(conn.execute(
        "SELECT i.id, i.account_id, i.event_id FROM items i, json_each(i.sources) s WHERE s.value = ?", (event_id,)))
    return {"event": ev, "account": acc and {k: acc[k] for k in ("id", "name", "country", "owner")},
            "assessments": asm, "duplicate_of": dup_of and {k: dup_of[k] for k in ("id", "title", "url")},
            "items": clustered_into, "topic_label": feeds.TOPICS.get(ev["topic"], ev["topic"])}


def sources_view(conn: sqlite3.Connection, owner: str | None = None, limit: int = 200) -> dict:
    """Feeds grouped by case-study information type, with what each has contributed so far."""
    manifest = feeds.load_manifest("fictional")
    last = store.row(conn.execute("SELECT feed_status FROM runs WHERE scope='fictional' AND mode != 'seed' "
                                  "ORDER BY started_utc DESC, rowid DESC LIMIT 1").fetchone())
    status = (last or {}).get("feed_status") or {}
    q = ("SELECT e.id, e.feed_id, e.source_type, e.topic, e.trusted, e.url, e.title, e.published_utc, e.observed_utc, "
         "e.language, e.account_id, e.match_state, e.match_reason, e.duplicate_of, e.provenance, acc.name AS account_name, "
         "acc.owner, a.category, a.signal_type, a.colour, a.validation, a.score, "
         "json_extract(a.extraction, '$.english_summary') AS english_summary "
         "FROM events e LEFT JOIN accounts acc ON acc.id = e.account_id "
         "LEFT JOIN assessments a ON a.event_id = e.id WHERE e.run_id != 'RUN-SEED' AND e.feed_id != 'pko-ir'")
    args: list = []
    if owner:
        q += " AND (acc.owner = ? OR e.account_id IS NULL)"
        args.append(owner)
    events = store.rows(conn.execute(q + " ORDER BY e.observed_utc DESC, e.id LIMIT ?", (*args, limit)))
    for e in events:
        e["outcome"] = _event_outcome(e)
        e["publisher"] = e["provenance"]["publisher"]
    topic_feeds: dict[str, list[dict]] = {}
    contributed: dict[str, set[str]] = {}
    for e in events:
        contributed.setdefault(e["topic"], set()).add(e["feed_id"])
    for f in manifest.values():
        home = feeds.DEFAULT_TOPIC.get(f["source_class"], "corporate")
        for topic in {home} | {t for t, fs in contributed.items() if f["feed_id"] in fs}:
            topic_feeds.setdefault(topic, []).append(
            {"feed_id": f["feed_id"], "publisher": f["publisher"], "source_class": f["source_class"],
             "source_type": feeds.SOURCE_TYPE.get(f["source_class"]), "markets": f["markets"], "trusted": f["trusted"],
             "status": status.get(f["feed_id"], "not yet polled"), "home": topic == home,
             "items": sum(1 for e in events if e["feed_id"] == f["feed_id"] and e["topic"] == topic)})
    topics = []
    for key, label in feeds.TOPICS.items():
        evs = [e for e in events if e["topic"] == key]
        topics.append({"topic": key, "label": label, "feeds": topic_feeds.get(key, []), "events": len(evs),
                       "signals": sum(1 for e in evs if e["category"] == "signal" and e["validation"] == "ok")})
    return {"clock": clock(conn), "topics": topics, "events": events}


def _event_outcome(e: dict) -> str:
    if e["duplicate_of"]:
        return "duplicate"
    if e["match_state"] != "matched":
        return e["match_state"]
    if e["validation"] in ("quarantined", "failed"):
        return e["validation"]
    return e["category"] or "pending"


def changes_since(conn: sqlite3.Connection, days: int = 3, owner: str | None = None) -> dict:
    now = as_of(conn)
    since = iso(max(now - timedelta(days=days), DAY1 - timedelta(hours=1)))
    accounts = {a["id"]: a for a in store.list_accounts(conn, owner=owner)}
    hist = [h for h in store.history_for(conn) if h["account_id"] in accounts and h["at_utc"] > since
            and h["old_colour"] != "pending"]
    opened = store.rows(conn.execute(
        "SELECT i.id, i.account_id, i.category, i.signal_type, i.colour, i.score, i.opened_utc, i.event_id, i.state, "
        "json_extract(a.extraction, '$.english_summary') AS english_summary FROM items i JOIN assessments a ON a.id = i.assessment_id "
        "WHERE i.opened_utc > ? ORDER BY i.opened_utc", (since,)))
    closed = store.rows(conn.execute(
        "SELECT i.id, i.account_id, i.state, i.closed_reason, i.closed_utc, i.event_id FROM items i "
        "WHERE i.closed_utc > ? ORDER BY i.closed_utc", (since,)))
    alerts = [{k: o[k] for k in ("subject", "recipient", "created_utc", "account_id")}
              for o in store.outbox_for(conn) if o["kind"] == "alert" and o["created_utc"] > since
              and (o["account_id"] in accounts)]
    runs = store.rows(conn.execute("SELECT as_of, counts, discarded, coverage FROM runs WHERE scope='fictional' "
                                   "AND mode != 'seed' AND as_of > ? ORDER BY as_of, rowid", (since,)))
    per_day: dict[str, dict] = {}
    for r in runs:
        per_day[r["as_of"][:10]] = r
    name = lambda i: accounts[i]["name"] if i in accounts else i  # noqa: E731
    return {
        "since": since, "as_of": iso(now), "owner": owner,
        "status_changes": [h | {"account_name": name(h["account_id"])} for h in hist],
        "new_items": [o | {"account_name": name(o["account_id"])} for o in opened if o["account_id"] in accounts],
        "closed_items": [c | {"account_name": name(c["account_id"])} for c in closed if c["account_id"] in accounts],
        "alerts": alerts,
        "daily_totals": _daily_totals(conn, per_day, list(accounts) if owner else None),
        "daily_totals_scope": f"{owner}'s accounts" if owner else "whole fictional portfolio",
    }


def _daily_totals(conn: sqlite3.Connection, per_day: dict[str, dict], account_ids: list[str] | None) -> list[dict]:
    """Bucket counts per day. For one AE they come from that AE's account snapshots, not the portfolio-wide run log."""
    if account_ids is None:
        return [{"date": d, "counts": r["counts"], "discarded": r["discarded"]} for d, r in per_day.items()]
    out = []
    snaps = store.snapshots_for(conn, account_ids)
    for d in per_day:
        counts = {"red": 0, "yellow": 0, "green": 0, "pending": 0}
        for s in snaps:
            if s["as_of"][:10] == d:
                counts[s["colour"]] = counts.get(s["colour"], 0) + 1
        out.append({"date": d, "counts": counts})
    return out


def review_queue(conn: sqlite3.Connection) -> list[dict]:
    rows = store.rows(conn.execute(
        "SELECT a.id, a.event_id, a.account_id, a.validation, a.policy_reasons, a.error, a.created_utc, a.mode, "
        "json_extract(a.extraction, '$.english_summary') AS english_summary, e.title, e.url, e.source_type "
        "FROM assessments a JOIN events e ON e.id = a.event_id WHERE a.validation IN ('quarantined','failed') "
        "ORDER BY a.created_utc DESC"))
    matches = store.rows(conn.execute(
        "SELECT id AS event_id, title, url, source_type, match_reason, observed_utc FROM events "
        "WHERE match_state = 'quarantined' ORDER BY observed_utc DESC"))
    human = [{"item_id": it["id"], "account_id": it["account_id"], "event_id": it["event_id"],
              "reason": it.get("human_read_reason"), "summary": it.get("english_summary")}
             for it in store.items_for(conn, [a["id"] for a in store.list_accounts(conn)]) if it.get("needs_human_read")]
    return [{"kind": "assessment"} | r for r in rows] + [{"kind": "match"} | m for m in matches] + \
        [{"kind": "human_read"} | h for h in human]


def explain_scoring(conn: sqlite3.Connection, account_id: str) -> dict | None:
    v = account_view(conn, account_id)
    if v is None:
        return None
    a = v["account"]
    cfg, _ = store.scout_config(conn, a["owner"])
    out = []
    for it in v["items"]:
        dims = it.get("dimensions") or {}
        maths = " + ".join(f"{cfg.weights[k]:.2f}×{dims.get(k, 0)}" for k in ("change", "fit", "timing", "access"))
        out.append({"item_id": it["id"], "event_id": it["event_id"], "event": it["event"], "category": it["category"],
                    "dimensions": dims, "maths": f"{maths} = {scout.weighted_score(dims, cfg):.2f}" if it["category"] == "signal" else "not scored (not a signal)",
                    "confidence": it["confidence"], "colour": it["colour"], "gates": it["gates"]})
    return {"account": {k: a[k] for k in ("id", "name", "owner", "current_status", "current_score", "account_state",
                                           "frozen", "override_anti_signal", "open_opportunity", "last_contact")},
            "state_rule": "active = open opportunity; dormant = no contact for over "
                          f"{cfg.dormant_after_days} days; otherwise standard",
            "config": v["config"], "items": out, "driving_item_id": a.get("driving_item_id"),
            "roll_up_rule": f"account colour = highest item colour after gates; max {cfg.volume_cap} red per account; "
                            "an active anti-signal caps the account at yellow unless a human overrides it"}
