"""SQLite persistence for the local demo. One file, foreign keys on, nothing deleted except on explicit Reset."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from monitor import seed
from monitor.clock import DAY1, iso
from monitor.scout import DEFAULT_CONFIG, ScoutConfig, config_from_json

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "data" / "demo.db"
FIXTURES = ROOT / "fixtures"
SCHEMA_VERSION = 2  # bump when tables change; an older demo DB is rebuilt (it only holds replayable demo state)

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sector TEXT NOT NULL,
    owner TEXT NOT NULL,
    owner_email TEXT NOT NULL,
    country TEXT NOT NULL,
    assets_eur_bn REAL,
    aliases TEXT NOT NULL,
    last_contact TEXT,
    open_opportunity INTEGER NOT NULL DEFAULT 0,
    portfolio TEXT NOT NULL DEFAULT 'fictional',
    current_status TEXT NOT NULL DEFAULT 'pending',
    current_score REAL NOT NULL DEFAULT 0,
    status_reason TEXT NOT NULL DEFAULT 'Never scanned: pending coverage',
    account_state TEXT NOT NULL DEFAULT 'standard',
    driving_item_id TEXT,
    frozen INTEGER NOT NULL DEFAULT 0,
    override_anti_signal INTEGER NOT NULL DEFAULT 0,
    stale INTEGER NOT NULL DEFAULT 0,
    coverage_state TEXT NOT NULL DEFAULT 'pending',
    status_since TEXT,
    last_scan_utc TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    as_of TEXT NOT NULL,
    mode TEXT NOT NULL,
    started_utc TEXT NOT NULL,
    finished_utc TEXT,
    feed_status TEXT NOT NULL DEFAULT '{}',
    coverage TEXT NOT NULL DEFAULT '{}',
    errors TEXT NOT NULL DEFAULT '[]',
    counts TEXT NOT NULL DEFAULT '{}',
    discarded TEXT NOT NULL DEFAULT '{}',
    summary TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL UNIQUE,
    feed_id TEXT NOT NULL,
    source_class TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'other',
    topic TEXT NOT NULL DEFAULT 'corporate',
    trusted INTEGER NOT NULL,
    url TEXT NOT NULL,
    published_utc TEXT NOT NULL,
    observed_utc TEXT NOT NULL,
    language TEXT NOT NULL,
    title TEXT,
    text TEXT NOT NULL,
    provenance TEXT NOT NULL,
    metadata TEXT NOT NULL DEFAULT '{}',
    text_hash TEXT NOT NULL,
    account_id TEXT REFERENCES accounts(id),
    match_state TEXT NOT NULL,
    match_reason TEXT,
    duplicate_of TEXT REFERENCES events(id),
    dedupe_key TEXT,
    run_id TEXT REFERENCES runs(id)
);
CREATE INDEX IF NOT EXISTS ix_events_hash ON events(text_hash);
CREATE INDEX IF NOT EXISTS ix_events_dedupe ON events(dedupe_key);
CREATE TABLE IF NOT EXISTS assessments (
    id TEXT PRIMARY KEY,
    run_id TEXT REFERENCES runs(id),
    event_id TEXT NOT NULL REFERENCES events(id),
    account_id TEXT REFERENCES accounts(id),
    extraction TEXT NOT NULL DEFAULT '{}',
    category TEXT,
    signal_type TEXT,
    use_case TEXT,
    topic TEXT,
    score REAL,
    colour TEXT,
    gates TEXT NOT NULL DEFAULT '[]',
    validation TEXT NOT NULL,
    policy_reasons TEXT NOT NULL DEFAULT '[]',
    project_key TEXT,
    evidence_refs TEXT NOT NULL DEFAULT '[]',
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    policy_version TEXT NOT NULL,
    config_version TEXT,
    mode TEXT NOT NULL,
    superseded_by TEXT REFERENCES assessments(id),
    error TEXT,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id),
    assessment_id TEXT NOT NULL REFERENCES assessments(id),
    event_id TEXT NOT NULL REFERENCES events(id),
    project_key TEXT,
    tender_ref TEXT,
    category TEXT NOT NULL,
    signal_type TEXT,
    topic TEXT,
    deadline TEXT,
    colour TEXT NOT NULL DEFAULT 'green',
    score REAL NOT NULL DEFAULT 0,
    gates TEXT NOT NULL DEFAULT '[]',
    state TEXT NOT NULL,
    headline TEXT,
    opened_utc TEXT NOT NULL,
    last_renewed_utc TEXT,
    alerted INTEGER NOT NULL DEFAULT 0,
    closed_reason TEXT,
    closed_utc TEXT,
    superseded_by TEXT REFERENCES items(id),
    sources TEXT NOT NULL DEFAULT '[]',
    duplicate_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS account_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL REFERENCES accounts(id),
    old_colour TEXT NOT NULL,
    new_colour TEXT NOT NULL,
    reason TEXT NOT NULL,
    run_id TEXT REFERENCES runs(id),
    at_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS account_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id),
    as_of TEXT NOT NULL,
    account_id TEXT NOT NULL REFERENCES accounts(id),
    colour TEXT NOT NULL,
    score REAL NOT NULL,
    stale INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_id TEXT NOT NULL REFERENCES assessments(id),
    reviewer TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('useful', 'dismissed')),
    reason TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    outcome TEXT NOT NULL DEFAULT 'unknown' CHECK (outcome IN ('unknown', 'meeting', 'opportunity', 'lost')),
    at_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    delivery_key TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    account_id TEXT REFERENCES accounts(id),
    recipient TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    eml BLOB NOT NULL,
    status TEXT NOT NULL DEFAULT 'delivered',
    run_id TEXT REFERENCES runs(id),
    created_utc TEXT NOT NULL,
    read INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS scout_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner TEXT NOT NULL,
    version INTEGER NOT NULL,
    config TEXT NOT NULL,
    note TEXT,
    created_utc TEXT NOT NULL,
    UNIQUE (owner, version)
);
CREATE TABLE IF NOT EXISTS lab_runs (
    id TEXT PRIMARY KEY,
    owner TEXT,
    account_id TEXT,
    mode TEXT NOT NULL,
    request TEXT NOT NULL,
    result TEXT NOT NULL,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rejected_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    line INTEGER,
    raw TEXT NOT NULL,
    reason TEXT NOT NULL,
    logged_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS app_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

JSON_COLS = {"aliases", "feed_status", "coverage", "errors", "counts", "summary", "provenance", "metadata",
             "evidence_refs", "policy_reasons", "raw", "extraction", "gates", "sources", "discarded", "config",
             "request", "result"}
BOOL_COLS = ("open_opportunity", "stale", "trusted", "alerted", "read", "frozen", "override_anti_signal")


def db_path() -> Path:
    return Path(os.environ.get("SSM_DB_PATH", DEFAULT_DB))


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(path or db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = _open(path)
    if _stale_schema(conn):
        conn.close()
        reset_demo(path)
        conn = _open(path)
    conn.executescript(SCHEMA)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    if conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 0:
        _seed(conn)
    return conn


def _open(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _stale_schema(conn: sqlite3.Connection) -> bool:
    """True for a non-empty DB written by an older schema (e.g. the v1 Streamlit demo)."""
    has_tables = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0] > 0
    return has_tables and conn.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION


def reset_demo(path: Path | str | None = None) -> None:
    """Delete only the local demo database (and its WAL files). Called from the explicit Reset action."""
    path = Path(path or db_path())
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(path) + suffix)
        if p.exists():
            p.unlink()


@contextmanager
def tx(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS & d.keys():
        if isinstance(d[k], str):
            d[k] = json.loads(d[k])
    for k in BOOL_COLS:
        if k in d and d[k] is not None:
            d[k] = bool(d[k])
    return d


def rows(cur) -> list[dict]:
    return [row(r) for r in cur.fetchall()]


def _vals(data: dict) -> list:
    out = []
    for k, v in data.items():
        if k in JSON_COLS and not isinstance(v, str | None):
            v = json.dumps(v, ensure_ascii=False)
        out.append(int(v) if isinstance(v, bool) else v)
    return out


def insert(conn: sqlite3.Connection, table: str, data: dict, *, ignore: bool = False) -> int:
    cols = list(data)
    verb = "INSERT OR IGNORE" if ignore else "INSERT"
    cur = conn.execute(f"{verb} INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", _vals(data))
    return cur.rowcount


def update(conn: sqlite3.Connection, table: str, key: str, data: dict) -> None:
    sets = ", ".join(f"{k} = ?" for k in data)
    conn.execute(f"UPDATE {table} SET {sets} WHERE id = ?", [*_vals(data), key])


# ---------------------------------------------------------------- app state

def get_state(conn: sqlite3.Connection, key: str, default: Any = None) -> Any:
    r = conn.execute("SELECT value FROM app_state WHERE key = ?", (key,)).fetchone()
    return json.loads(r[0]) if r else default


def set_state(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute("INSERT INTO app_state(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                 (key, json.dumps(value)))


# ---------------------------------------------------------------- Scout configuration (per AE, versioned)

def scout_config(conn, owner: str | None) -> tuple[ScoutConfig, int]:
    """Latest saved config for an AE, or the defaults (version 0)."""
    if not owner:
        return DEFAULT_CONFIG, 0
    r = conn.execute("SELECT config, version FROM scout_configs WHERE owner = ? ORDER BY version DESC LIMIT 1",
                     (owner,)).fetchone()
    return (config_from_json(r[0]), r[1]) if r else (DEFAULT_CONFIG, 0)


def save_scout_config(conn, owner: str, cfg: ScoutConfig, note: str, at_utc: str) -> int:
    version = scout_config(conn, owner)[1] + 1
    insert(conn, "scout_configs", {"owner": owner, "version": version, "config": cfg.model_dump_json(),
                                   "note": note, "created_utc": at_utc})
    return version


def config_history(conn, owner: str) -> list[dict]:
    return rows(conn.execute("SELECT id, owner, version, note, created_utc, config FROM scout_configs WHERE owner = ? "
                             "ORDER BY version DESC", (owner,)))


# ---------------------------------------------------------------- queries

def list_accounts(conn, portfolio: str = "fictional", owner: str | None = None) -> list[dict]:
    q = "SELECT * FROM accounts WHERE portfolio = ?"
    args: list[Any] = [portfolio]
    if owner:
        q += " AND owner = ?"
        args.append(owner)
    return rows(conn.execute(q + " ORDER BY id", args))


def get_account(conn, account_id: str) -> dict | None:
    return row(conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone())


def owners(conn) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT owner FROM accounts WHERE portfolio='fictional' GROUP BY owner ORDER BY MIN(rowid)")]


def get_event(conn, event_id: str) -> dict | None:
    return row(conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone())


def ingested_source_ids(conn) -> set[str]:
    return {r[0] for r in conn.execute("SELECT source_id FROM events")}


def event_by_hash(conn, h: str) -> str | None:
    r = conn.execute("SELECT id FROM events WHERE text_hash = ? AND duplicate_of IS NULL ORDER BY observed_utc LIMIT 1", (h,)).fetchone()
    return r[0] if r else None


def event_by_dedupe_key(conn, key: str) -> str | None:
    r = conn.execute("SELECT id FROM events WHERE dedupe_key = ? AND duplicate_of IS NULL ORDER BY observed_utc LIMIT 1", (key,)).fetchone()
    return r[0] if r else None


ITEM_SELECT = (
    "SELECT i.*, a.extraction, a.model, a.mode, a.prompt_version, a.config_version, e.trusted, e.published_utc, "
    "e.observed_utc, e.url, e.title, e.language, e.feed_id, e.source_class, e.source_type, e.provenance "
    "FROM items i JOIN assessments a ON a.id = i.assessment_id JOIN events e ON e.id = i.event_id")


def _flatten_item(d: dict) -> dict:
    x = d.pop("extraction", {}) or {}
    for k, v in x.items():
        d.setdefault(k, v)
    return d


def items_for(conn, account_ids: list[str], states: tuple[str, ...] | None = ("active",)) -> list[dict]:
    """Items joined with their Scout extraction fields and source metadata (flattened)."""
    if not account_ids:
        return []
    q = ITEM_SELECT + f" WHERE i.account_id IN ({','.join('?' * len(account_ids))})"
    args: list[Any] = list(account_ids)
    if states:
        q += f" AND i.state IN ({','.join('?' * len(states))})"
        args += list(states)
    return [_flatten_item(d) for d in rows(conn.execute(q + " ORDER BY i.opened_utc", args))]


def get_item(conn, item_id: str) -> dict | None:
    r = row(conn.execute(ITEM_SELECT + " WHERE i.id = ?", (item_id,)).fetchone())
    return _flatten_item(r) if r else None


def get_assessment(conn, assessment_id: str) -> dict | None:
    return row(conn.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone())


def assessments_for(conn, account_id: str) -> list[dict]:
    return rows(conn.execute(
        "SELECT a.*, e.source_class, e.source_type, e.topic AS event_topic, e.url, e.published_utc, e.observed_utc, "
        "e.language, e.title, e.feed_id, e.trusted, e.provenance FROM assessments a JOIN events e ON e.id = a.event_id "
        "WHERE a.account_id = ? ORDER BY a.created_utc DESC, a.rowid DESC", (account_id,)))


def feedback_for(conn, assessment_id: str) -> list[dict]:
    return rows(conn.execute("SELECT * FROM feedback WHERE assessment_id = ? ORDER BY at_utc, id", (assessment_id,)))


def reviewed_cases(conn, as_of: str) -> list[dict]:
    """Assessments with at least one feedback record dated at or before as_of (latest feedback wins)."""
    return rows(conn.execute(
        """
        SELECT a.id AS assessment_id, a.category, a.signal_type, a.use_case, a.colour, a.created_utc, a.event_id,
               json_extract(a.extraction, '$.english_summary') AS english_summary,
               json_extract(a.extraction, '$.event') AS event,
               acc.id AS account_id, acc.name AS account_name, acc.country,
               f.verdict, f.reason, f.outcome, f.reviewer, f.at_utc AS feedback_utc
        FROM feedback f
        JOIN assessments a ON a.id = f.assessment_id
        JOIN accounts acc ON acc.id = a.account_id
        WHERE f.at_utc <= ? AND a.created_utc <= ?
          AND f.id = (SELECT MAX(f2.id) FROM feedback f2 WHERE f2.assessment_id = f.assessment_id AND f2.at_utc <= ?)
        """, (as_of, as_of, as_of)))


def outbox_for(conn, recipient: str | None = None) -> list[dict]:
    q, args = "SELECT * FROM outbox", []
    if recipient:
        q += " WHERE recipient = ?"
        args.append(recipient)
    return rows(conn.execute(q + " ORDER BY id DESC", args))


def history_for(conn, account_id: str | None = None) -> list[dict]:
    q, args = "SELECT * FROM account_history", []
    if account_id:
        q += " WHERE account_id = ?"
        args.append(account_id)
    return rows(conn.execute(q + " ORDER BY id DESC", args))


def snapshots_for(conn, account_ids: list[str] | None = None) -> list[dict]:
    """Last snapshot per account per as_of date (reruns on the same day keep the latest)."""
    q = ("SELECT s.* FROM account_snapshots s WHERE s.id IN (SELECT MAX(id) FROM account_snapshots "
         "GROUP BY account_id, substr(as_of, 1, 10))")
    args: list[Any] = []
    if account_ids:
        q += f" AND s.account_id IN ({','.join('?' * len(account_ids))})"
        args += account_ids
    return rows(conn.execute(q + " ORDER BY s.as_of, s.account_id", args))


def status_counts(conn, owner: str | None = None, portfolio: str = "fictional") -> dict[str, int]:
    counts = {"red": 0, "yellow": 0, "green": 0, "pending": 0, "stale": 0}
    for a in list_accounts(conn, portfolio, owner):
        counts[a["current_status"]] = counts.get(a["current_status"], 0) + 1
        counts["stale"] += int(a["stale"])
    return counts


# ---------------------------------------------------------------- seeding

def _seed(conn: sqlite3.Connection) -> None:
    accepted, rejected = seed.load_accounts()
    now = iso(DAY1)
    with tx(conn):
        for a in accepted + seed.REAL_ACCOUNTS:
            insert(conn, "accounts", dict(a))
        for r in rejected:
            insert(conn, "rejected_rows", {"source": "fixtures/accounts.csv", "line": r["line"], "raw": r["row"],
                                           "reason": r["reason"], "logged_utc": now})
        _seed_history(conn)
        set_state(conn, "day", 1)
        set_state(conn, "as_of", now)
        set_state(conn, "last_seen_outbox", 0)


def _seed_history(conn: sqlite3.Connection) -> None:
    """Earlier reviewed cases (Oct 2026) used only as retrieval context. They never drive status."""
    from monitor.feeds import DEFAULT_TOPIC, SOURCE_TYPE, load_manifest
    from monitor.matching import text_hash

    manifest = load_manifest()
    seeds = json.loads((FIXTURES / "seed_feedback.json").read_text(encoding="utf-8"))
    records = {json.loads(line)["source_id"]: json.loads(line)
               for line in (FIXTURES / "snapshots" / "history_seed.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()}
    insert(conn, "runs", {"id": "RUN-SEED", "scope": "fictional", "as_of": "2026-10-31T00:00:00Z", "mode": "seed",
                          "started_utc": "2026-10-31T00:00:00Z", "finished_utc": "2026-10-31T00:00:00Z",
                          "summary": {"note": "seeded reviewed cases for retrieval"}})
    for s in seeds:
        rec = records[s["source_id"]]
        feed = manifest[rec["feed_id"]]
        x = json.loads((FIXTURES / "extractions" / f"{rec['source_id']}.json").read_text(encoding="utf-8"))
        topic = rec.get("metadata", {}).get("topic") or DEFAULT_TOPIC.get(feed["source_class"], "corporate")
        insert(conn, "events", {
            "id": rec["source_id"], "source_id": rec["source_id"], "feed_id": rec["feed_id"],
            "source_class": feed["source_class"], "source_type": SOURCE_TYPE.get(feed["source_class"], "other"),
            "topic": topic, "trusted": feed["trusted"], "url": rec["url"],
            "published_utc": rec["published_utc"], "observed_utc": rec["observed_utc"], "language": rec["language"],
            "title": rec.get("title"), "text": rec["text"], "provenance": provenance(feed),
            "metadata": rec.get("metadata", {}), "text_hash": text_hash(rec["text"]), "account_id": s["account_id"],
            "match_state": "matched", "match_reason": "seeded history", "run_id": "RUN-SEED"})
        insert(conn, "assessments", {
            "id": f"ASM-SEED-{rec['source_id']}", "run_id": "RUN-SEED", "event_id": rec["source_id"],
            "account_id": s["account_id"], "extraction": x, "category": x["category"], "signal_type": x["signal_type"],
            "use_case": x["use_case"], "topic": topic, "score": s["score"], "colour": s["colour"],
            "policy_reasons": s["policy_reasons"], "validation": "ok", "model": "fixture",
            "prompt_version": "signal-scout-1.0", "policy_version": "guards-v2", "mode": "seed",
            "created_utc": rec["observed_utc"]})
        insert(conn, "feedback", {"assessment_id": f"ASM-SEED-{rec['source_id']}", "reviewer": s["reviewer"],
                                  "verdict": s["verdict"], "reason": s["reason"], "outcome": s["outcome"],
                                  "at_utc": s["at_utc"]})


def provenance(feed: dict) -> dict:
    return {"publisher": feed["publisher"], "feed_id": feed["feed_id"], "trusted": feed["trusted"],
            "simulated": feed.get("simulated", True), "method": feed.get("method", "fixture replay")}
