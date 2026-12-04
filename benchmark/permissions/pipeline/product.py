"""Resolve reviewed product observations and mailbox ACLs into checklist values."""

RANK = {"doc": 0, "given": 1, "paper": 2, "export": 3}
KIND_LEVEL = {"profile_definition": "given", "scenario_assumption": "given", "author_report": "paper",
              "instance_export": "export", "export": "export"}
LEVEL_ZH = {"export": "实例导出", "paper": "论文实验", "given": "题设", "doc": "文档"}


def level_of(src, env_id, values, data):
    best = None
    for s in src:
        if s.startswith("card:"):
            kind = data.cards[env_id]["sources"][s[5:]]["kind"]
            lv = KIND_LEVEL.get(kind, "doc")
        elif s == "derived:C.complete":
            lv = values["C.complete"]["level"]
        else:
            lv = data.envs["refs"][s]["kind"]
        if best is None or RANK[lv] > RANK[best]:
            best = lv
    return best


def vector(env_id, data, claim=None):
    """Return {item: {v, level, src, ...}} for one environment; paper environments need the paired claim."""
    spec = data.envs["environments"].get(env_id)
    if spec is not None:
        raw = spec["values"]
    elif env_id in data.envs["paper"]["construction"]:
        card = data.cards[env_id]
        first = next(k for k, s in card["sources"].items() if s["kind"] == "author_report")
        raw = {i: {"v": 1, "src": [f"card:{first}"], "note": "论文实验按构造提供"} for i in claim["requires"]}
        raw.update(data.envs["paper"]["overrides"].get(env_id, {}))
    else:
        raise KeyError(env_id)
    out = {}
    for key in sorted(raw, key=lambda k: k != "C.complete"):
        row = dict(raw[key])
        row["level"] = level_of(row["src"], env_id, out, data)
        out[key] = row
    return out


def acl_values(rights, data, hidden=False):
    if hidden:
        return {}
    acl = data.vendors["imap_acl"]["permissions"]
    granted = {g for ch in rights for g in acl.get(ch, {}).get("grants", [])}
    covered = {g for row in acl.values() for g in row["grants"]}
    vals = {i: {"v": int(i in granted), "level": "export", "src": ["acl"]} for i in covered}
    vals["C.complete"] = {"v": 1, "level": "export", "src": ["acl"]}
    return vals
