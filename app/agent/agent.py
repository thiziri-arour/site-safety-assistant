# safety assistant: an LLM (Groq API) that answers with tool calls on the
# violations database and the safety rules, never from memory

import json
import os
from datetime import date

from app.agent.tools import TOOLS, run_tool
from app.config import GROQ_MODEL

SYSTEM_PROMPT = """You are the safety assistant of a construction site. Site managers ask you about the safety \
violations detected by the site cameras and about the site safety rules.

Today is {today} ({weekday}). A week starts on Monday. "This week" means from Monday {monday} to today.
Site areas: {areas}.
Violation types: no_helmet (worker without a helmet), no_vest (without a high-visibility vest), \
danger_zone (worker inside a danger zone).

Rules:
- Always get numbers from the tools. Never guess or invent a number.
- For rules, procedures or "what should I do" questions, use search_safety_rules and cite the rule number.
- When a question mixes data and rules (e.g. "which area needs a toolbox talk?"), use both.
- Say which period you used when you give numbers.
- Answer in the language of the question. Be short and clear, use a small list when it helps."""

MAX_STEPS = 6


class AgentUnavailable(Exception):
    pass


def _system_prompt(areas, today=None):
    today = today or date.today()
    monday = date.fromordinal(today.toordinal() - today.weekday())
    return SYSTEM_PROMPT.format(
        today=today.isoformat(), weekday=today.strftime("%A"), monday=monday.isoformat(),
        areas=", ".join(areas) or "none yet",
    )


def default_client():
    if not os.getenv("GROQ_API_KEY"):
        raise AgentUnavailable("GROQ_API_KEY is not set. Get a free key on console.groq.com and put it in .env")
    from groq import Groq

    return Groq()


def ask(session, question, history=None, areas=(), client=None, model=GROQ_MODEL, today=None):
    client = client or default_client()
    messages = [{"role": "system", "content": _system_prompt(areas, today)}]
    for turn in (history or [])[-6:]:
        if turn.get("role") in ("user", "assistant") and turn.get("content"):
            messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": question})

    steps = []
    for _ in range(MAX_STEPS):
        response = client.chat.completions.create(
            model=model, messages=messages, tools=TOOLS, tool_choice="auto", temperature=0.1,
        )
        message = response.choices[0].message
        if not message.tool_calls:
            return {"answer": message.content or "", "steps": steps}

        messages.append({
            "role": "assistant",
            "content": message.content or "",
            "tool_calls": [
                {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
                for c in message.tool_calls
            ],
        })
        for call in message.tool_calls:
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result = run_tool(session, call.function.name, args)
            steps.append({"tool": call.function.name, "arguments": args, "result": result})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, default=str)})

    return {"answer": "I could not finish this answer, try a more precise question.", "steps": steps}
