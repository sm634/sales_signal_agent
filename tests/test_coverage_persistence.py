import pytest

import graph
import store
from tests.conftest import advance_to, statuses


def test_failed_market_on_first_scan_is_pending_not_green(conn):
    r = graph.run_scan(conn, failed_feeds={"hu-regulator"})
    hu = [a for a in store.list_accounts(conn) if a["country"] == "HU"]
    assert all(a["stale"] and a["current_status"] != "green" for a in hu)  # never green on a failed scan
    hu03 = next(a for a in hu if a["id"] == "HU03")
    assert hu03["current_status"] == "yellow"  # positive evidence from the healthy results feed still shows
    counts = store.status_counts(conn)
    assert counts["pending"] == 9 and counts["green"] == 27
    assert any(e.get("feed_id") == "hu-regulator" for e in r["errors"])
    graph.next_day(conn)  # recovery catches up the missed regulator decision
    assert statuses(conn)["HU01"] == "yellow" and store.status_counts(conn)["pending"] == 0


def test_failure_after_success_retains_status_with_stale_flag(conn):
    advance_to(conn, 1)
    graph.next_day(conn, failed_feeds={"hu-regulator"})
    hu01 = store.get_account(conn, "HU01")
    assert hu01["current_status"] == "yellow" and hu01["stale"] and "STALE" in hu01["status_reason"]
    assert not store.get_account(conn, "PL01")["stale"]


def test_restart_persistence(db_path):
    c = store.connect(db_path)
    advance_to(c, 2)
    before = (statuses(c), len(store.outbox_for(c)), store.get_state(c, "day"))
    c.close()
    c2 = store.connect(db_path)
    assert (statuses(c2), len(store.outbox_for(c2)), store.get_state(c2, "day")) == before
    assert graph.run_scan(c2)["counts"]["delivered"] == 0
    c2.close()


def test_persist_is_atomic(conn):
    with pytest.raises(RuntimeError):
        graph.run_scan(conn, fail_persist_after_events=True)
    assert conn.execute("SELECT COUNT(*) FROM events WHERE run_id != 'RUN-SEED'").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 0
    assert store.status_counts(conn)["pending"] == 40
    graph.run_scan(conn)
    assert store.status_counts(conn)["red"] == 1


def test_snapshots_give_a_colour_per_account_per_day(conn):
    advance_to(conn, 3)
    graph.run_scan(conn)  # same-day rerun keeps one snapshot per day
    snaps = [s for s in store.snapshots_for(conn, ["PL01"])]
    assert [s["colour"] for s in snaps] == ["yellow", "red", "green"]


def test_reset_only_removes_demo_db(db_path):
    c = store.connect(db_path)
    advance_to(c, 1)
    c.close()
    sibling = db_path.parent / "keep.txt"
    sibling.write_text("x")
    store.reset_demo(db_path)
    assert not db_path.exists() and sibling.exists()


def test_db_from_an_older_schema_is_rebuilt(tmp_path):
    import sqlite3

    import store
    old = tmp_path / "old.db"
    c = sqlite3.connect(old)
    c.execute("CREATE TABLE assessments (id TEXT PRIMARY KEY, event_category TEXT)")  # v1 shape, user_version 0
    c.commit()
    c.close()
    conn = store.connect(old)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(assessments)")}
    assert "extraction" in cols and "event_category" not in cols
    assert conn.execute("PRAGMA user_version").fetchone()[0] == store.SCHEMA_VERSION
    assert conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] > 0
    conn.close()
    assert store.connect(old).execute("SELECT COUNT(*) FROM accounts").fetchone()[0] > 0  # reopen keeps data
