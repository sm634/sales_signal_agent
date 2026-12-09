"""Live OpenAI checks. Excluded by default; run `pytest -m live`. They report behaviour, not fixture labels."""
import os
from datetime import timedelta

import pytest
from dotenv import load_dotenv

import graph
import store
from tests.conftest import ROOT

load_dotenv(ROOT / ".env")
pytestmark = [pytest.mark.live, pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="no OPENAI_API_KEY")]


def test_live_day1_goes_through_guards_and_scoring(conn):
    from monitor.extraction import LiveExtractor
    r = graph.run_scan(conn, extractor=LiveExtractor())
    assert not [e for e in r["errors"] if e["stage"] == "extract"], r["errors"]
    rows = store.rows(conn.execute("SELECT * FROM assessments WHERE run_id = ?", (r["run_id"],)))
    assert len(rows) == 9 and all(a["mode"] == "live" for a in rows)
    # Untrusted single sources can never be red, whatever the model says.
    assert store.get_account(conn, "RO02")["current_status"] != "red"


def test_live_lab_demo(conn):
    from monitor.clock import DAY1, iso
    from monitor.extraction import LiveExtractor, lab_demo
    from monitor.scout import ScoutConfig
    d = lab_demo()
    items = [i | {"published_at": iso(DAY1 - timedelta(days=i["days_ago"]))} for i in d["items"]]
    ex = LiveExtractor()
    base = graph.run_lab(conn, account=d["account"], items=items[:3], cfg=ScoutConfig(), extractor=ex, as_of=DAY1)
    freeze = graph.run_lab(conn, account=d["account"], items=items, cfg=ScoutConfig(), extractor=ex, as_of=DAY1)
    print("live lab:", base["roll_up"]["colour"], base["roll_up"]["score"], "| with freeze:", freeze["roll_up"]["colour"])
    assert freeze["roll_up"]["colour"] != "red" or not freeze["roll_up"]["frozen"]


def test_live_chat_cites_sources(conn, db_path):
    from tests.conftest import advance_to
    from monitor import chat_agent
    advance_to(conn, 2)
    r = chat_agent.chat("Which source says Amber Demo Bank has a tender, and when are bids due?", thread_id="live-1",
                        owner="Marta Nowak", conn_factory=lambda: store.connect(db_path))
    assert r["tool_calls"] and "[[evidence:" in r["answer"] and "15" in r["answer"]
