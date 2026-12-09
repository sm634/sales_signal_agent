"""Signal Scout pipeline (LangGraph):
START → load → match_dedupe → retrieve → extract → validate_and_score → aggregate → persist_queue → END.

The model assesses items; Python validates, scores, gates and rolls up per the AE's Scout configuration.
Only persist_queue writes, in one transaction, so state, history, snapshots and outbox commit together.
"""
from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from langgraph.graph import END, START, StateGraph

import store
from monitor import feeds, outbox, policy, retrieval, scout
from monitor.clock import day_to_dt, iso, parse_utc
from monitor.extraction import ExtractionFailed, Extractor, make_extractor
from monitor.matching import AliasIndex, metadata_dedupe_key, project_slug, project_tokens, text_hash
from monitor.schemas import GraphState, ScoutItem
from monitor.scout import RANK, ScoutConfig

REAL_REPLAY_AS_OF = datetime(2024, 10, 24, 12, 0, tzinfo=UTC)
AUTHORITY = {"regulator": 5, "official_results": 4, "procurement": 4, "results": 4, "newsroom": 3, "careers": 3,
             "press": 2, "sales_navigator": 1}  # regulator > company release > business press > aggregator
INITIATIVE_TYPES = {"named_programme", "core_system", "procurement", "procurement_update"}
CLUSTER_WINDOW_DAYS = 5


@dataclass
class RunContext:
    conn: sqlite3.Connection
    extractor: Extractor
    scope: str
    as_of: datetime
    failed_feeds: set[str] = field(default_factory=set)
    include_negatives: bool = False
    clock_update: dict | None = None
    fail_persist_after_events: bool = False  # test hook for atomicity

    def __post_init__(self) -> None:
        portfolio = "fictional" if self.scope == "fictional" else "real_historical"
        self.accounts = {a["id"]: a for a in store.list_accounts(self.conn, portfolio)}
        self.index = AliasIndex(list(self.accounts.values()))
        self.send_outbox = self.scope == "fictional"
        self._cfg: dict[str, tuple[ScoutConfig, int]] = {}

    def cfg(self, owner: str) -> tuple[ScoutConfig, int]:
        if owner not in self._cfg:
            self._cfg[owner] = store.scout_config(self.conn, owner)
        return self._cfg[owner]


# ============================================================================ helpers

def _item_matches_project(item: dict, name: str | None) -> bool:
    slug = item.get("project_key") or ""
    if not name or ":" not in slug:
        return False
    a, b = set(slug.split(":", 1)[1].split("-")), project_tokens(name)
    return bool(a and b) and len(a & b) / len(a | b) >= 0.5


def resolve_project(account_id: str, event: dict, x: ScoutItem, account_items: list[dict]) -> tuple[str, str | None]:
    md = event.get("metadata", {})
    ref = md.get("tender_ref") or md.get("supersedes_ref")
    if ref:
        for it in account_items:
            if it.get("tender_ref") == ref:
                return it["project_key"], ref
    if x.linked_project:
        for it in account_items:
            if _item_matches_project(it, x.linked_project):
                return it["project_key"], ref
    # Fallback across languages / missing names: procurement for an announced initiative on the same use case.
    if x.signal_type.value in scout.PROCUREMENT_TYPES:
        for it in reversed(account_items):
            if it["state"] == "active" and it.get("signal_type") in INITIATIVE_TYPES and it.get("use_case") == x.use_case.value:
                return it["project_key"], ref
    if x.linked_project:
        return project_slug(account_id, x.linked_project) or f"{account_id}:{event['id']}", ref
    return f"{account_id}:{event['id']}", ref


def _cluster_target(x: ScoutItem, event: dict, project_key: str, account_items: list[dict]) -> dict | None:
    """Same underlying event already tracked? Same project+type+deadline, or same non-procurement type (and persona)
    within the 5-day window."""
    published = parse_utc(event["published_utc"])
    for it in account_items:
        if it["state"] != "active" or it["category"] != x.category.value:
            continue
        if it.get("signal_type") == x.signal_type.value and it.get("project_key") == project_key \
                and it.get("deadline") == x.deadline:
            return it
        if (x.signal_type.value not in scout.PROCUREMENT_TYPES and it.get("signal_type") == x.signal_type.value
                and x.signal_type.value != "none" and (it.get("persona") or "") == (x.persona or "")
                and abs((published - parse_utc(it.get("published_utc") or it["opened_utc"])).days) <= CLUSTER_WINDOW_DAYS):
            return it
    return None


def _roll_item(it: dict) -> dict:
    """Shape needed by scout.assess_item / roll_up."""
    return it


# ============================================================================ nodes

def make_nodes(ctx: RunContext):
    conn = ctx.conn

    def load(state: GraphState) -> dict:
        records, status = feeds.poll(ctx.scope, ctx.as_of, store.ingested_source_ids(conn), ctx.failed_feeds,
                                     ctx.include_negatives)
        errors = [{"stage": "load", "feed_id": f, "error": s} for f, s in status.items() if s != "ok"]
        return {"events": records, "feed_status": status, "errors": state.get("errors", []) + errors}

    def match_dedupe(state: GraphState) -> dict:
        seen_hash: dict[str, str] = {}
        seen_key: dict[str, str] = {}
        out, matched, dups, quarantined = [], [], [], []
        for r in state["events"]:
            ev = dict(r)
            ev["id"] = ev["source_id"]
            ev["text_hash"] = text_hash(ev["text"])
            m = ctx.index.match(f"{ev.get('title') or ''}\n{ev['text']}", ev.get("metadata"), ev["trusted"])
            ev.update(account_id=m.account_id, match_state=m.state, match_reason=m.reason)
            dup = store.event_by_hash(conn, ev["text_hash"]) or seen_hash.get(ev["text_hash"])
            why = "identical normalised text"
            key = metadata_dedupe_key(m.account_id, ev.get("metadata", {})) if m.state == "matched" else None
            if not dup and key:
                dup = store.event_by_dedupe_key(conn, key) or seen_key.get(key)
                why = "same account + project + event type + deadline (cross-source)"
            ev["dedupe_key"], ev["duplicate_of"] = key, dup
            if dup:
                ev["match_reason"] += f"; duplicate of {dup} ({why}), no model call"
                dups.append(ev["id"])
            else:
                seen_hash[ev["text_hash"]] = ev["id"]
                if key:
                    seen_key[key] = ev["id"]
            if m.state == "quarantined":
                quarantined.append(ev["id"])
            ev["needs_extraction"] = m.state == "matched" and not dup
            if ev["needs_extraction"]:
                matched.append(ev["id"])
            ev["pre_type"], ev["pre_use_case"] = retrieval.preclassify(ev)
            out.append(ev)
        return {"events": out, "matched": matched, "duplicates": dups, "quarantined": quarantined}

    def route_after_match(state: GraphState) -> str:
        return "retrieve" if state.get("matched") else "aggregate"

    def retrieve(state: GraphState) -> dict:
        cases = store.reviewed_cases(conn, iso(ctx.as_of))
        refs = {}
        for ev in state["events"]:
            if ev["needs_extraction"]:
                acc = ctx.accounts[ev["account_id"]]
                refs[ev["id"]] = retrieval.comparable_cases(cases, signal_type=ev["pre_type"], use_case=ev["pre_use_case"],
                                                            country=acc["country"], exclude_event_id=ev["id"])
        return {"references": refs}

    def extract(state: GraphState) -> dict:
        results, errors = {}, list(state.get("errors", []))
        ids = sorted({ev["account_id"] for ev in state["events"] if ev["needs_extraction"]})
        active = {}
        for it in store.items_for(conn, ids):
            active.setdefault(it["account_id"], []).append(it)
        for ev in state["events"]:
            if not ev["needs_extraction"]:
                continue
            acc = ctx.accounts[ev["account_id"]]
            cfg, _ = ctx.cfg(acc["owner"])
            acc_ctx = acc | {"account_state": scout.account_state(acc, ctx.as_of, cfg)}
            try:
                x = ctx.extractor.extract(event=ev, account=acc_ctx, as_of=iso(ctx.as_of),
                                          references=state["references"].get(ev["id"], []), cfg=cfg,
                                          context_items=active.get(acc["id"], []))
                results[ev["id"]] = x.model_dump(mode="json")
            except ExtractionFailed as exc:
                results[ev["id"]] = {"error": str(exc)}
                errors.append({"stage": "extract", "event_id": ev["id"], "error": str(exc)})
        return {"extractions": results, "errors": errors}

    def validate_and_score(state: GraphState) -> dict:
        assessments, ops = [], []
        ids = sorted({ev["account_id"] for ev in state["events"] if ev["needs_extraction"]})
        by_acc: dict[str, list[dict]] = {}
        for it in store.items_for(conn, ids):
            by_acc.setdefault(it["account_id"], []).append(it)
        for ev in state["events"]:
            if not ev["needs_extraction"]:
                continue
            acc = ctx.accounts[ev["account_id"]]
            cfg, cfg_v = ctx.cfg(acc["owner"])
            acc_state = scout.account_state(acc, ctx.as_of, cfg)
            aid = f"ASM-{uuid.uuid4().hex[:10]}"
            raw = state["extractions"][ev["id"]]
            refs = state["references"].get(ev["id"], [])
            ref_summary = [{k: r.get(k) for k in ("assessment_id", "account_name", "country", "category", "signal_type",
                                                  "use_case", "event", "verdict", "reason", "outcome", "reviewer",
                                                  "feedback_utc", "match_reason")} for r in refs]
            base = {"id": aid, "run_id": state["run_id"], "event_id": ev["id"], "account_id": acc["id"],
                    "topic": ev.get("topic"), "evidence_refs": ref_summary, "model": ctx.extractor.model_name,
                    "prompt_version": scout.prompt_version(cfg, cfg_v), "policy_version": policy.POLICY_VERSION,
                    "config_version": f"{acc['owner']} v{cfg_v}", "mode": ctx.extractor.mode,
                    "created_utc": iso(ctx.as_of)}
            if "error" in raw:
                assessments.append(base | {"validation": "failed", "error": raw["error"], "extraction": {},
                                           "policy_reasons": ["assessment failed; status unchanged, sent to review queue"]})
                continue
            x = ScoutItem.model_validate(raw)
            repairs = policy.sanitize(x, ev)
            issues = policy.validate(x, ev, acc, ctx.as_of)
            acc_items = by_acc.setdefault(acc["id"], [])
            project_key, ref = resolve_project(acc["id"], ev, x, acc_items)
            xd = x.model_dump(mode="json")
            prelim = scout.assess_item(xd | {"id": aid, "trusted": ev["trusted"], "opened_utc": iso(ctx.as_of)},
                                       acc_state, cfg, ctx.as_of)
            a = base | {"extraction": xd, "category": x.category.value, "signal_type": x.signal_type.value,
                        "use_case": x.use_case.value, "score": prelim["score"], "colour": prelim["colour"],
                        "gates": prelim["gates"], "validation": "ok", "project_key": project_key,
                        "policy_reasons": list(repairs)}
            if issues:
                a.update(validation="quarantined", colour=None,
                         policy_reasons=repairs + issues + ["quarantined for human review; status unchanged"])
                assessments.append(a)
                continue
            assessments.append(a)
            if x.category.value == "noise":
                a["policy_reasons"] = repairs + ["noise: discarded (not reported, not counted)"]
                continue
            linked = [it for it in acc_items if it["project_key"] == project_key and it["state"] == "active"]
            if x.signal_type.value == "procurement_cancellation":
                ops.append({"op": "cancel", "assessment_id": aid, "event_id": ev["id"], "supersede": [it["id"] for it in linked],
                            "notice": {k: xd.get(k) for k in ("english_summary", "evidence_quote", "rationale",
                                                               "suggested_angle", "missing")}})
                for it in linked:
                    it["state"] = "superseded"
                a["policy_reasons"] = repairs + ["withdrawal supersedes the linked project immediately"]
                continue
            target = _cluster_target(x, ev, project_key, acc_items)
            if target:
                ops.append({"op": "cluster", "item_id": target["id"], "event_id": ev["id"], "authority": AUTHORITY.get(ev["source_class"], 1)})
                a["policy_reasons"] = repairs + [f"same event as active item {target['id']}: clustered as an extra source (duplicate_count +1)"]
                continue
            item = {"id": f"ITM-{uuid.uuid4().hex[:10]}", "account_id": acc["id"], "assessment_id": aid, "event_id": ev["id"],
                    "project_key": project_key, "tender_ref": ref, "category": x.category.value,
                    "signal_type": x.signal_type.value, "topic": ev.get("topic"), "deadline": x.deadline,
                    "colour": prelim["colour"], "score": prelim["score"], "gates": prelim["gates"], "state": "active",
                    "headline": outbox.headline(xd), "opened_utc": iso(ctx.as_of), "last_renewed_utc": iso(ctx.as_of),
                    "alerted": False, "closed_reason": None, "closed_utc": None, "superseded_by": None,
                    "sources": [ev["id"]], "duplicate_count": 0}
            # flattened fields used by roll-up and alerts (not persisted in items table)
            flat = xd | {"trusted": ev["trusted"], "published_utc": ev["published_utc"], "mode": ctx.extractor.mode,
                         "model": ctx.extractor.model_name, "prompt_version": a["prompt_version"]}
            supersede = [it["id"] for it in linked if it["category"] == "signal"] if x.category.value == "signal" else []
            ops.append({"op": "open", "item": item, "flat": flat, "supersede": supersede})
            for it in linked:
                if it["id"] in supersede:
                    it["state"] = "superseded"
            acc_items.append(item | flat)
        return {"assessments": assessments, "item_ops": ops}

    def aggregate(state: GraphState) -> dict:
        as_of = ctx.as_of
        current = {it["id"]: it for it in store.items_for(conn, list(ctx.accounts))}
        touched: dict[str, dict] = {}
        alerts: list[tuple[str, dict, dict | None]] = []
        assessment_updates: list[tuple[str, str]] = []
        clustered = 0

        def close(it: dict, st: str, reason: str, by: str | None = None) -> None:
            it.update(state=st, closed_reason=reason, closed_utc=iso(as_of), superseded_by=by)
            touched[it["id"]] = it

        for op in state.get("item_ops", []):
            if op["op"] == "cluster" and op["item_id"] in current:
                it = current[op["item_id"]]
                it["sources"] = [*it.get("sources", []), op["event_id"]]
                it["duplicate_count"] = it.get("duplicate_count", 0) + 1
                it["last_renewed_utc"] = iso(as_of)
                touched[it["id"]] = it
                clustered += 1
            elif op["op"] == "cancel":
                prev = [current[i] for i in op["supersede"] if i in current]
                for it in prev:
                    close(it, "superseded", f"withdrawn/cancelled per {op['event_id']}")
                    assessment_updates.append((it["assessment_id"], op["assessment_id"]))
                alerted = [it for it in prev if it["alerted"]]
                if alerted:
                    alerts.append(("withdrawal", alerted[-1] | {"_event_id": op["event_id"], "_notice": op.get("notice") or {}},
                                   alerted[-1]))
            elif op["op"] == "open":
                new = op["item"] | op["flat"]
                prev = [current[i] for i in op["supersede"] if i in current]
                for it in prev:
                    close(it, "superseded", f"linked update {new['event_id']}", by=new["id"])
                    assessment_updates.append((it["assessment_id"], new["assessment_id"]))
                for it in prev:  # keep lineage: earlier sources stay visible on the superseding item
                    new["sources"] += [x for x in it.get("sources", []) if x not in new["sources"]]
                current[new["id"]] = new
                touched[new["id"]] = new
                prev_alerted = [it for it in prev if it["alerted"]]
                if prev_alerted:
                    new["alerted"] = True
                    if prev_alerted[-1].get("deadline") != new.get("deadline"):
                        alerts.append(("material_change", new, prev_alerted[-1]))

        # Roll up every account with its owner's Scout configuration.
        failed_markets: set[str] = set()
        manifest = feeds.load_manifest(ctx.scope)
        for f, st in state.get("feed_status", {}).items():
            if st != "ok":
                failed_markets |= set(manifest[f]["markets"])
        by_acc: dict[str, list[dict]] = {}
        for it in current.values():
            if it["state"] == "active":
                by_acc.setdefault(it["account_id"], []).append(it)
        updates, changes, snaps = [], [], []
        coverage = {"ok": 0, "failed": 0, "failed_markets": sorted(failed_markets)}
        for acc in ctx.accounts.values():
            cfg, _ = ctx.cfg(acc["owner"])
            items = by_acc.get(acc["id"], [])
            roll = scout.roll_up(acc, items, cfg, as_of)
            for it in items:
                res = roll["items"][it["id"]]
                if res["close"]:
                    close(it, "closed" if "deadline" in res["close"] else "expired", res["close"])
                    continue
                it["_effective"] = res["effective"]
                if (it["colour"], it["score"], it.get("gates")) != (res["colour"], res["score"], res["gates"]):
                    it.update(colour=res["colour"], score=res["score"], gates=res["gates"])
                    touched[it["id"]] = it
                if res["colour"] == "red" and not it["alerted"] and ctx.send_outbox:
                    alerts.append(("new_red", it, None))
                    it["alerted"] = True
                    touched[it["id"]] = it
            by_acc[acc["id"]] = [it for it in items if it["state"] == "active"]
            prior = acc["current_status"]
            computed = roll["colour"]
            covered = acc["country"] not in failed_markets
            if covered:
                new, stale, cov = computed, False, "ok"
                coverage["ok"] += 1
            else:
                coverage["failed"] += 1
                stale, cov = True, "failed"
                new = (computed if computed != "green" else "pending") if prior == "pending" else \
                    max(prior, computed, key=lambda c: RANK.get(c, 0))
            reason = roll["narrative"] if new != "pending" else "Pending coverage: never successfully scanned (feed failure)"
            if not covered:
                reason += f" [STALE: {acc['country']} feed failed; prior status retained, not counted as clear]"
            upd = {"id": acc["id"], "current_status": new, "current_score": roll["score"], "status_reason": reason,
                   "account_state": roll["state"], "driving_item_id": roll["driving_item_id"], "frozen": roll["frozen"],
                   "stale": stale, "coverage_state": cov,
                   "last_scan_utc": iso(as_of) if covered else acc["last_scan_utc"],
                   "status_since": iso(as_of) if new != prior else acc["status_since"]}
            updates.append(upd)
            acc.update(upd)
            if new != prior:
                why = reason
                closed = [it for it in touched.values() if it["account_id"] == acc["id"] and it["state"] != "active"]
                if closed and new == "green":
                    why = f"{closed[-1]['state']}: {closed[-1]['closed_reason']}. {reason}"
                changes.append({"account_id": acc["id"], "old_colour": prior, "new_colour": new, "reason": why})
            if ctx.scope == "fictional":
                snaps.append({"account_id": acc["id"], "colour": new, "score": roll["score"], "stale": stale})

        counts = {k: sum(1 for a in ctx.accounts.values() if a["current_status"] == k) for k in ("red", "yellow", "green", "pending")}
        counts["stale"] = sum(1 for a in ctx.accounts.values() if a["stale"])
        discarded = {"noise": sum(1 for a in state.get("assessments", []) if a.get("category") == "noise" and a["validation"] == "ok"),
                     "duplicates": len(state.get("duplicates", [])) + clustered,
                     "rejected_private": sum(1 for a in state.get("assessments", []) if any("rejected_private" in r for r in a.get("policy_reasons", [])))}

        items_out = []
        if ctx.send_outbox:
            new_events = {e["id"]: e for e in state.get("events", [])}
            for change_type, it, prev in alerts:
                acc = ctx.accounts[it["account_id"]]
                ev_id = it.get("_event_id") or it["event_id"]
                ev = new_events.get(ev_id) or store.get_event(conn, ev_id)
                items_out.append(outbox.compose_alert(change_type=change_type, account=acc, item=it, event=ev,
                                                      as_of=as_of, previous=prev))
            n_failed = sum(1 for st in state.get("feed_status", {}).values() if st != "ok")
            cov_note = (f"{len(manifest) - n_failed}/{len(manifest)} feeds ok"
                        + (f"; FAILED markets: {', '.join(sorted(failed_markets))}" if failed_markets else ""))
            owners: dict[str, list[dict]] = {}
            for acc in ctx.accounts.values():
                owners.setdefault(acc["owner"], []).append(acc)
            for owner, accs in owners.items():
                items_out.append(outbox.compose_digest(owner=owner, recipient=accs[0]["owner_email"], accounts=accs,
                                                       items_by_account=by_acc, as_of=as_of, coverage_note=cov_note,
                                                       discarded=discarded))
        return {"items": list(touched.values()), "account_updates": updates, "status_changes": changes,
                "snapshots": snaps, "outbox_items": items_out, "coverage": coverage, "counts": counts,
                "discarded": discarded, "assessment_updates": assessment_updates}

    def persist_queue(state: GraphState) -> dict:
        run_id = state["run_id"]
        delivered = 0
        summary = {"new_events": len(state.get("events", [])), "duplicates": len(state.get("duplicates", [])),
                   "quarantined_matches": len(state.get("quarantined", [])),
                   "assessments": len(state.get("extractions", {})), "status_changes": len(state.get("status_changes", []))}
        item_cols = {"id", "account_id", "assessment_id", "event_id", "project_key", "tender_ref", "category", "signal_type",
                     "topic", "deadline", "colour", "score", "gates", "state", "headline", "opened_utc", "last_renewed_utc",
                     "alerted", "closed_reason", "closed_utc", "superseded_by", "sources", "duplicate_count"}
        with store.tx(conn):
            store.insert(conn, "runs", {"id": run_id, "scope": ctx.scope, "as_of": iso(ctx.as_of), "mode": ctx.extractor.mode,
                                        "started_utc": state["started_utc"], "finished_utc": iso(datetime.now(UTC)),
                                        "feed_status": state.get("feed_status", {}), "coverage": state.get("coverage", {}),
                                        "errors": state.get("errors", []), "counts": state.get("counts", {}),
                                        "discarded": state.get("discarded", {}), "summary": summary})
            for ev in state.get("events", []):
                store.insert(conn, "events", {
                    "id": ev["id"], "source_id": ev["source_id"], "feed_id": ev["feed_id"], "source_class": ev["source_class"],
                    "source_type": ev.get("source_type", "other"), "topic": ev.get("topic", "corporate"),
                    "trusted": ev["trusted"], "url": ev["url"], "published_utc": ev["published_utc"],
                    "observed_utc": ev["observed_utc"], "language": ev["language"], "title": ev.get("title"),
                    "text": ev["text"], "provenance": ev["provenance"], "metadata": ev.get("metadata", {}),
                    "text_hash": ev["text_hash"], "account_id": ev["account_id"], "match_state": ev["match_state"],
                    "match_reason": ev["match_reason"], "duplicate_of": ev["duplicate_of"], "dedupe_key": ev["dedupe_key"],
                    "run_id": run_id})
            if ctx.fail_persist_after_events:
                raise RuntimeError("simulated crash during persist (test hook)")
            for a in state.get("assessments", []):
                store.insert(conn, "assessments", a)
            for old, new in state.get("assessment_updates", []):
                conn.execute("UPDATE assessments SET superseded_by = ? WHERE id = ? AND superseded_by IS NULL", (new, old))
            touched = state.get("items", [])
            existing = {it["id"] for it in touched if conn.execute("SELECT 1 FROM items WHERE id = ?", (it["id"],)).fetchone()}
            for it in touched:  # new items first: superseded rows reference them
                if it["id"] not in existing:
                    store.insert(conn, "items", {k: v for k, v in it.items() if k in item_cols})
            for it in touched:
                if it["id"] in existing:
                    store.update(conn, "items", it["id"], {k: it[k] for k in ("colour", "score", "gates", "state", "alerted",
                                                                              "closed_reason", "closed_utc", "superseded_by",
                                                                              "sources", "duplicate_count", "last_renewed_utc")})
            for u in state.get("account_updates", []):
                store.update(conn, "accounts", u["id"], {k: v for k, v in u.items() if k != "id"})
            for c in state.get("status_changes", []):
                store.insert(conn, "account_history", c | {"run_id": run_id, "at_utc": iso(ctx.as_of)})
            for s in state.get("snapshots", []):
                store.insert(conn, "account_snapshots", s | {"run_id": run_id, "as_of": iso(ctx.as_of)})
            for item in state.get("outbox_items", []):
                delivered += store.insert(conn, "outbox", item | {"run_id": run_id, "created_utc": iso(ctx.as_of)}, ignore=True)
            if ctx.clock_update:
                for k, v in ctx.clock_update.items():
                    store.set_state(conn, k, v)
            if ctx.scope == "fictional":
                store.set_state(conn, "last_run_id", run_id)
        return {"counts": state.get("counts", {}) | {"delivered": delivered}}

    return load, match_dedupe, route_after_match, retrieve, extract, validate_and_score, aggregate, persist_queue


def build_graph(ctx: RunContext):
    load, match_dedupe, route, retrieve, extract, validate_and_score, aggregate, persist_queue = make_nodes(ctx)
    g = StateGraph(GraphState)
    for name, fn in [("load", load), ("match_dedupe", match_dedupe), ("retrieve", retrieve), ("extract", extract),
                     ("validate_and_score", validate_and_score), ("aggregate", aggregate), ("persist_queue", persist_queue)]:
        g.add_node(name, fn)
    g.add_edge(START, "load")
    g.add_edge("load", "match_dedupe")
    g.add_conditional_edges("match_dedupe", route, {"retrieve": "retrieve", "aggregate": "aggregate"})
    g.add_edge("retrieve", "extract")
    g.add_edge("extract", "validate_and_score")
    g.add_edge("validate_and_score", "aggregate")
    g.add_edge("aggregate", "persist_queue")
    g.add_edge("persist_queue", END)
    return g.compile()


# ============================================================================ public API

def run_scan(conn: sqlite3.Connection, *, mode: str = "replay", scope: str = "fictional", as_of: datetime | None = None,
             failed_feeds: set[str] | list[str] = (), include_negatives: bool = False, extractor: Extractor | None = None,
             clock_update: dict | None = None, fail_persist_after_events: bool = False) -> dict[str, Any]:
    as_of = as_of or parse_utc(store.get_state(conn, "as_of"))
    ctx = RunContext(conn=conn, extractor=extractor or make_extractor(mode), scope=scope, as_of=as_of,
                     failed_feeds=set(failed_feeds), include_negatives=include_negatives, clock_update=clock_update,
                     fail_persist_after_events=fail_persist_after_events)
    run_id = f"RUN-{as_of:%Y%m%d-%H%M}-{uuid.uuid4().hex[:6]}"
    result = build_graph(ctx).invoke({"run_id": run_id, "scope": scope, "as_of": iso(as_of), "mode": ctx.extractor.mode,
                                      "failed_feeds": sorted(ctx.failed_feeds), "errors": [],
                                      "started_utc": iso(datetime.now(UTC))})
    return {"run_id": run_id, "as_of": iso(as_of), "counts": result.get("counts", {}), "errors": result.get("errors", []),
            "duplicates": result.get("duplicates", []), "quarantined": result.get("quarantined", []),
            "coverage": result.get("coverage", {}), "discarded": result.get("discarded", {}),
            "status_changes": result.get("status_changes", [])}


def next_day(conn: sqlite3.Connection, **kwargs) -> dict[str, Any]:
    day = int(store.get_state(conn, "day", 1)) + 1
    as_of = day_to_dt(day)
    return run_scan(conn, as_of=as_of, clock_update={"day": day, "as_of": iso(as_of)}, **kwargs)


def roll_up_account(conn: sqlite3.Connection, account: dict, as_of: datetime, cfg: ScoutConfig | None = None) -> dict:
    cfg = cfg or store.scout_config(conn, account["owner"])[0]
    return scout.roll_up(account, store.items_for(conn, [account["id"]]), cfg, as_of)


def recompute_accounts(conn: sqlite3.Connection, account_ids: list[str], reason: str, as_of: datetime | None = None) -> list[dict]:
    """Re-roll accounts from stored items (no model calls): after feedback, overrides or a tuning change.
    Never clears a stale or pending account. Alerts for newly red items go out on the next scan."""
    as_of = as_of or parse_utc(store.get_state(conn, "as_of"))
    changes = []
    with store.tx(conn):
        for aid in account_ids:
            acc = store.get_account(conn, aid)
            if acc["current_status"] == "pending":
                continue
            roll = roll_up_account(conn, acc, as_of)
            for it in store.items_for(conn, [aid]):
                res = roll["items"][it["id"]]
                store.update(conn, "items", it["id"], {"colour": res["colour"], "score": res["score"], "gates": res["gates"]})
            new = roll["colour"] if not acc["stale"] else max(acc["current_status"], roll["colour"], key=lambda c: RANK.get(c, 0))
            store.update(conn, "accounts", aid, {"current_status": new, "current_score": roll["score"],
                                                 "status_reason": roll["narrative"], "account_state": roll["state"],
                                                 "driving_item_id": roll["driving_item_id"], "frozen": roll["frozen"],
                                                 "status_since": iso(as_of) if new != acc["current_status"] else acc["status_since"]})
            if new != acc["current_status"]:
                store.insert(conn, "account_history", {"account_id": aid, "old_colour": acc["current_status"],
                                                       "new_colour": new, "reason": reason, "run_id": None, "at_utc": iso(as_of)})
                changes.append({"account_id": aid, "old_colour": acc["current_status"], "new_colour": new})
    return changes


def preview_config(conn: sqlite3.Connection, owner: str, candidate: ScoutConfig, as_of: datetime | None = None) -> dict:
    """What would change for this AE's accounts under a candidate config. Read-only."""
    as_of = as_of or parse_utc(store.get_state(conn, "as_of"))
    current, _ = store.scout_config(conn, owner)
    rows = []
    for acc in store.list_accounts(conn, owner=owner):
        if acc["current_status"] == "pending":
            continue
        before = roll_up_account(conn, acc, as_of, current)
        after = roll_up_account(conn, acc, as_of, candidate)
        rows.append({"account_id": acc["id"], "name": acc["name"], "before": before["colour"], "after": after["colour"],
                     "score_before": before["score"], "score_after": after["score"], "state": after["state"]})
    count = lambda key: {c: sum(1 for r in rows if r[key] == c) for c in ("red", "yellow", "green")}  # noqa: E731
    return {"owner": owner, "before": count("before"), "after": count("after"),
            "changes": [r for r in rows if r["before"] != r["after"]], "accounts": rows}


def save_config(conn: sqlite3.Connection, owner: str, cfg: ScoutConfig, note: str) -> dict:
    as_of = parse_utc(store.get_state(conn, "as_of"))
    with store.tx(conn):
        version = store.save_scout_config(conn, owner, cfg, note or "tuning change", iso(as_of))
    changes = recompute_accounts(conn, [a["id"] for a in store.list_accounts(conn, owner=owner)],
                                 f"Signal Scout tuning v{version} by {owner}: {note or 'tuning change'}", as_of)
    return {"version": version, "changes": changes}


def apply_feedback(conn: sqlite3.Connection, *, assessment_id: str, reviewer: str, verdict: str, reason: str,
                   outcome: str = "unknown", as_of: datetime | None = None) -> None:
    """Record AE feedback. Dismiss closes the item for the AE (override) but never changes Scout rules."""
    if not (reason or "").strip():
        raise ValueError("A reason is required for feedback.")
    if verdict not in ("useful", "dismissed"):
        raise ValueError("verdict must be 'useful' or 'dismissed'")
    as_of = as_of or parse_utc(store.get_state(conn, "as_of"))
    asm = store.get_assessment(conn, assessment_id)
    if asm is None:
        raise ValueError(f"unknown assessment {assessment_id}")
    with store.tx(conn):
        store.insert(conn, "feedback", {"assessment_id": assessment_id, "reviewer": reviewer, "verdict": verdict,
                                        "reason": reason.strip(), "outcome": outcome, "at_utc": iso(as_of)})
        if verdict == "dismissed":
            for it in store.items_for(conn, [asm["account_id"]]):
                if it["assessment_id"] == assessment_id:
                    store.update(conn, "items", it["id"], {"state": "dismissed", "closed_utc": iso(as_of),
                                                           "closed_reason": f"dismissed by {reviewer}: {reason.strip()}"})
    if verdict == "dismissed":
        recompute_accounts(conn, [asm["account_id"]], f"AE override: dismissed by {reviewer}: {reason.strip()}", as_of)


def set_anti_signal_override(conn: sqlite3.Connection, account_id: str, override: bool, reviewer: str, reason: str) -> list[dict]:
    if not (reason or "").strip():
        raise ValueError("A reason is required to override an anti-signal.")
    with store.tx(conn):
        store.update(conn, "accounts", account_id, {"override_anti_signal": override})
    verb = "lifted" if override else "restored"
    return recompute_accounts(conn, [account_id], f"Anti-signal cap {verb} by {reviewer}: {reason.strip()}")


def replay_real_evidence(conn: sqlite3.Connection, mode: str = "replay", extractor: Extractor | None = None) -> dict:
    """Historical replay of the PKO announcement at its own date. Idempotent; no outbox."""
    return run_scan(conn, mode=mode, scope="real_historical", as_of=REAL_REPLAY_AS_OF, extractor=extractor)


def real_evidence_view(conn: sqlite3.Connection, today: datetime) -> dict:
    acc = store.get_account(conn, "PKO")
    items = store.items_for(conn, ["PKO"], states=None)
    cfg = scout.DEFAULT_CONFIG
    live = [it for it in items if it["state"] == "active"]
    today_roll = scout.roll_up(acc, live, cfg, today)
    aged_out = all((today - parse_utc(it["opened_utc"])).days > cfg.context_after_days for it in live) if live else True
    today_status = "archived" if items and aged_out else today_roll["colour"]
    return {"account": acc, "items": items, "replay_status": acc["current_status"], "today_status": today_status,
            "assessments": store.assessments_for(conn, "PKO")}


# ============================================================================ Scout Lab (sandbox)

def run_lab(conn: sqlite3.Connection, *, account: dict, items: list[dict], cfg: ScoutConfig, extractor: Extractor,
            owner: str | None = None, as_of: datetime | None = None, save: bool = True) -> dict:
    """Assess ad-hoc mock items for a sandbox account with a given config. Never touches the portfolio or outbox."""
    as_of = as_of or datetime.now(UTC).replace(microsecond=0)
    acc = {"id": account.get("id") or "LAB", "name": account["name"], "aliases": account.get("aliases") or [account["name"]],
           "country": account.get("country", "PL"), "owner": owner or "Lab", "open_opportunity": account.get("state") == "active",
           "last_contact": (as_of - timedelta(days=400 if account.get("state") == "dormant" else 10)).date().isoformat(),
           "override_anti_signal": bool(account.get("override_anti_signal"))}
    acc["account_state"] = scout.account_state(acc, as_of, cfg)
    results, roll_items = [], []
    for n, raw in enumerate(items, start=1):
        published = raw.get("published_at") or iso(as_of)
        ev = {"id": f"LAB-{n}", "source_id": f"LAB-{uuid.uuid4().hex[:8]}", "source_class": raw.get("source_class") or
              {"procurement": "procurement", "regulatory": "regulator", "earnings": "results", "job_ad": "careers",
               "linkedin": "sales_navigator", "press_release": "newsroom"}.get(raw.get("source_type", "news"), "press"),
              "source_type": raw.get("source_type", "news"), "topic": raw.get("topic"), "trusted": raw.get("source_type") in
              {"procurement", "regulatory", "earnings", "filing", "press_release", "job_ad"},
              "url": raw.get("url") or "https://example.org/", "published_utc": published, "language": raw.get("language", "en"),
              "title": raw.get("title", ""), "text": raw.get("body") or raw.get("title", ""), "metadata": {},
              "provenance": {"publisher": raw.get("publisher") or "Lab input (mock ingestion)", "trusted": False}}
        row = {"input": raw, "event": {k: ev[k] for k in ("id", "source_type", "url", "published_utc", "title", "trusted")}}
        try:
            x = extractor.extract(event=ev, account=acc, as_of=iso(as_of), references=[], cfg=cfg, context_items=roll_items)
        except ExtractionFailed as exc:
            results.append(row | {"error": str(exc)})
            continue
        repairs = policy.sanitize(x, ev)
        issues = policy.validate(x, ev, acc, as_of)
        xd = x.model_dump(mode="json")
        row |= {"assessment": xd, "issues": issues, "repairs": repairs}
        if not issues and x.category.value != "noise":
            roll_items.append(xd | {"id": ev["id"], "trusted": ev["trusted"], "opened_utc": published,
                                    "last_renewed_utc": published, "published_utc": published, "state": "active"})
        results.append(row)
    roll = scout.roll_up(acc, roll_items, cfg, as_of)
    for r in results:
        res = roll["items"].get(r["event"]["id"])
        if res:
            r["verdict"] = res
        elif "assessment" in r:
            r["verdict"] = {"colour": None if r["issues"] else "green", "score": scout.weighted_score(
                r["assessment"]["dimensions"], cfg), "gates": r["issues"] or ["noise: discarded"],
                "effective": "quarantined" if r["issues"] else "noise"}
    out = {"as_of": iso(as_of), "account": acc, "mode": extractor.mode, "model": extractor.model_name,
           "prompt_version": scout.prompt_version(cfg), "roll_up": {k: v for k, v in roll.items() if k != "items"},
           "items": results}
    if save:
        lab_id = f"LAB-{uuid.uuid4().hex[:10]}"
        with store.tx(conn):
            store.insert(conn, "lab_runs", {"id": lab_id, "owner": owner, "account_id": acc["id"], "mode": extractor.mode,
                                            "request": {"account": account, "items": items, "config": cfg.model_dump()},
                                            "result": out, "created_utc": iso(datetime.now(UTC))})
        out["lab_id"] = lab_id
    return out
