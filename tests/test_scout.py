"""Signal Scout scoring, gates and roll-up (pure Python, no model)."""
from datetime import timedelta

import pytest

from monitor import scout
from monitor.clock import DAY1, iso
from monitor.scout import ScoutConfig, assess_item, roll_up, weighted_score

STD = {"id": "A", "open_opportunity": False, "last_contact": "2026-11-20"}


def item(i="x", cat="signal", st="named_programme", dims=(3, 3, 1, 1), conf=0.8, trusted=True, age=0, deadline=None):
    t = iso(DAY1 - timedelta(days=age))
    return {"id": i, "category": cat, "signal_type": st, "dimensions": dict(zip(("change", "fit", "timing", "access"), dims)),
            "confidence": conf, "trusted": trusted, "opened_utc": t, "last_renewed_utc": t, "deadline": deadline,
            "event": "E", "english_summary": "S", "anti_signal_note": "frozen"}


def test_weighted_score_and_normalised_weights():
    assert weighted_score({"change": 3, "fit": 3, "timing": 3, "access": 2}, scout.DEFAULT_CONFIG) == pytest.approx(2.8)
    cfg = ScoutConfig(weights={"change": 1, "fit": 1, "timing": 1, "access": 1})
    assert cfg.weights == {"change": 0.25, "fit": 0.25, "timing": 0.25, "access": 0.25}
    with pytest.raises(ValueError):
        ScoutConfig(weights={"change": 0, "fit": 0, "timing": 0, "access": 0})


def test_thresholds_depend_on_account_state_and_sensitivity():
    cfg = scout.DEFAULT_CONFIG
    x = item(dims=(2, 3, 2, 1))  # 2.10
    assert assess_item(x, "active", cfg, DAY1)["colour"] == "red"
    assert assess_item(x, "standard", cfg, DAY1)["colour"] == "yellow"
    cons = ScoutConfig(sensitivity="conservative")
    assert cons.threshold("active").red == pytest.approx(2.2)
    assert assess_item(x, "active", cons, DAY1)["colour"] == "yellow"
    with pytest.raises(ValueError):
        ScoutConfig(thresholds={"active": {"red": 1.0, "yellow": 1.5}, "standard": {"red": 2.4, "yellow": 1.4},
                                "dormant": {"red": 2.6, "yellow": 1.6}})


def test_confidence_gate_and_untrusted_cap():
    cfg = scout.DEFAULT_CONFIG
    r = assess_item(item(dims=(3, 3, 3, 2), conf=0.5), "standard", cfg, DAY1)
    assert r["colour"] == "yellow" and any("confidence" in g for g in r["gates"])
    r = assess_item(item(dims=(3, 3, 3, 2), trusted=False), "standard", cfg, DAY1)
    assert r["colour"] == "yellow" and any("untrusted" in g for g in r["gates"])
    off = ScoutConfig(untrusted_source_cap=False)
    assert assess_item(item(dims=(3, 3, 3, 2), trusted=False), "standard", off, DAY1)["colour"] == "red"


def test_decay_then_context_but_live_procurement_windows_do_not_decay():
    cfg = scout.DEFAULT_CONFIG
    assert assess_item(item(dims=(3, 3, 3, 2), age=25), "standard", cfg, DAY1)["colour"] == "yellow"
    r = assess_item(item(dims=(3, 3, 3, 2), age=61), "standard", cfg, DAY1)
    assert r["colour"] == "green" and r["effective"] == "context"
    tender = item(st="procurement", dims=(3, 3, 3, 2), age=25, deadline="2026-12-20")
    assert assess_item(tender, "standard", cfg, DAY1)["colour"] == "red"
    closed = item(st="procurement", dims=(3, 3, 3, 2), deadline="2026-12-07")
    assert assess_item(closed, "standard", cfg, DAY1)["close"].startswith("window closed")


def test_disabled_type_becomes_context_and_updates_count_as_procurement():
    cfg = ScoutConfig(enabled_signal_types=["procurement"])
    r = assess_item(item(), "standard", cfg, DAY1)
    assert r["colour"] == "green" and r["effective"] == "context"
    upd = item(st="procurement_update", dims=(3, 3, 3, 2), deadline="2026-12-20")
    assert assess_item(upd, "standard", cfg, DAY1)["colour"] == "red"


def test_volume_cap_and_anti_signal_cap_with_override():
    cfg = scout.DEFAULT_CONFIG
    reds = [item(i=f"r{n}", dims=(3, 3, 3, 3 - (n % 2))) for n in range(3)]
    roll = roll_up(STD, reds, cfg, DAY1)
    assert sorted(r["colour"] for r in roll["items"].values()) == ["red", "red", "yellow"]
    freeze = item(i="f", cat="anti_signal", st="none", dims=(0, 0, 0, 0))
    tender = item(i="t", st="procurement", dims=(3, 3, 3, 2), deadline="2026-12-19")
    roll = roll_up(STD, [tender, freeze], cfg, DAY1)
    assert roll["colour"] == "yellow" and roll["frozen"] and "Anti-signal active" in roll["narrative"]
    roll = roll_up(STD | {"override_anti_signal": True}, [tender, freeze], cfg, DAY1)
    assert roll["colour"] == "red" and not roll["frozen"]
    assert roll_up(STD, [tender, freeze], ScoutConfig(anti_signal_cap=False), DAY1)["colour"] == "red"


def test_anti_signal_lapses():
    old = item(cat="anti_signal", st="none", age=130)
    assert assess_item(old, "standard", scout.DEFAULT_CONFIG, DAY1)["close"].startswith("anti-signal lapsed")


def test_prompt_renders_tuning():
    cfg = ScoutConfig(custom_instructions="Only loan servicing counts.", enabled_signal_types=["procurement"])
    p = scout.render_prompt(cfg)
    assert "Only loan servicing counts." in p and "{{" not in p
    assert "Leadership change" in p.split("switched off")[-1] or "Leadership change" in p
    assert scout.prompt_version(cfg) != scout.prompt_version(scout.DEFAULT_CONFIG)
