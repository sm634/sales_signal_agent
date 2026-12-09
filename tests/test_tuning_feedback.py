"""AE tuning, feedback, overrides and retrieval of reviewed cases."""
import pytest

import graph
import store
from monitor import retrieval
from monitor.scout import ScoutConfig
from tests.conftest import advance_to, statuses


def test_preview_is_read_only_and_save_rerolls_with_versions(conn):
    advance_to(conn, 3)
    cfg = ScoutConfig(sensitivity="conservative")
    p = graph.preview_config(conn, "Marta Nowak", cfg)
    assert p["changes"] == [{"account_id": "PL06", "name": "Linden Demo Bank", "before": "red", "after": "yellow",
                             "score_before": 2.5, "score_after": 2.5, "state": "standard"}]
    assert statuses(conn)["PL06"] == "red" and store.scout_config(conn, "Marta Nowak")[1] == 0
    r = graph.save_config(conn, "Marta Nowak", cfg, "fewer interruptions")
    assert r["version"] == 1 and statuses(conn)["PL06"] == "yellow"
    assert store.history_for(conn, "PL06")[0]["reason"].startswith("Signal Scout tuning v1 by Marta Nowak")
    assert statuses(conn)["RO01"] == "red"  # another AE's accounts are untouched
    graph.next_day(conn)  # the next scan keeps using the saved config
    assert statuses(conn)["PL06"] == "yellow"
    asm = store.assessments_for(conn, "PL05")[0]
    assert asm["config_version"] == "Marta Nowak v1"


def test_switching_off_a_signal_type_turns_it_into_intel(conn):
    advance_to(conn, 1)
    cfg, _ = store.scout_config(conn, "Eva Nagy")
    cfg = cfg.model_copy(update={"enabled_signal_types": [t for t in cfg.enabled_signal_types if t != "financial_pressure"]})
    graph.save_config(conn, "Eva Nagy", cfg, "ignore cost pressure")
    assert statuses(conn)["HU03"] == "green"
    assert store.get_account(conn, "HU03")["status_reason"].startswith("Intel only")


def test_dismiss_closes_item_and_feeds_next_retrieval_without_changing_rules(conn):
    advance_to(conn, 1)
    ro02 = store.assessments_for(conn, "RO02")[0]
    assert [r["verdict"] for r in ro02["evidence_refs"]] == ["dismissed", "useful"]  # same market first
    graph.apply_feedback(conn, assessment_id=ro02["id"], reviewer="Ana Marin", verdict="dismissed",
                         reason="Title change only; remit is payments, not onboarding.")
    assert statuses(conn)["RO02"] == "green"
    assert store.history_for(conn, "RO02")[0]["reason"].startswith("AE override: dismissed by Ana Marin")
    advance_to(conn, 4)
    pl05 = store.assessments_for(conn, "PL05")[0]
    assert pl05["evidence_refs"][0]["assessment_id"] == ro02["id"] and pl05["evidence_refs"][0]["verdict"] == "dismissed"
    assert pl05["colour"] == "yellow"  # scoring unchanged by feedback


def test_feedback_requires_reason_and_keeps_outcome(conn):
    advance_to(conn, 1)
    aid = store.assessments_for(conn, "PL01")[0]["id"]
    with pytest.raises(ValueError):
        graph.apply_feedback(conn, assessment_id=aid, reviewer="Marta Nowak", verdict="dismissed", reason="  ")
    graph.apply_feedback(conn, assessment_id=aid, reviewer="Marta Nowak", verdict="useful", reason="Named programme", outcome="meeting")
    assert store.feedback_for(conn, aid)[0]["outcome"] == "meeting" and statuses(conn)["PL01"] == "yellow"


def test_anti_signal_override_requires_reason_and_is_logged(conn):
    advance_to(conn, 1)
    with pytest.raises(ValueError):
        graph.set_anti_signal_override(conn, "CZ01", True, "Jan Novak", "")
    graph.set_anti_signal_override(conn, "CZ01", True, "Jan Novak", "Adjacent onboarding scope confirmed")
    acc = store.get_account(conn, "CZ01")
    assert acc["override_anti_signal"] and not acc["frozen"]


def test_retrieval_tiers_and_as_of_filter(conn):
    assert store.reviewed_cases(conn, "2026-10-01T00:00:00Z") == []
    assert [c["account_id"] for c in store.reviewed_cases(conn, "2026-10-15T00:00:00Z")] == ["CZ04"]
    cases = store.reviewed_cases(conn, "2026-12-07T09:00:00Z")
    got = retrieval.comparable_cases(cases, signal_type="named_programme", use_case="onboarding", country="CZ")
    assert got[0]["account_id"] == "CZ04" and got[0]["match_reason"] == "same signal type and use case, same market"
    assert retrieval.comparable_cases(cases, signal_type="unknown", use_case="unknown", country="PL") == []
