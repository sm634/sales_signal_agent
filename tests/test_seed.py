import store
from monitor import scout, seed


def test_forty_valid_accounts_and_rules(conn):
    accts = store.list_accounts(conn)
    assert len(accts) == 40 and len({a["id"] for a in accts}) == 40
    by_country = {}
    for a in accts:
        by_country.setdefault(a["country"], []).append(a)
        assert a["name"].endswith(" Demo Bank") and a["sector"] == "banking"
        assert a["assets_eur_bn"] == 1.5 + int(a["id"][2:])
        assert a["owner_email"] == f"{a['country'].lower()}@example.invalid"
    assert sorted(by_country) == ["CZ", "HU", "PL", "RO"]
    assert all(len(v) == 10 for v in by_country.values())
    assert "PKO" not in {a["id"] for a in accts}


def test_account_states_cover_active_standard_dormant(conn):
    states = {a["id"]: scout.account_state(a, seed.DAY1, scout.DEFAULT_CONFIG) for a in store.list_accounts(conn)}
    assert {k for k, v in states.items() if v == "active"} == seed.OPEN_OPPORTUNITIES
    assert {k for k, v in states.items() if v == "dormant"} == seed.DORMANT


def test_rejected_rows_are_logged(conn):
    rej = [dict(r) for r in conn.execute("SELECT * FROM rejected_rows")]
    reasons = " | ".join(r["reason"] for r in rej)
    assert len(rej) == 3
    assert "not above 1.0" in reasons and "duplicate id" in reasons and "not banking" in reasons


def test_max_twelve_per_owner():
    rows = [{"id": f"XX{i:02d}", "name": f"B{i} Demo Bank", "sector": "banking", "owner": "Rep", "owner_email": "x@example.invalid",
             "country": "XX", "assets_eur_bn": "5", "aliases": "", "last_contact": "", "open_opportunity": "false"} for i in range(13)]
    ok, bad = seed.validate_rows(rows)
    assert len(ok) == 12 and len(bad) == 1 and "already has 12" in bad[0]["reason"]


def test_csv_in_repo_matches_generator():
    ok, bad = seed.load_accounts()
    assert len(ok) == 40 and len(bad) == 3
