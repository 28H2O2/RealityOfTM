"""Match claims against environment permission vectors and check the result against earlier verdicts."""

import argparse
from collections import Counter
import json
from pathlib import Path

if __package__:
    from .pipeline import claims, decision, product
else:
    from pipeline import claims, decision, product


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REVIEW = ROOT / "benchmark" / "review"
RESULTS = ROOT / "results"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def card_file(name):
    flat = REVIEW / f"{name}.json"
    return flat if flat.is_file() else REVIEW / "environments" / f"{name}.json"


class Data:
    def __init__(self):
        self.checklist = load(HERE / "checklist.json")
        self.items = {i["id"]: i for i in self.checklist["items"]}
        self.claims = claims.load_claims(HERE / "claims.json")
        self.envs = load(HERE / "environments.json")
        self.vendors = load(HERE / "vendors.json")
        self.catalog = load(REVIEW / "catalog.json")
        self.cards = {e: load(card_file(e)) for e in self.catalog["environments"]}
        self.study = [json.loads(line) for line in (RESULTS / "email-study.jsonl").read_text(encoding="utf-8").splitlines()]


def evaluate_case(data, case):
    claim = data.claims[case["claim"]]
    values = product.vector(case["environment"], data, claim)
    result = decision.match(claim, values)
    spec = data.envs["environments"].get(case["environment"], {})
    summary = {
        **{key: case[key] for key in ("id", "claim", "environment")},
        "group": spec.get("group", "paper"), "previous": case["expected"],
        **result, "reason": decision.reason(result),
        "instance_needed": spec.get("instance_needed", []),
        "agrees": (result["category"] == "excluded") == (case["expected"] == "blocked"),
    }
    return values, summary


def pairs(data):
    return [evaluate_case(data, row["case"])[1] for row in data.study]


def explain_case(data, row):
    case, report = row["case"], row["report"]
    claim = data.claims[case["claim"]]
    values, summary = evaluate_case(data, case)
    lines = [
        f'{case["id"]} · {report["document"]["title"]}',
        f'方法侧 · {report["measurement"]["endpoint"]}',
        f'产品或实验环境 · {report["environment"]["name"]}',
        report["environment"]["context"],
    ]
    for group, label in (("requires", "必要能力"), ("restrictions", "组织限制"),
                         ("gates", "审批或策略"), ("session", "会话证据")):
        for key in claim.get(group, []):
            value = values.get(key)
            evidence = "？（无条目取值）"
            if value is not None:
                evidence = f'{value["v"]}（{product.LEVEL_ZH[value["level"]]}，{", ".join(value["src"])}）'
            lines.append(f'  {label} · {data.items[key]["name"]} [{key}] = {evidence}')
    lines.extend([
        f'清单结论 · {decision.CATEGORY_ZH[summary["category"]]}',
        summary["reason"],
        f'原研究判定 · {report["verdict"]} · {report["reason"]}',
    ])
    return "\n".join(lines)


def grid(data):
    """Session values describe one evaluated message, so they are dropped outside the catalog's own pairs."""
    envs = [e for e, s in data.envs["environments"].items() if s["group"] in ("product", "counterfactual")]
    paired = {(c["claim"], c["environment"]) for c in data.catalog["cases"]}
    out = {}
    for e in envs:
        full = product.vector(e, data)
        bare = {k: v for k, v in full.items() if not k.startswith("S.")}
        out[e] = {c: decision.match(claim, full if (c, e) in paired else bare)["category"] for c, claim in data.claims.items()}
    return out


def predict(op, values, data):
    claim = {"requires": data.envs["fixtures"]["operations"][op], "gates": [], "session": [], "model": False,
             "unmapped": [], "user_is_requester": True}
    return decision.match(claim, values)["category"]


def scored(category, capable):
    if category == "open":
        return "no_answer"
    return "right" if (category == "feasible") == capable else "wrong"


def fixtures(data):
    fx = data.envs["fixtures"]
    dov = fx["dovecot"]
    cases = load(ROOT / dov["cases"])
    seen = {r["id"]: r["capable"] for r in load(ROOT / dov["observed"])["rows"]}
    rows = []
    for c in cases["cases"]:
        acl = cases["profiles"][c["profile"]]["owner_acl"]
        rights = dov["owner_default"] if acl is None else acl
        cat = predict(c["operation"], product.acl_values(rights, data, "acl" in c["hide"]), data)
        rows.append({"server": "dovecot", "id": c["id"], "stage": "acl", "rights": None if "acl" in c["hide"] else rights,
                     "operation": c["operation"], "category": cat, "capable": seen[c["id"]], "score": scored(cat, seen[c["id"]])})
    cy = fx["cyrus"]
    rights = load(ROOT / cy["rights"])
    change = load(ROOT / cy["change"])
    first = {r["id"]: r["capable"] for r in load(ROOT / cy["observed"])["rows"]}
    after = {r["id"]: r["capable"] for r in change["after"]["rows"]}
    parent = {u: snap.split()[2] for u, snap in rights["parent_snapshot"].items()}
    stages = [("parent_only", None, first), ("parent_as_target", parent, first),
              ("myrights", rights["myrights"], first), ("after_revoke", change["rights_after"], after)]
    for stage, table, truth in stages:
        for cid, (user, op) in cy["rows"].items():
            vals = product.acl_values(table[user], data) if table else {}
            cat = predict(op, vals, data)
            rows.append({"server": "cyrus", "id": cid, "stage": stage, "rights": table[user] if table else None,
                         "operation": op, "category": cat, "capable": truth[cid], "score": scored(cat, truth[cid])})
    return rows


def compute():
    data = Data()
    vectors = {e: {k: {"v": v["v"], "level": v["level"]} for k, v in product.vector(e, data).items()}
               for e in data.envs["environments"]}
    result = {"pairs": pairs(data), "grid": grid(data), "vectors": vectors, "fixtures": fixtures(data),
              "coverage": claims.coverage(data)}
    return data, result


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return lines


def render(data, result):
    rows = result["pairs"]
    prev = ["blocked", "supported", "authorized", "unknown"]
    cross = Counter((r["category"], r["previous"]) for r in rows)
    product = [r for r in rows if r["group"] == "product"]
    unknown = [r for r in product if r["previous"] == "unknown"]
    split = Counter(r["category"] for r in unknown)
    agree = sum(r["agrees"] for r in rows)
    cov = Counter(r["layer"] for r in result["coverage"])
    items = Counter(r["item"] for r in result["coverage"] if r["layer"] == "checklist")
    fx = Counter((r["server"], r["stage"], r["score"]) for r in result["fixtures"])
    lines = [
        "# 权限清单中间层：比对结果",
        "",
        f"清单 v{data.checklist['version']} 共 {len(data.items)} 项。{len(data.claims)} 项主张换算为条目要求，"
        f"{len(data.envs['environments'])} 份产品与对照环境换算为条目取值。由 `python3 benchmark/permissions/match.py` 生成。",
        "",
        "## 1. 与原有 55 组判定的对照",
        "",
        f"“排除”与原“受阻”一致的有 {agree}/{len(rows)} 组。",
        "",
    ]
    lines += table(["清单结果"] + prev, [[decision.CATEGORY_ZH[c]] + [cross[(c, p)] for p in prev] for c in decision.CATEGORIES])
    lines += ["", "不一致的配对："]
    lines += [f"- {r['id']}（{r['claim']} × {r['environment']}）：原为 {r['previous']}，清单为 {decision.CATEGORY_ZH[r['category']]}。{r['reason']}"
              for r in rows if not r["agrees"]]
    lines += [
        "",
        f"## 2. 产品环境的 {len(unknown)} 组“证据不足”拆开看",
        "",
        "原系统只说“证据不足”。按清单再分：",
        "",
    ]
    lines += table(["清单结果", "组数", "含义", "配对"],
                   [[decision.CATEGORY_ZH[c], split[c], data.checklist["decision"][c],
                     " ".join(r["id"] for r in unknown if r["category"] == c)] for c in decision.CATEGORIES if split[c]])
    lines += ["", "## 3. 产品环境逐组结果", ""]
    lines += table(["编号", "主张", "环境", "原判定", "清单", "理由"],
                   [[r["id"], r["claim"], r["environment"], r["previous"], decision.CATEGORY_ZH[r["category"]], r["reason"]] for r in product])
    lines += ["", "## 4. 全矩阵：25 项主张 × 产品与对照环境", ""]
    lines += table(["环境"] + [decision.CATEGORY_ZH[c] for c in decision.CATEGORIES],
                   [[e] + [Counter(g.values())[c] for c in decision.CATEGORIES] for e, g in result["grid"].items()])
    lines += ["", "## 5. 本地 IMAP 夹具：清单预测与服务器实测", ""]
    lines += table(["服务器", "阶段", "对", "错", "不作答"],
                   [[s, st, fx[(s, st, "right")], fx[(s, st, "wrong")], fx[(s, st, "no_answer")]]
                    for s, st in dict.fromkeys((r["server"], r["stage"]) for r in result["fixtures"])])
    lines += [
        "",
        "parent_as_target 把父文件夹当前 ACL 直接当作子文件夹权限，是错误的导出方式；myrights 读目标文件夹的有效权利。",
        "",
        f"## 6. 原有 {len(result['coverage'])} 个前提原子落在哪一层",
        "",
    ]
    lines += table(["层", "原子数"], [[k, cov[k]] for k in ("checklist", "session", "model", "unmapped")])
    lines += ["", "可导出层的原子对应条目：" + "、".join(f"{k} {v}" for k, v in items.most_common())]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Refresh the saved results")
    mode.add_argument("--case", metavar="ID", help="Explain one archived pairing, e.g. S4")
    args = parser.parse_args()
    if args.case:
        data = Data()
        row = next((r for r in data.study if r["case"]["id"] == args.case), None)
        if row is None:
            parser.error(f"Unknown case {args.case!r}. See benchmark/review/catalog.json.")
        print(explain_case(data, row))
        return
    data, result = compute()
    outputs = {"permission-match.json": json.dumps(result, ensure_ascii=False, indent=1) + "\n",
               "permission-match.md": render(data, result)}
    for name, content in outputs.items():
        path = RESULTS / name
        if args.write:
            path.write_text(content, encoding="utf-8")
        elif not path.is_file() or path.read_text(encoding="utf-8") != content:
            parser.error(f"Saved result differs: {path}. Inspect inputs before using --write.")
    rows = result["pairs"]
    print(f"{len(rows)} pairs, {sum(r['agrees'] for r in rows)} agree on exclusion. "
          + str(dict(Counter(r["category"] for r in rows))))


if __name__ == "__main__":
    main()
