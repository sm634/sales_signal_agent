import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import graph  # noqa: E402
import store  # noqa: E402

EXPECTED = json.loads((ROOT / "tests" / "expected_labels.json").read_text())


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    p = tmp_path / "demo.db"
    monkeypatch.setenv("SSM_DB_PATH", str(p))
    return p


@pytest.fixture
def conn(db_path):
    c = store.connect(db_path)
    yield c
    c.close()


def advance_to(conn, day: int, **kw):
    """Run the Day 1 scan, then Next day until `day`."""
    if store.get_state(conn, "last_run_id") is None:
        graph.run_scan(conn, **kw)
    while int(store.get_state(conn, "day")) < day:
        graph.next_day(conn, **kw)


def statuses(conn):
    return {a["id"]: a["current_status"] for a in store.list_accounts(conn)}


def non_green(conn):
    st = statuses(conn)
    return {c: sorted(k for k, v in st.items() if v == c) for c in ("red", "yellow")}
