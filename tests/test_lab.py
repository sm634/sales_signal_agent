"""Scout Lab reproduces Signal_Scout_Demo.md offline (fixture mode) and never touches the portfolio."""
from datetime import timedelta

import graph
import store
from monitor.clock import DAY1, iso
from monitor.extraction import ExtractionFailed, LabFixtureExtractor, lab_demo
from monitor.scout import ScoutConfig


def run(conn, n, **kw):
    d = lab_demo()
    items = [i | {"published_at": iso(DAY1 - timedelta(days=i["days_ago"]))} for i in d["items"][:n]]
    acc = d["account"] | kw.pop("account", {})
    return graph.run_lab(conn, account=acc, items=items, extractor=LabFixtureExtractor(), as_of=DAY1, **kw)


def test_demo_script(conn):
    d = lab_demo()
    base = run(conn, 3, cfg=ScoutConfig())
    assert base["roll_up"]["colour"] == "red" and base["roll_up"]["score"] == 2.8
    tender = base["items"][2]
    assert tender["assessment"]["evidence_quote"].endswith("Submissions close in 12 days.")
    assert tender["event"]["url"] == "https://example.org/tender" and tender["event"]["trusted"]
    remit = run(conn, 3, cfg=ScoutConfig(custom_instructions=d["remit_instruction"]))
    assert remit["roll_up"]["colour"] == "green"
    freeze = run(conn, 4, cfg=ScoutConfig())
    assert freeze["roll_up"]["colour"] == "yellow" and freeze["roll_up"]["frozen"]
    assert freeze["items"][3]["verdict"]["colour"] == "green" and freeze["items"][3]["assessment"]["category"] == "anti_signal"
    over = run(conn, 4, cfg=ScoutConfig(), account={"override_anti_signal": True})
    assert over["roll_up"]["colour"] == "red"


def test_lab_is_sandboxed(conn):
    run(conn, 4, cfg=ScoutConfig())
    assert conn.execute("SELECT COUNT(*) FROM lab_runs").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 2  # only the seeded history
    assert store.outbox_for(conn) == []


def test_replay_never_invents_assessments_for_new_items(conn):
    r = graph.run_lab(conn, account={"name": "Danube Bank"}, cfg=ScoutConfig(), extractor=LabFixtureExtractor(), as_of=DAY1,
                      items=[{"source_type": "news", "title": "Danube Bank opens a branch", "body": "Danube Bank opened a branch.",
                              "url": "https://example.org/other"}])
    assert "Live mode" in r["items"][0]["error"]
    try:
        LabFixtureExtractor().extract(event={"url": "https://example.org/x"}, account={}, as_of="", references=[])
    except ExtractionFailed:
        pass
