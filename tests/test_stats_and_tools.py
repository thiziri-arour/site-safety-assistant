import json
from datetime import date
from types import SimpleNamespace

from app import stats
from app.agent.agent import ask
from app.agent.tools import run_tool


def test_count_with_filters(seeded):
    assert stats.count_violations(seeded) == 6
    assert stats.count_violations(seeded, violation_type="no_helmet") == 3
    assert stats.count_violations(seeded, area="gate 2") == 4  # case insensitive
    # end date is inclusive, until 23:59:59
    assert stats.count_violations(seeded, start="2026-12-14", end="2026-12-20") == 4
    assert stats.count_violations(seeded, start="2026-12-21") == 2


def test_breakdown(seeded):
    assert stats.breakdown(seeded, "type")[0] == {"key": "no_helmet", "count": 3}
    assert stats.breakdown(seeded, "area")[0] == {"key": "Gate 2", "count": 4}
    days = stats.breakdown(seeded, "day")
    assert [d["key"] for d in days] == sorted(d["key"] for d in days)


def test_summary_compliance(seeded):
    s = stats.summary(seeded, "2026-12-14", "2026-12-20")
    assert s["videos_analyzed"] == 1
    assert s["workers_seen"] == 10
    assert s["workers_with_violation"] == 3  # tracks 1, 2 and 3 of the first video
    assert s["compliance_rate"] == 0.7
    assert s["worst_area"] == "Gate 2"


def test_tools(seeded):
    assert run_tool(seeded, "count_violations", {"violation_type": "danger_zone"})["count"] == 1
    rows = run_tool(seeded, "violations_breakdown", {"group_by": "area"})["rows"]
    assert {r["key"] for r in rows} == {"Gate 2", "Crane area"}
    recent = run_tool(seeded, "list_violations", {"limit": 2})["violations"]
    assert [r["type"] for r in recent] == ["no_helmet", "danger_zone"]
    assert "error" in run_tool(seeded, "count_violations", {"start_date": "not a date"})
    assert "error" in run_tool(seeded, "nope", {})


def test_rules_search():
    passages = run_tool(None, "search_safety_rules", {"query": "can I stand under the crane load?"})["passages"]
    assert passages and passages[0]["section"].startswith("3.")


class FakeLLM:
    # first answer: call a tool, second answer: final text using the tool result
    def __init__(self):
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            call = SimpleNamespace(id="c1", function=SimpleNamespace(
                name="count_violations", arguments=json.dumps({"violation_type": "no_helmet"})))
            msg = SimpleNamespace(content=None, tool_calls=[call])
        else:
            result = json.loads(kwargs["messages"][-1]["content"])
            msg = SimpleNamespace(content=f"{result['count']} workers without a helmet.", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def test_agent_loop(seeded):
    llm = FakeLLM()
    out = ask(seeded, "How many workers without a helmet?", client=llm, areas=["Gate 2"], today=date(2026, 12, 24))
    assert out["answer"] == "3 workers without a helmet."
    assert out["steps"][0]["tool"] == "count_violations"
    system = llm.calls[0]["messages"][0]["content"]
    assert "Today is 2026-12-24 (Thursday)" in system and "Monday 2026-12-21" in system
