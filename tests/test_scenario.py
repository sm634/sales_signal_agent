"""End-to-end replay of the four simulated days through the LangGraph pipeline (fixture mode)."""
import pytest

import graph
import store
from monitor.extraction import FixtureExtractor
from tests.conftest import EXPECTED, advance_to, non_green


@pytest.mark.parametrize("day", [1, 2, 3, 4])
def test_bucket_totals_and_members_per_day(conn, day):
    advance_to(conn, day)
    assert non_green(conn) == EXPECTED[str(day)]
    counts = store.status_counts(conn)
    exp = EXPECTED[str(day)]
    assert counts["green"] == 40 - len(exp["red"]) - len(exp["yellow"]) and counts["pending"] == 0


def test_all_case_study_information_types_appear(conn):
    advance_to(conn, 4)
    topics = {r[0] for r in conn.execute("SELECT DISTINCT topic FROM events WHERE run_id != 'RUN-SEED'")}
    assert {"financial_results", "strategy", "technology", "executive_change", "regulatory", "hiring",
            "procurement", "funding"} <= topics


def test_alerts_go_only_to_the_owner_and_are_idempotent(conn):
    advance_to(conn, 4)
    alerts = [(o["recipient"], o["subject"]) for o in store.outbox_for(conn) if o["kind"] == "alert"]
    subjects = [s for _, s in alerts]
    assert sum(s.startswith("[RED] Amber Demo Bank") for s in subjects) == 1
    assert any(s.startswith("[WITHDRAWN] Amber Demo Bank") for s in subjects)
    assert any(s.startswith("[UPDATE] Cedar Demo Bank | deadline moved 2026-12-13 → 2026-12-20") for s in subjects)
    for rcpt, s in alerts:
        name = s.split("] ", 1)[1].split(" |")[0]
        acc = next(a for a in store.list_accounts(conn) if a["name"] == name)
        assert rcpt == acc["owner_email"]
    n = len(store.outbox_for(conn))
    assert graph.run_scan(conn)["counts"]["delivered"] == 0 and len(store.outbox_for(conn)) == n


def test_duplicates_skip_the_model(conn):
    advance_to(conn, 1)
    spy = FixtureExtractor()
    r = graph.next_day(conn, extractor=spy)
    assert set(r["duplicates"]) == {"ro-proc-RO-2026-CSW-0412-mirror", "pl-press-wire-2026-12-08-amber"}
    assert not set(r["duplicates"]) & set(spy.calls)
    assert "cz-press-wire-2026-12-08-survey" not in spy.calls  # names no bank: unmatched, no model call


def test_linked_updates_supersede_and_keep_source_lineage(conn):
    advance_to(conn, 4)
    pl01 = store.items_for(conn, ["PL01"], states=None)
    assert {i["state"] for i in pl01} == {"superseded"}  # programme and tender both closed by the cancellation
    ro01 = store.items_for(conn, ["RO01"])
    assert len(ro01) == 1 and ro01[0]["deadline"] == "2026-12-20"
    assert ro01[0]["sources"] == ["ro-proc-RO-2026-CSW-0412-erratum", "ro-proc-RO-2026-CSW-0412"]


def test_same_event_from_second_source_is_clustered(conn):
    advance_to(conn, 4)
    hu03 = store.items_for(conn, ["HU03"])
    assert len(hu03) == 1 and hu03[0]["duplicate_count"] == 1
    assert hu03[0]["sources"][0] == "hu-results-peak-2026-12-07"  # most authoritative stays primary


def test_anti_signals_and_intel_are_green_but_kept(conn):
    advance_to(conn, 3)
    cz01, cz06, pl07 = (store.get_account(conn, i) for i in ("CZ01", "CZ06", "PL07"))
    assert cz01["current_status"] == "green" and cz01["frozen"] and "Suppress outreach" in cz01["status_reason"]
    assert cz06["current_status"] == "green" and cz06["frozen"]
    assert pl07["current_status"] == "green" and pl07["status_reason"].startswith("Intel only")
    assert any(i["needs_human_read"] for i in store.items_for(conn, ["CZ01"]))


def test_persona_hiring_is_red_only_because_the_account_is_active(conn):
    advance_to(conn, 3)
    ro03 = store.get_account(conn, "RO03")
    assert ro03["account_state"] == "active" and ro03["current_score"] == pytest.approx(2.1)
    assert ro03["current_status"] == "red"  # 2.10 ≥ active red 2.00, but < standard red 2.40


def test_negative_cases(conn):
    graph.run_scan(conn, include_negatives=True)
    ev = {r["id"]: dict(r) for r in conn.execute("SELECT id, match_state, account_id FROM events")}
    assert ev["eu-press-2026-12-07-complaints-rule"]["match_state"] == "unmatched"
    assert ev["pl-proc-PL-2026-LSG-09"]["match_state"] == "quarantined"  # subsidiary, not the bank
    asm = {a["event_id"]: a for a in store.rows(conn.execute("SELECT * FROM assessments"))}
    assert asm["hu-press-wire-2026-12-07-crown-branch"]["validation"] == "quarantined"
    assert any("prompt injection" in r for r in asm["hu-press-wire-2026-12-07-crown-branch"]["policy_reasons"])
    assert asm["ro-news-vista-2026-12-07-app"]["validation"] == "quarantined"
    assert store.get_account(conn, "HU04")["current_status"] == "green"
    assert store.get_account(conn, "CZ05")["current_status"] == "green"  # stale tender: window closed
    assert store.items_for(conn, ["CZ05"], states=("closed",))[0]["closed_reason"].startswith("window closed")
    assert all("rival" not in o["recipient"] for o in store.outbox_for(conn))
    assert non_green(conn) == EXPECTED["1"]


def test_digest_per_owner_per_day(conn):
    advance_to(conn, 2)
    digests = [o for o in store.outbox_for(conn) if o["kind"] == "digest"]
    assert len(digests) == 8
    d = next(o for o in digests if o["recipient"] == "pl@example.invalid" and "08 Dec" in o["subject"])
    assert "RED" in d["body"] and "Amber Demo Bank" in d["body"] and "never contacts prospects" in d["body"]


def test_withdrawal_email_quotes_the_cancellation_notice(conn):
    advance_to(conn, 3)
    body = next(o["body"] for o in store.outbox_for(conn) if o["subject"].startswith("[WITHDRAWN] Amber Demo Bank"))
    cancel = store.get_event(conn, "pl-proc-PL-2026-LOR-01-cancel")
    quote = body.split('"')[1]
    assert quote in cancel["text"]  # the quote shown next to the cancellation link is verbatim from that notice
    assert "?evidence=pl-proc-PL-2026-LOR-01-cancel" in body and "?evidence=pl-proc-PL-2026-LOR-01\n" in body
    assert "bid eligibility" not in body and "days remaining" not in body
