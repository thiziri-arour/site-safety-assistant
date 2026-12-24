# checks the assistant answers against the database
#
# each question has an expected number computed directly with the same queries
# the tools use. An answer is correct when it contains that number.
#
# python eval/eval_agent.py          (needs GROQ_API_KEY and the demo data)

import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import stats  # noqa: E402
from app.agent.agent import ask  # noqa: E402
from app.areas import area_names  # noqa: E402
from app.db import SessionLocal  # noqa: E402


def questions(session):
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    last_monday, last_sunday = monday - timedelta(days=7), monday - timedelta(days=1)
    s = stats.summary(session, last_monday, last_sunday)
    by_area = stats.breakdown(session, "area")
    worst = by_area[0]["key"] if by_area else None
    return [
        ("How many safety violations in total?", stats.count_violations(session)),
        ("How many workers without a helmet were detected this week?",
         stats.count_violations(session, "no_helmet", start=monday, end=today)),
        ("Combien de travailleurs sans gilet à Gate 2 ?", stats.count_violations(session, "no_vest", "Gate 2")),
        ("How many danger zone entries in the crane area last week?",
         stats.count_violations(session, "danger_zone", "Crane area", last_monday, last_sunday)),
        ("How many violations were there yesterday?",
         stats.count_violations(session, start=today - timedelta(days=1), end=today - timedelta(days=1))),
        (f"How many violations happened at {worst}?", stats.count_violations(session, area=worst)),
        ("How many workers did the cameras see last week?", s["workers_seen"]),
        ("How many no-helmet violations at the North scaffold since the beginning?",
         stats.count_violations(session, "no_helmet", "North scaffold")),
    ]


def main():
    session = SessionLocal()
    areas = area_names(session)
    results = []
    for question, expected in questions(session):
        t0 = time.perf_counter()
        out = ask(session, question, areas=areas)
        numbers = {int(n) for n in re.findall(r"\b\d+\b", out["answer"])}
        ok = expected in numbers
        results.append({"question": question, "expected": expected, "ok": ok,
                        "tools": [s["tool"] for s in out["steps"]], "seconds": round(time.perf_counter() - t0, 1),
                        "answer": out["answer"]})
        print(f"[{'OK' if ok else 'XX'}] {question}  expected {expected}  tools={results[-1]['tools']}")
        time.sleep(1)  # stay under the free tier rate limit

    accuracy = sum(r["ok"] for r in results) / len(results)
    print(f"\naccuracy: {accuracy:.0%} on {len(results)} questions")
    out_path = Path("eval/results.json")
    out_path.write_text(json.dumps({"accuracy": accuracy, "results": results}, indent=2, ensure_ascii=False),
                        encoding="utf-8")


if __name__ == "__main__":
    main()
