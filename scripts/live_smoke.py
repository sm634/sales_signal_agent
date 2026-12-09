"""Run Signal Scout live (OpenAI) through the full graph on a throwaway DB and compare it with the fixtures.

Usage: python scripts/live_smoke.py [--days 4] [--model gpt-4.1]
Writes reports/live_vs_fixture.md. This is an evaluation, separate from the deterministic test suite: a live model
may legitimately classify or score an item differently. Python guards and gates still own the final colour.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

import graph  # noqa: E402
import store  # noqa: E402
from monitor.extraction import LiveExtractor, live_available  # noqa: E402


def run(days: int, extractor=None) -> tuple[dict, dict, list[dict]]:
    with tempfile.TemporaryDirectory() as d:
        conn = store.connect(Path(d) / "eval.db")
        graph.run_scan(conn, extractor=extractor)
        while int(store.get_state(conn, "day")) < days:
            graph.next_day(conn, extractor=extractor)
        accounts = {a["id"]: (a["current_status"], a["current_score"]) for a in store.list_accounts(conn)}
        asm = {a["event_id"]: a for a in store.rows(conn.execute(
            "SELECT event_id, account_id, category, signal_type, score, colour, validation, policy_reasons, gates, "
            "extraction FROM assessments WHERE run_id != 'RUN-SEED'"))}
        errors = [e for r in store.rows(conn.execute("SELECT errors FROM runs")) for e in (r["errors"] or [])]
        conn.close()
    return accounts, asm, errors


def main(days: int, model: str | None) -> int:
    if not live_available():
        print("OPENAI_API_KEY missing; nothing to do.")
        return 1
    ex = LiveExtractor(model)
    fx_acc, fx_asm, _ = run(days)
    lv_acc, lv_asm, errors = run(days, ex)
    lines = [f"# Live Signal Scout vs fixtures ({ex.model_name}, days 1-{days})", "",
             f"Generated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. Same feeds, same guards and gates; only the item "
             "assessments differ. Differences are expected; review them, don't gate on them.", ""]
    moved = [(k, fx_acc[k], lv_acc[k]) for k in sorted(fx_acc) if fx_acc[k][0] != lv_acc[k][0]]
    tot = lambda acc: {c: sum(1 for v in acc.values() if v[0] == c) for c in ("red", "yellow", "green")}  # noqa: E731
    lines += [f"**Totals on day {days}:** fixture {tot(fx_acc)} · live {tot(lv_acc)}", "",
              f"## Accounts in a different bucket ({len(moved)})", ""]
    lines += ["| Account | Fixture | Live |", "|---|---|---|"] + \
             [f"| {k} | {f[0]} {f[1]:.2f} | {v[0]} {v[1]:.2f} |" for k, f, v in moved] if moved else ["None."]
    lines += ["", "## Item assessments that differ", "",
              "| Event | Fixture | Live | Live rationale |", "|---|---|---|---|"]
    n = 0
    for eid in sorted(fx_asm):
        f, v = fx_asm[eid], lv_asm.get(eid)
        if v is None:
            continue
        fk = (f["category"], f["signal_type"], f["colour"], f["validation"])
        vk = (v["category"], v["signal_type"], v["colour"], v["validation"])
        if fk != vk or abs((f["score"] or 0) - (v["score"] or 0)) >= 0.3:
            n += 1
            why = (v["extraction"] or {}).get("rationale", "") if v["validation"] == "ok" else "; ".join(v["policy_reasons"])
            lines.append(f"| {eid} | {f['category']}/{f['signal_type']} {f['colour'] or f['validation']} {f['score'] or 0:.2f} "
                         f"| {v['category']}/{v['signal_type']} {v['colour'] or v['validation']} {v['score'] or 0:.2f} | {why[:160]} |")
    if n == 0:
        lines.append("| (none) | | | |")
    lines += ["", f"Live errors: {len(errors)}"] + [f"- {e}" for e in errors[:10]]
    out = ROOT / "reports" / "live_vs_fixture.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out}: {len(moved)} accounts moved, {n} items differ, {len(errors)} errors")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=4)
    ap.add_argument("--model", default=None)
    a = ap.parse_args()
    raise SystemExit(main(a.days, a.model))
