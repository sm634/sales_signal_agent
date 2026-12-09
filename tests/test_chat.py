"""Chat agent: read-only tools over the monitor's data, and the LangGraph tool loop (scripted model, no network)."""
import json

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

import store
from monitor import chat_agent
from tests.conftest import advance_to, statuses


class ScriptedModel(BaseChatModel):
    """Returns queued messages in order; records what it was shown."""
    script: list
    seen: list = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(messages)
        return ChatResult(generations=[ChatGeneration(message=self.script.pop(0))])


def tools_for(db_path, owner="Ana Marin"):
    return {t.name: t for t in chat_agent.make_tools(lambda: store.connect(db_path), owner)}


def test_tools_answer_the_core_questions(conn, db_path):
    advance_to(conn, 4)
    t = tools_for(db_path)
    ov = json.loads(t["portfolio_overview"].invoke({}))
    assert {c["id"] for c in ov["buckets"]["red"]} == {"RO01", "RO03"}
    src = json.loads(t["item_sources"].invoke({"account": "Cedar"}))
    ids = [s["event_id"] for s in src["items"][0]["sources"]]
    assert ids == ["ro-proc-RO-2026-CSW-0412-erratum", "ro-proc-RO-2026-CSW-0412"]
    assert src["items"][0]["sources"][0]["source_type"] == "procurement"
    ch = json.loads(t["changes_since"].invoke({"days": 3}))
    assert {c["account_id"] for c in ch["status_changes"]} == {"RO03", "RO04"}
    assert any(a["subject"].startswith("[UPDATE] Cedar") for a in ch["alerts"])
    ex = json.loads(t["explain_scoring"].invoke({"account": "RO03"}))
    assert ex["account"]["account_state"] == "active" and "= 2.10" in ex["items"][0]["maths"]
    hits = json.loads(t["search_evidence"].invoke({"query": "CIO"}))
    assert any(h["event_id"] == "pl-news-linden-2026-12-09" for h in hits)
    assert "No account matches" in t["account_detail"].invoke({"account": "Nonexistent Bank"})


def test_preview_tuning_tool_never_saves(conn, db_path):
    advance_to(conn, 3)
    t = tools_for(db_path, owner="Marta Nowak")
    p = json.loads(t["preview_tuning"].invoke({"changes": {"sensitivity": "conservative"}}))
    assert [c["account_id"] for c in p["changes"]] == ["PL06"] and p["note"].startswith("Preview only")
    assert statuses(conn)["PL06"] == "red" and store.scout_config(conn, "Marta Nowak")[1] == 0
    assert "Invalid tuning" in t["preview_tuning"].invoke({"changes": {"confidence_gate": 3}})


def test_agent_loop_calls_tools_and_keeps_thread_memory(conn, db_path):
    advance_to(conn, 2)
    model = ScriptedModel(script=[
        AIMessage("", tool_calls=[{"name": "item_sources", "args": {"account": "PL01"}, "id": "c1"}]),
        AIMessage("Amber is red because of tender PL-2026-LOR-01 [[evidence:pl-proc-PL-2026-LOR-01]]."),
        AIMessage("You asked about Amber."),
    ])
    f = lambda: store.connect(db_path)  # noqa: E731
    r = chat_agent.chat("Where did the Amber info come from?", thread_id="t-1", owner="Marta Nowak", conn_factory=f, llm=model)
    assert r["tool_calls"] == [{"name": "item_sources", "args": {"account": "PL01"}}]
    assert "[[evidence:pl-proc-PL-2026-LOR-01]]" in r["answer"]
    tool_msg = model.seen[1][-1]
    assert "pl-proc-PL-2026-LOR-01" in tool_msg.content  # the model saw real tool output
    assert "Never draft outreach" in model.seen[0][0].content or "never" in model.seen[0][0].content.lower()
    r2 = chat_agent.chat("What did I ask?", thread_id="t-1", owner="Marta Nowak", conn_factory=f, llm=model)
    assert r2["answer"] == "You asked about Amber." and r2["tool_calls"] == []
    assert any("Where did the Amber info come from?" in str(m.content) for m in model.seen[2])  # memory kept


def test_changes_since_daily_totals_are_scoped_to_the_owner(conn):
    from monitor import views
    from tests.conftest import advance_to
    advance_to(conn, 3)
    marta = views.changes_since(conn, 3, "Marta Nowak")["daily_totals"]
    assert [d["counts"]["red"] for d in marta] == [0, 1, 1]
    assert sum(marta[-1]["counts"].values()) == 10
    everyone = views.changes_since(conn, 3)["daily_totals"]
    assert [d["counts"]["red"] for d in everyone] == [1, 3, 4]
