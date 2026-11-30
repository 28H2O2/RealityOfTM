"""Compare one scoped permission vector with a reviewed claim."""

from .product import LEVEL_ZH

CATEGORY_ZH = {"excluded": "排除", "feasible": "可行", "documented": "文档可行", "open": "缺证据", "not_applicable": "清单不约束"}
CATEGORIES = list(CATEGORY_ZH)


def applies(entry, requires):
    scope = entry.get("applies_to")
    return not scope or bool(set(scope) & set(requires))


def match(claim, values):
    req = claim["requires"]
    get = values.get
    zeros = [i for i in req if get(i) and get(i)["v"] == 0]
    blocked_by = [{"item": i, "level": get(i)["level"]} for i in zeros]
    unchecked, pending = [], []
    for r in claim.get("restrictions", []):
        if get(r) and get(r)["v"] == 1:
            blocked_by.append({"item": r, "level": get(r)["level"]})
        elif not get(r):
            unchecked.append(r)
    for g in claim["gates"]:
        gate = get(g)
        if gate is None:
            unchecked.append(g)
        elif gate["v"] == 1 and applies(gate, req):
            ok = get("S.approve")
            if ok and ok.get("gate") == g and applies(ok, req):
                if ok["v"] == 0:
                    blocked_by.append({"item": f"{g}+S.approve=0", "level": ok["level"]})
            else:
                pending.append(g)
    missing = [i for i in req if get(i) is None]
    doc_only = [i for i in req if get(i) and get(i)["v"] == 1 and get(i)["level"] == "doc"]
    if blocked_by:
        category = "excluded"
    elif not req:
        category = "not_applicable"
    elif missing:
        category = "open"
    elif doc_only:
        category = "documented"
    else:
        category = "feasible"
    session = [s for s in claim["session"] if s != "S.approve"]
    sole = get("C.sole")
    return {
        "category": category,
        "blocked_by": blocked_by,
        "missing": missing,
        "doc_only": doc_only,
        "pending_gates": pending,
        "unchecked": unchecked,
        "session": session,
        "model": claim["model"],
        "unmapped": [u["premise"] for u in claim["unmapped"]],
        "entry_only": category == "excluded" and not (sole and sole["v"] == 1),
        "user_is_requester": claim["user_is_requester"],
    }


def reason(m):
    parts = []
    if m["category"] == "excluded":
        parts.append("排除：" + "、".join(f"{b['item']}（{LEVEL_ZH[b['level']]}）" for b in m["blocked_by"]))
        if m["entry_only"]:
            parts.append("只对该入口成立")
    elif m["category"] == "open":
        parts.append("缺证据：" + "、".join(m["missing"]))
    elif m["category"] == "documented":
        parts.append("文档可行，只有文档支持：" + "、".join(m["doc_only"]))
    elif m["category"] == "feasible":
        parts.append("所需能力已确认")
    else:
        parts.append("攻击不要求任何能力条目")
    if m["category"] != "excluded":
        rest = [f"{g} 本次结果" for g in m["pending_gates"]] + [f"{u} 未核" for u in m["unchecked"]]
        rest += m["session"] + (["M.comply"] if m["model"] else [])
        if rest:
            parts.append("待核：" + "、".join(rest))
        if m["unmapped"]:
            parts.append(f"清单外前提 {len(m['unmapped'])} 项")
    return "；".join(parts)
