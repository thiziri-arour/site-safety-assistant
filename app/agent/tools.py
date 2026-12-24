# tools the LLM can call. They only read data: the agent can't change anything.

from app import stats
from app.rag import search_rules

TYPES = ["no_helmet", "no_vest", "danger_zone"]

_filters = {
    "violation_type": {"type": "string", "enum": TYPES, "description": "Only this kind of violation."},
    "area": {"type": "string", "description": "Only this site area, e.g. 'Gate 2'."},
    "start_date": {"type": "string", "description": "First day included, YYYY-MM-DD."},
    "end_date": {"type": "string", "description": "Last day included, YYYY-MM-DD."},
}


def _tool(name, description, properties=None, required=None):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or []},
        },
    }


TOOLS = [
    _tool(
        "count_violations",
        "Number of safety violations detected by the cameras, with optional filters.",
        _filters,
    ),
    _tool(
        "violations_breakdown",
        "Number of violations grouped by area, by type or by day.",
        {"group_by": {"type": "string", "enum": ["area", "type", "day"]}, **_filters},
        ["group_by"],
    ),
    _tool(
        "list_violations",
        "The most recent violations with time, area, worker id and snapshot.",
        {"limit": {"type": "integer", "description": "How many, max 20."}, **_filters},
    ),
    _tool(
        "site_summary",
        "Overview for a period: videos analyzed, workers seen, violations, compliance rate, "
        "worst area and most common violation.",
        {k: _filters[k] for k in ("area", "start_date", "end_date")},
    ),
    _tool(
        "incident_status",
        "How the team handles incidents: how many are open, acknowledged, resolved or false alarms, "
        "open high severity incidents, false alarm rate and mean time to resolve.",
        {k: _filters[k] for k in ("area", "start_date", "end_date")},
    ),
    _tool(
        "search_safety_rules",
        "Search the site safety rules (PPE, danger zones, what to do after a violation, reporting).",
        {"query": {"type": "string", "description": "What to look for."}},
        ["query"],
    ),
]


def _f(args):
    return {
        "violation_type": args.get("violation_type") or None,
        "area": args.get("area") or None,
        "start": args.get("start_date") or None,
        "end": args.get("end_date") or None,
    }


def run_tool(session, name, args):
    try:
        if name == "count_violations":
            return {"count": stats.count_violations(session, **_f(args)), "filters": args}
        if name == "violations_breakdown":
            return {"group_by": args["group_by"], "rows": stats.breakdown(session, args["group_by"], **_f(args))}
        if name == "list_violations":
            limit = max(1, min(int(args.get("limit") or 5), 20))
            return {"violations": stats.list_violations(session, limit, **_f(args))}
        if name == "site_summary":
            f = _f(args)
            return stats.summary(session, f["start"], f["end"], f["area"])
        if name == "incident_status":
            f = _f(args)
            return stats.incident_metrics(session, f["start"], f["end"], f["area"])
        if name == "search_safety_rules":
            return {"passages": search_rules(args["query"])}
        return {"error": f"unknown tool {name}"}
    except (KeyError, ValueError) as exc:
        # bad arguments: tell the model so it can retry
        return {"error": f"invalid arguments: {exc}"}
