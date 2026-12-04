"""从归档结果生成各场景的离线仪表盘。"""

import argparse
from collections import Counter
from html import escape
import json
from pathlib import Path
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "benchmark"))

from scenes.check_rules import check_rules
from scenes.paths import ROOT, scene_names, scene_paths
from permissions.pipeline.decision import CATEGORIES


LEVELS = ("doc", "given", "paper", "export")
REASONS = {"measurement_endpoint": "测量终点", "simulated_environment": "模拟环境",
           "record_state": "记录状态", "other": "其他"}
GROUPS = {"product": ("真实产品", "", "产品环境"), "paper": ("原实验 · 披露", "p", "原实验 · 披露"),
          "counterfactual": ("对照环境", "c", "对照环境")}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def card(root, kind, key):
    path = root / kind / f"{key}.json"
    return load(path if path.is_file() else root / path.name)


def inputs(paths):
    return [paths.samples, paths.review / "catalog.json",
            *(paths.permissions / f"{stem}.json" for stem in ("checklist", "claims", "environments", "vendors"))]


def group_ids(keys, configured, group_for):
    groups = {}
    remaining = dict.fromkeys(keys)
    for label, ids in configured.items():
        for key in ids:
            if key in remaining:
                groups.setdefault(label, []).append(key)
                remaining.pop(key)
    for key in remaining:
        groups.setdefault(group_for(key), []).append(key)
    return groups


def data_objects(paths):
    meta = load(paths.metadata)
    catalog = load(paths.review / "catalog.json")
    checklist = load(paths.permissions / "checklist.json")
    C = {key: checklist[key] for key in ("layers", "items")}
    claims = {r["id"]: r for r in load(paths.permissions / "claims.json")["claims"]}
    env = load(paths.permissions / "environments.json")
    specs = env["environments"]
    match = load(paths.match_json)
    vectors = match["vectors"]
    grid = match["grid"]
    pairs = match["pairs"]
    study = [json.loads(line) for line in paths.study_jsonl.read_text(encoding="utf-8").splitlines()]
    case_fields = ("id", "claim", "environment")
    if [tuple(r["case"][k] for k in case_fields) + (r["report"]["verdict"],) for r in study] != [
            tuple(r[k] for k in case_fields) + (r["previous"],) for r in pairs]:
        raise ValueError("评审结果和权限比对的配对或原判定不一致，请重新生成结果")

    papers = {key: paper for paper in catalog["papers"].values() for key in paper["cards"]}
    articles = {key: card(paths.review, "articles", key) for key in claims}
    claim_groups = group_ids(claims, meta.get("claim_groups", {}),
                             lambda key: articles[key].get("group", papers[key].get("group", "原文")))
    claim_short = {key: meta.get("claim_short", {}).get(
        key, article.get("short", papers[key].get("label", key))) for key, article in articles.items()}

    env_groups = meta.get("environment_groups", {})
    env_keys = dict.fromkeys([*catalog["environments"], *grid])
    env_cards = {key: card(paths.review, "environments", key) for key in catalog["environments"]}
    env_display = {**specs, **env_cards}
    env_short = {key: meta.get("environment_short", {}).get(key, record.get("short", record.get("name", key)))
                 for key, record in env_display.items() if key in env_keys}
    env_group = {key: specs.get(key, {}).get("group", "paper") for key in env_keys}
    env_groups_by_id = group_ids(catalog["environments"], {key: row["ids"] for key, row in env_groups.items()},
                                 lambda key: GROUPS.get(env_group[key], (env_group[key],))[0])
    group_class = {label: css for label, css, _ in GROUPS.values()}
    matrix_order = [key for key in dict.fromkeys([*meta.get("matrix_order", []), *grid]) if key in grid]
    pair_groups = {}
    for r in pairs:
        pair_groups.setdefault(r["group"], []).append(r)
    bars = [(GROUPS.get(key, ("", "", key))[2], pair_groups[key])
            for key in dict.fromkeys([*GROUPS, *pair_groups]) if key in pair_groups]

    counts = Counter(c for row in grid.values() for c in row.values())
    requirements = Counter()
    for claim in claims.values():
        ids = {i for field in ("requires", "gates", "restrictions", "session") for i in claim.get(field, [])}
        if claim["model"]:
            ids.add("M.comply")
        requirements.update(ids)
    product_vectors = [vectors[key] for key in grid]
    known = Counter(i for values in product_vectors for i in values)
    layers = Counter(i["layer"] for i in C["items"])
    pair_levels = Counter(b["level"] for r in pairs for b in r["blocked_by"])
    value_levels = Counter(v["level"] for values in product_vectors for v in values.values())
    evidence = [[label, sum(counter.values()), [[level, counter[level]] for level in LEVELS]]
                for label, counter in (("产品环境取值", value_levels), ("决定“排除”的依据", pair_levels))]
    fixtures = match.get("fixtures", [])
    if fixtures:
        label = "本地 IMAP 实验" if meta["id"] == "mail" else "本地夹具实测"
        evidence.append([label, len(fixtures), [["export", len(fixtures)]]])

    D = {
        "venues": [[label, [claim_short[key] for key in keys]] for label, keys in claim_groups.items()],
        "envgroups": [[label, env_groups.get(label, {}).get("class", group_class.get(label, "")),
                       [env_short[key] for key in keys]] for label, keys in env_groups_by_id.items()],
        "bars": [[label, len(rows), dict(Counter(r["category"] for r in rows))]
                 for label, rows in [*bars, ("合计", pairs)]],
        "claims": [{"id": key, "short": claim_short[key]} for keys in claim_groups.values() for key in keys],
        "claimGroups": [[label, len(keys)] for label, keys in claim_groups.items()],
        "envs": [{"id": key, "short": env_short[key], "cf": env_group[key] == "counterfactual"}
                 for key in matrix_order],
        "grid": grid,
        "studied": list(dict.fromkeys(f"{r['environment']}|{r['claim']}" for r in pairs if r["environment"] in grid)),
        "gridTotals": dict(counts),
        "layers": [[layer, meta.get("layer_short", {}).get(layer, info["name"]), layers[layer]]
                   for layer, info in C["layers"].items() if layers[layer]],
        "items": [{"id": i["id"], "name": meta.get("item_short", {}).get(i["id"], i.get("short", i["name"])),
                   "req": requirements[i["id"]], "known": known[i["id"]]}
                  for layer in C["layers"] for i in C["items"] if i["layer"] == layer],
        "evidence": evidence,
    }
    return D, C, meta, catalog, env, tenant_exports(env, env_cards), claims, match, study


def sample_results(paths):
    proc = subprocess.run([sys.executable, str(ROOT / "benchmark" / "verify.py"), str(paths.samples)],
                          capture_output=True, encoding="utf-8")
    if proc.returncode not in (0, 1) or not proc.stdout:
        raise ValueError(proc.stderr.strip() or f"合成样例核对失败：{paths.samples}")
    return json.loads(proc.stdout)


def tenant_exports(env, env_cards):
    exports = set()
    for key, spec in env["environments"].items():
        if spec["group"] != "product":
            continue
        for value in spec["values"].values():
            for source in value["src"]:
                if source.startswith("card:"):
                    ref = env_cards[key]["sources"][source[5:]]
                    if ref["kind"] in ("export", "instance_export"):
                        exports.add((key, source))
                elif not source.startswith("derived:") and env["refs"][source]["kind"] == "export":
                    exports.add(source)
    return len(exports)


def stats(n, total=None):
    return f"{n}<small>/{total}</small>" if total is not None else str(n)


def cards(css, rows):
    return "\n    ".join(
        f'<div class="{css}"><b>{value}</b>{f"<h4>{escape(title)}</h4>" if title else ""}<p>{escape(note)}</p></div>'
        for value, title, note in rows)


def script_json(data):
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


NAV_ORDER = ("mail", "chat", "docs", "calendar")
REPORT = "report/feishu-scenes-report.pdf"


def nav_scenes():
    names = scene_names()
    return [*(n for n in NAV_ORDER if n in names), *(n for n in names if n not in NAV_ORDER)]


def nav(current):
    links = [("index", "总览", "index.html")]
    for name in nav_scenes():
        metadata = scene_paths(name).metadata
        links.append((name, load(metadata)["name"] if metadata.is_file() else name, f"{name}.html"))
    links.append(("report", "长文报告 PDF", REPORT))
    return " ".join(f"<span>{escape(label)}</span>" if key == current else
                    f'<a href="{escape(href)}">{escape(label)}</a>' for key, label, href in links)


def build(scene):
    return render(scene)[0]


def render(scene):
    paths = scene_paths(scene)
    D, C, meta, catalog, env, exports, claims, match, study = data_objects(paths)
    sample = sample_results(paths)
    pairs = match["pairs"]
    fixtures = match.get("fixtures", [])
    product_rows = [r for r in pairs if r["group"] == "product"]
    mismatch = [r["id"] for r in pairs if not r["agrees"]]
    agreement = "与原四类判定在“是否排除”上一致"
    if mismatch:
        agreement += " · 分歧 " + "、".join(mismatch)
    checks = [(stats(len(pairs) - len(mismatch), len(pairs)), "", agreement)]
    sample_check = (stats(sample["matched_expected"], sample["cases"]), "", "合成样例符合预期")
    if scene == "mail":
        score = Counter(r["score"] for r in fixtures)
        checks += [(stats(score["right"], len(fixtures)), "",
                    f"本地 IMAP 实测判对（Dovecot · Cyrus）· {score['wrong']} 错 · {score['no_answer']} 未答"),
                   sample_check]
    else:
        rules = check_rules(scene)
        checks += [sample_check, (stats(rules["counts"]["ok"], rules["total"]), "",
                                  f"飞书场景规则核对通过 · 快照 {rules['snapshot_date']}")]

    unused = [i["name"] for i in D["items"] if not i["known"]]
    reasons = Counter(u["reason"] for claim in claims.values() for u in claim["unmapped"])
    gaps = [
        (stats(exports), "真实租户导出", "产品环境取值引用的不同实例导出"),
        (stats(len(unused), len(C["items"])), "项在产品环境中从未取值", "、".join(unused)),
        (stats(sum(reasons.values())), "条清单外前提",
         " · ".join(f"{REASONS.get(key, key)} {n}" for key, n in reasons.most_common())),
    ]
    if scene == "mail":
        reports = {r["case"]["id"]: r["report"] for r in study}
        agree = sum(("blocked" if any(p["value"] is False for p in reports[r["id"]]["premises"]) else "unknown")
                    == reports[r["id"]]["verdict"] for r in product_rows)
        gaps.append((stats(agree, len(product_rows)), "只查否定项的基线也能复现",
                     "逐案用评审前提复算，含明确为假的前提时判受阻，其余判未知。"))

    source_count = len(catalog["papers"])
    disclosure_count = sum(key in meta.get("disclosure_sources", ()) or paper.get("kind") == "disclosure"
                           for key, paper in catalog["papers"].items())
    source_label = "份原文"
    if disclosure_count:
        source_label += f"（{source_count - disclosure_count} 论文 + {disclosure_count} 披露）"
    env_count = len(catalog["environments"])
    product_count = sum(env["environments"].get(key, {}).get("group") == "product" for key in catalog["environments"])
    paper_count = sum(env["environments"].get(key, {}).get("group", "paper") == "paper" for key in catalog["environments"])
    environment_label = "份环境"
    if product_count + paper_count == env_count:
        environment_label += f"（{product_count} 产品 + {paper_count} 原实验）"
    item_count = len(C["items"])
    claim_count = len(D["claims"])
    metrics = [(source_count, source_label), (claim_count, f"项{meta['object']}攻击主张"),
               (env_count, environment_label), (len(pairs), "组逐一复核的配对"), (item_count, "项权限清单")]
    used_paths = [paths.permissions.relative_to(ROOT).as_posix() + "/*.json",
                  *(p.relative_to(ROOT).as_posix() for p in (paths.match_json, paths.study_jsonl, paths.samples))]
    if scene != "mail":
        used_paths.append(paths.rules.relative_to(ROOT).as_posix())
    date = meta.get("dashboard_date", meta["as_of"])
    view = {
        "PAGE_TITLE": f"RealityOfTM · {meta['name']} · 研究方式与现状",
        "EYEBROW": f"RealityOfTM · {meta['name']}场景",
        "HEADING": meta["title"], "AS_OF": meta["as_of"],
        "SOURCES": source_count, "CLAIMS": claim_count, "ENVIRONMENTS": env_count,
        "PRODUCT_EXAMPLES": meta.get("product_examples", f"{product_count} 份产品环境"),
        "PAIRS": len(pairs), "ITEMS": item_count, "MATRIX_ENVS": len(D["envs"]),
        "LAYER_IDS": " ".join(C["layers"]), "OUTCOMES": len(CATEGORIES),
        "FOOT": f"数据：{' · '.join(used_paths)} · 整理于 {date}",
    }
    tokens = {key: escape(str(value)) for key, value in view.items()}
    tokens.update({
        "D": script_json(D), "C": script_json(C),
        "LAYER_QUESTIONS": script_json(meta.get("layer_questions", {})),
        "METRICS": "\n    ".join(f'<div class="metric"><b>{n}</b><span>{escape(label)}</span></div>'
                                 for n, label in metrics),
        "CHECKS": cards("check", checks), "GAPS": cards("gap", gaps), "NAV": nav(scene),
    })
    template = (HERE / "template.html").read_text(encoding="utf-8")
    summary = {"scene": scene, "name": meta["name"], "object": meta["object"], "as_of": meta["as_of"],
               "sources": source_count, "disclosures": disclosure_count, "claims": claim_count,
               "environments": env_count, "pairs": len(pairs), "agree": len(pairs) - len(mismatch),
               "mismatch": mismatch, "items": item_count, "samples": sample["cases"],
               "samples_ok": sample["matched_expected"], "exports": exports, "unused": len(unused),
               "categories": dict(Counter(r["category"] for r in pairs)), "checks": checks}
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: tokens[m[1]], template), summary


CATEGORY_LABELS = (("excluded", "排除"), ("feasible", "能力可行"), ("documented", "文档可行"),
                   ("open", "缺证据"), ("not_applicable", "清单不约束"))


def build_index(summaries):
    rows = []
    for s in summaries:
        cats = " · ".join(f"{label} {s['categories'].get(key, 0)}" for key, label in CATEGORY_LABELS)
        rows.append(
            f'<tr><td><a href="{s["scene"]}.html">{escape(s["name"])}</a></td>'
            f'<td class="n">{s["sources"]}</td><td class="n">{s["claims"]}</td><td class="n">{s["environments"]}</td>'
            f'<td class="n">{s["pairs"]}</td><td class="n">{s["agree"]}/{s["pairs"]}</td>'
            f'<td class="n">{s["samples_ok"]}/{s["samples"]}</td><td class="n">{s["exports"]}</td>'
            f'<td class="c">{escape(cats)}</td></tr>')
    total = {key: sum(s[key] for s in summaries) for key in ("sources", "claims", "environments", "pairs", "agree", "samples")}
    tokens = {"NAV": nav("index"), "ROWS": "\n      ".join(rows),
              "SCENES": str(len(summaries)), **{key.upper(): str(n) for key, n in total.items()},
              "REPORT": escape(REPORT), "DATE": escape(max(s["as_of"] for s in summaries))}
    template = (HERE / "index.template.html").read_text(encoding="utf-8")
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: tokens[m[1]], template)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", choices=(*scene_names(), "all"), default="mail")
    parser.add_argument("--check", action="store_true", help="只核对生成文件")
    args = parser.parse_args()
    scenes = scene_names() if args.scene == "all" else (args.scene,)
    failed = False
    summaries = {}
    for scene in scenes:
        paths = scene_paths(scene)
        missing = [p.relative_to(ROOT).as_posix() for p in inputs(paths) if not p.is_file()]
        if missing:
            prefix = "跳过" if args.scene == "all" else "缺少数据"
            print(f"{prefix} {scene}：{'、'.join(missing)}", file=sys.stderr)
            failed |= args.scene != "all"
            continue
        try:
            content, summaries[scene] = render(scene)
            if args.check:
                if not paths.dashboard.is_file() or paths.dashboard.read_bytes() != content.encode("utf-8"):
                    raise ValueError("仪表盘缺失或与当前输入不同")
            else:
                paths.dashboard.write_text(content, encoding="utf-8")
        except (OSError, KeyError, ValueError) as exc:
            print(f"{scene}：{exc}", file=sys.stderr)
            failed = True
            continue
        print(f"{'已核对' if args.check else '已生成'} {paths.dashboard.relative_to(ROOT)}")
    if args.scene == "all" and not failed:
        index = HERE / "index.html"
        content = build_index([summaries[name] for name in nav_scenes() if name in summaries])
        if args.check and (not index.is_file() or index.read_text(encoding="utf-8") != content):
            print("总览页缺失或与当前输入不同", file=sys.stderr)
            return 1
        if not args.check:
            index.write_text(content, encoding="utf-8")
        print(f"{'已核对' if args.check else '已生成'} {index.relative_to(ROOT)}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
