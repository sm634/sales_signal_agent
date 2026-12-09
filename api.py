"""Signal Scout HTTP API (FastAPI) and static host for the React frontend.

Run: `uvicorn api:app --port 8000` (after `npm run build` in frontend/), then open http://localhost:8000.
The OpenAI key stays server-side; the browser never sees it. Nothing here contacts prospects or sends real email.
"""
from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

import graph  # noqa: E402
import store  # noqa: E402
from monitor import chat_agent, feeds, scout, views  # noqa: E402
from monitor.clock import iso  # noqa: E402
from monitor.extraction import (DEFAULT_MODEL, ExtractionFailed, LabFixtureExtractor, lab_demo,  # noqa: E402
                                live_available, make_extractor)

app = FastAPI(title="Signal Scout", version="2.0")
DIST = ROOT / "frontend" / "dist"


def db() -> Iterator[Any]:
    conn = store.connect()
    try:
        yield conn
    finally:
        conn.close()


def _settings(conn) -> dict:
    return {"mode": store.get_state(conn, "mode", "replay"),
            "failed_feeds": store.get_state(conn, "failed_feeds", []),
            "include_negatives": store.get_state(conn, "include_negatives", False)}


def _owner_email(conn, owner: str | None) -> str | None:
    if not owner:
        return None
    accs = store.list_accounts(conn, owner=owner)
    return accs[0]["owner_email"] if accs else None


def _404(what: str):
    raise HTTPException(404, f"{what} not found")


# ------------------------------------------------------------------ state & clock

@app.get("/api/state")
def state(conn=Depends(db)):


    unread: dict[str, int] = {}
    for o in store.outbox_for(conn):
        if not o["read"]:
            unread[o["recipient"]] = unread.get(o["recipient"], 0) + 1
    owners = [{"name": o, "email": _owner_email(conn, o), "unread": unread.get(_owner_email(conn, o), 0)}
              for o in store.owners(conn)]
    return {"clock": views.clock(conn), "owners": owners, "settings": _settings(conn),
            "live_available": live_available(), "model": os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL,
            "feeds": [{"feed_id": f["feed_id"], "publisher": f["publisher"], "markets": f["markets"],
                       "source_class": f["source_class"]} for f in feeds.load_manifest("fictional").values()],
            "counts": store.status_counts(conn), "topics": feeds.TOPICS,
            "signal_types": scout.SIGNAL_TYPE_LABELS, "suggested_prompts": chat_agent.SUGGESTED_PROMPTS}


class SettingsIn(BaseModel):
    mode: str | None = None
    failed_feeds: list[str] | None = None
    include_negatives: bool | None = None


@app.post("/api/settings")
def set_settings(body: SettingsIn, conn=Depends(db)):
    if body.mode is not None:
        if body.mode not in ("replay", "live"):
            raise HTTPException(400, "mode must be replay or live")
        if body.mode == "live" and not live_available():
            raise HTTPException(400, "Live mode needs OPENAI_API_KEY in .env on the server")
    with store.tx(conn):
        for k, v in body.model_dump(exclude_none=True).items():
            store.set_state(conn, k, v)
    return _settings(conn)


def _run(conn, fn) -> dict:
    s = _settings(conn)
    try:
        return fn(conn, mode=s["mode"], failed_feeds=set(s["failed_feeds"]), include_negatives=s["include_negatives"])
    except ExtractionFailed as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/scan")
def scan(conn=Depends(db)):
    return _run(conn, graph.run_scan)


@app.post("/api/next-day")
def next_day(conn=Depends(db)):
    return _run(conn, graph.next_day)


@app.post("/api/reset")
def reset():
    store.reset_demo()
    conn = store.connect()
    conn.close()
    return {"ok": True}


# ------------------------------------------------------------------ portfolio, accounts, evidence, sources

@app.get("/api/portfolio")
def portfolio(owner: str | None = None, conn=Depends(db)):
    return views.portfolio(conn, owner or None)


@app.get("/api/accounts/{account_id}")
def account(account_id: str, conn=Depends(db)):
    return views.account_view(conn, account_id) or _404("account")


@app.get("/api/events/{event_id}")
def event(event_id: str, conn=Depends(db)):
    return views.event_view(conn, event_id) or _404("event")


@app.get("/api/sources")
def sources(owner: str | None = None, conn=Depends(db)):
    return views.sources_view(conn, owner or None)


@app.get("/api/changes")
def changes(days: int = 3, owner: str | None = None, conn=Depends(db)):
    return views.changes_since(conn, days, owner or None)


@app.get("/api/review")
def review(conn=Depends(db)):
    return views.review_queue(conn)


class FeedbackIn(BaseModel):
    assessment_id: str
    reviewer: str
    verdict: str
    reason: str
    outcome: str = "unknown"


@app.post("/api/feedback")
def feedback(body: FeedbackIn, conn=Depends(db)):
    try:
        graph.apply_feedback(conn, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


class OverrideIn(BaseModel):
    override: bool
    reviewer: str
    reason: str


@app.post("/api/accounts/{account_id}/override")
def override(account_id: str, body: OverrideIn, conn=Depends(db)):
    if not store.get_account(conn, account_id):
        _404("account")
    try:
        return {"changes": graph.set_anti_signal_override(conn, account_id, body.override, body.reviewer, body.reason)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


# ------------------------------------------------------------------ inbox (simulated Outlook)

@app.get("/api/inbox")
def inbox(owner: str | None = None, conn=Depends(db)):
    return [{k: o[k] for k in ("id", "kind", "account_id", "recipient", "subject", "created_utc", "read", "delivery_key")}
            for o in store.outbox_for(conn, _owner_email(conn, owner))]


@app.get("/api/inbox/{msg_id}")
def message(msg_id: int, conn=Depends(db)):
    r = store.row(conn.execute("SELECT * FROM outbox WHERE id = ?", (msg_id,)).fetchone()) or _404("message")
    r.pop("eml", None)
    return r


@app.post("/api/inbox/{msg_id}/read")
def mark_read(msg_id: int, conn=Depends(db)):
    with store.tx(conn):
        conn.execute("UPDATE outbox SET read = 1 WHERE id = ?", (msg_id,))
    return {"ok": True}


@app.get("/api/inbox/{msg_id}/eml")
def message_eml(msg_id: int, conn=Depends(db)):
    r = conn.execute("SELECT eml, kind, id FROM outbox WHERE id = ?", (msg_id,)).fetchone() or _404("message")
    return Response(r[0], media_type="message/rfc822",
                    headers={"Content-Disposition": f'attachment; filename="signal-scout-{r[1]}-{r[2]}.eml"'})


# ------------------------------------------------------------------ Signal Scout tuning

def _owner_or_first(conn, owner: str | None) -> str:
    owners = store.owners(conn)
    if owner and owner in owners:
        return owner
    if owner:
        raise HTTPException(404, f"unknown AE '{owner}'")
    return owners[0]


@app.get("/api/scout/config")
def scout_config(owner: str | None = None, conn=Depends(db)):
    who = _owner_or_first(conn, owner)
    cfg, version = store.scout_config(conn, who)
    return {"owner": who, "version": version, "config": cfg.model_dump(), "defaults": scout.DEFAULT_CONFIG.model_dump(),
            "signal_types": scout.SIGNAL_TYPE_LABELS, "prompt_version": scout.prompt_version(cfg, version),
            "history": [{k: h[k] for k in ("version", "note", "created_utc")} for h in store.config_history(conn, who)]}


class ConfigIn(BaseModel):
    owner: str | None = None
    config: dict
    note: str = ""


def _cfg(data: dict) -> scout.ScoutConfig:
    try:
        return scout.ScoutConfig.model_validate(data)
    except ValidationError as exc:
        raise HTTPException(400, "; ".join(e["msg"] for e in exc.errors())) from exc


@app.post("/api/scout/preview")
def scout_preview(body: ConfigIn, conn=Depends(db)):
    return graph.preview_config(conn, _owner_or_first(conn, body.owner), _cfg(body.config))


@app.put("/api/scout/config")
def scout_save(body: ConfigIn, conn=Depends(db)):
    who = _owner_or_first(conn, body.owner)
    return graph.save_config(conn, who, _cfg(body.config), body.note)


@app.post("/api/scout/prompt")
def scout_prompt(body: ConfigIn):
    cfg = _cfg(body.config)
    return {"prompt": scout.render_prompt(cfg), "prompt_version": scout.prompt_version(cfg)}


# ------------------------------------------------------------------ Scout Lab (sandbox, mock ingestion)

@app.get("/api/lab/demo")
def lab_demo_data(conn=Depends(db)):
    d = lab_demo()
    now = views.as_of(conn)
    items = [it | {"published_at": iso(now - timedelta(days=it.get("days_ago", 0)))} for it in d["items"]]
    return {"account": d["account"], "items": items, "remit_instruction": d["remit_instruction"]}


class LabIn(BaseModel):
    owner: str | None = None
    account: dict
    items: list[dict]
    config: dict | None = None
    custom_instructions: str | None = None
    mode: str = "replay"


@app.post("/api/lab/run")
def lab_run(body: LabIn, conn=Depends(db)):
    who = body.owner or None
    base = _cfg(body.config) if body.config else (store.scout_config(conn, who)[0] if who else scout.DEFAULT_CONFIG)
    if body.custom_instructions is not None:
        base = base.model_copy(update={"custom_instructions": body.custom_instructions})
    if not body.items:
        raise HTTPException(400, "add at least one item")
    if body.mode == "live":
        if not live_available():
            raise HTTPException(400, "Live mode needs OPENAI_API_KEY in .env on the server")
        extractor = make_extractor("live")
    else:
        extractor = LabFixtureExtractor()
    return graph.run_lab(conn, account=body.account, items=body.items, cfg=base, extractor=extractor, owner=who,
                         as_of=views.as_of(conn))


@app.get("/api/lab/runs")
def lab_runs(conn=Depends(db)):
    return [{k: r[k] for k in ("id", "owner", "account_id", "mode", "created_utc")} | {
        "colour": r["result"]["roll_up"]["colour"], "n_items": len(r["result"]["items"])}
        for r in store.rows(conn.execute("SELECT * FROM lab_runs ORDER BY created_utc DESC LIMIT 20"))]


# ------------------------------------------------------------------ audit, PKO history, chat

@app.get("/api/audit")
def audit(account_id: str | None = None, conn=Depends(db)):
    where, args = ("WHERE a.account_id = ?", [account_id]) if account_id else ("", [])
    asm = store.rows(conn.execute(
        "SELECT a.id, a.event_id, a.account_id, a.category, a.signal_type, a.score, a.colour, a.validation, "
        "a.policy_reasons, a.gates, a.model, a.mode, a.prompt_version, a.config_version, a.created_utc, "
        "a.superseded_by, a.error, json_extract(a.extraction, '$.english_summary') AS english_summary, e.source_type, e.topic "
        f"FROM assessments a JOIN events e ON e.id = a.event_id {where} ORDER BY a.created_utc DESC, a.rowid DESC", args))
    return {
        "runs": store.rows(conn.execute("SELECT id, scope, as_of, mode, started_utc, finished_utc, feed_status, coverage, "
                                        "errors, counts, discarded, summary FROM runs ORDER BY started_utc DESC LIMIT 50")),
        "history": store.history_for(conn, account_id)[:200],
        "assessments": asm,
        "feedback": store.rows(conn.execute("SELECT f.*, a.account_id FROM feedback f JOIN assessments a "
                                            "ON a.id = f.assessment_id ORDER BY f.at_utc DESC")),
        "rejected_rows": store.rows(conn.execute("SELECT * FROM rejected_rows")),
        "configs": store.rows(conn.execute("SELECT owner, version, note, created_utc FROM scout_configs "
                                           "ORDER BY created_utc DESC")),
        "review": views.review_queue(conn),
    }


@app.get("/api/pko")
def pko(conn=Depends(db)):
    v = graph.real_evidence_view(conn, views.as_of(conn))
    v["events"] = [views.event_view(conn, e[0]) for e in conn.execute("SELECT id FROM events WHERE account_id = 'PKO'")]
    v["background"] = json.loads((ROOT / "fixtures" / "real_evidence" / "pko_background.json").read_text(encoding="utf-8"))
    return v


@app.post("/api/pko/replay")
def pko_replay(conn=Depends(db)):
    return graph.replay_real_evidence(conn, mode=_settings(conn)["mode"])


class ChatIn(BaseModel):
    message: str
    thread_id: str | None = None
    owner: str | None = None


@app.post("/api/chat")
def chat(body: ChatIn):
    if not body.message.strip():
        raise HTTPException(400, "empty message")
    if not live_available():
        return {"answer": "The Signal Scout chat needs an OpenAI key (OPENAI_API_KEY in the server's .env). "
                          "Everything else in the demo works offline.", "tool_calls": [], "thread_id": body.thread_id}
    tid = body.thread_id or uuid.uuid4().hex
    try:
        return chat_agent.chat(body.message.strip()[:2000], thread_id=tid, owner=body.owner or None,
                               conn_factory=store.connect)
    except Exception as exc:  # surface model/network errors to the UI instead of a 500 page
        raise HTTPException(502, f"chat failed: {type(exc).__name__}: {str(exc)[:300]}") from exc


# ------------------------------------------------------------------ frontend

if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        _404("endpoint")
    f = DIST / path
    if path and f.is_file():
        return FileResponse(f)
    if (DIST / "index.html").exists():
        return FileResponse(DIST / "index.html")
    return Response("Frontend not built. Run: cd frontend && npm install && npm run build", media_type="text/plain")
