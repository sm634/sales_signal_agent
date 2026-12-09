import graph
import store
from monitor.clock import DAY1


def test_pko_replay_is_context_then_archived(conn):
    r = graph.replay_real_evidence(conn)
    assert r["counts"]["delivered"] == 0
    v = graph.real_evidence_view(conn, DAY1)
    assert v["replay_status"] == "green" and v["today_status"] == "archived"
    it = v["items"][0]
    assert it["category"] == "context" and it["evidence_quote"] == "on 24 October 2024 it approved the strategy"
    assert graph.replay_real_evidence(conn)["counts"]["red"] == 0  # idempotent


def test_fictional_feeds_never_touch_pko(conn):
    graph.run_scan(conn, include_negatives=True)
    assert conn.execute("SELECT COUNT(*) FROM events WHERE account_id = 'PKO'").fetchone()[0] == 0
    assert all(o["recipient"] != store.get_account(conn, "PKO")["owner_email"] for o in store.outbox_for(conn))
