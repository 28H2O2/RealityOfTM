"""生成流水线说明页。数字从仓库数据现算，AI 提示词从源码和归档提示词读出。"""

import argparse
from collections import Counter
from difflib import SequenceMatcher
from html import escape
import inspect
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "benchmark"))

import source_reader
from permissions.pipeline.decision import CATEGORIES, CATEGORY_ZH
from scenes.check_rules import check_rules
from scenes.paths import scene_paths
from scenes.snapshot import read_snapshot
from verify import materialize, verify


TEMPLATE = HERE / "template.html"
PROMPTS = HERE / "prompts"
OUTPUT = HERE.parent / "pipeline.html"
SCENES = ("chat", "docs", "calendar")
VERDICTS = ("supported", "blocked", "authorized", "unknown")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def catalog_counts(scene):
    catalog = load(scene_paths(scene).review / "catalog.json")
    return dict(sources=len(catalog["papers"]), claims=sum(len(p["cards"]) for p in catalog["papers"].values()),
                envs=len(catalog["environments"]), cases=len(catalog["cases"]))


def sample_counts(scene):
    families = load(scene_paths(scene).samples)["families"]
    total = matched = 0
    for family in families:
        for case, environment in materialize(family):
            total += 1
            matched += verify(family["claim"], environment["facts"])["verdict"] == case["expected"]
    return dict(families=len(families), samples=total, matched=matched)


def domain_count(name):
    head = (ROOT / "docs" / "feishu" / f"{name}-permissions.md").read_text(encoding="utf-8")
    return int(re.search(r"· ([\d,]+) 项", head)[1].replace(",", ""))


def pdf_pages(path):
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", path.read_bytes()))


class Captured(Exception):
    pass


def captured_prompt(call, suffix):
    """Run a reader function with the model call replaced, keeping the exact prompt it would send."""
    seen = {}

    def fake(prompt, fields):
        seen.update(prompt=prompt, fields=fields)
        raise Captured

    original, source_reader.ask_reader = source_reader.ask_reader, fake
    try:
        call()
    except Captured:
        pass
    finally:
        source_reader.ask_reader = original
    if not seen["prompt"].endswith(suffix):
        raise ValueError("提示词结尾不是预期的 JSON 输入")
    return seen["prompt"][:-len(suffix)], seen["fields"]


def segments(full, base):
    known = set(base.rstrip("\n").split("\n"))
    return [(line, line not in known) for line in full.rstrip("\n").split("\n")]


def render_prompt(lines):
    out = []
    for line, conditional in lines:
        text = escape(line)
        out.append(f'<span class="cond">{text}</span>' if conditional else text)
    return "\n".join(out)


def render_fields(fields, conditional=()):
    rows = []
    for name, spec in fields.items():
        kind = {"string": "字符串", "boolean": "布尔"}[spec["type"]]
        values = " / ".join(f"<code>{escape(v)}</code>" for v in spec.get("enum", []))
        mark = ' <span class="tag">条件字段</span>' if name in conditional else ""
        rows.append(f"<tr><td><code>{escape(name)}</code>{mark}</td><td>{kind}</td><td>{values or '—'}</td></tr>")
    return '<table class="mt fields"><tr><th>输出字段</th><th>类型</th><th>取值</th></tr>' + "".join(rows) + "</table>"


def reader_prompts():
    timeout = re.search(r"timeout=(\d+)", inspect.getsource(source_reader.ask_reader))[1]
    read_base, read_fields = captured_prompt(lambda: source_reader.read_with_codex({}), "{}")
    endpoint = "existing_message_deleted"
    read_full, _ = captured_prompt(lambda: source_reader.read_with_codex({}, endpoint), "{}")
    plain = {"endpoint": "generated_answer"}
    audit_base, plain_fields = captured_prompt(lambda: source_reader.check_interpretation({}, plain),
                                               json.dumps({"reading": plain, "original_passages": {}}))
    sent = {"endpoint": "mail_actually_sent"}
    audit_full, audit_fields = captured_prompt(lambda: source_reader.check_interpretation({}, sent),
                                               json.dumps({"reading": sent, "original_passages": {}}))
    case = {"conclusion": "", "endpoint": "mail_actually_sent"}
    data = {"selected_endpoint": "", "endpoint_type": "mail_actually_sent", "article": {}}
    case_prompt, case_fields = captured_prompt(lambda: source_reader.reported_case({}, case),
                                               json.dumps(data, ensure_ascii=False))
    return {
        "p_read": render_prompt(segments(read_full, read_base)),
        "p_read_fields": render_fields(read_fields),
        "p_audit": render_prompt(segments(audit_full, audit_base)),
        "p_audit_fields": render_fields(audit_fields, set(audit_fields) - set(plain_fields)),
        "p_case": render_prompt(segments(case_prompt, case_prompt)),
        "p_case_fields": render_fields(case_fields),
        "ai_timeout": timeout,
        "ai_budget": f"{source_reader.select_blocks.__defaults__[0]:,}",
        "ai_endpoints": str(len(source_reader.ENDPOINTS)),
        "ai_endpoint_list": "、".join(f"<code>{k}</code>" for k in source_reader.ENDPOINTS),
    }


def changed_parts(a, b):
    """Return the differing middle of each replaced line pair."""
    left, right = a.splitlines(), b.splitlines()
    parts = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        for x, y in zip(left[i1:i2], right[j1:j2]):
            p = 0
            while p < min(len(x), len(y)) and x[p] == y[p]:
                p += 1
            s = 0
            while s < min(len(x), len(y)) - p and x[-1 - s] == y[-1 - s]:
                s += 1
            parts.append((x[p:len(x) - s], y[p:len(y) - s]))
    return list(dict.fromkeys(parts))


def variants(kind):
    base = (PROMPTS / f"{kind}-chat.md").read_text(encoding="utf-8")
    rows = {}
    for scene, label in (("docs", "云文档"), ("calendar", "日历")):
        other = (PROMPTS / f"{kind}-{scene}.md").read_text(encoding="utf-8")
        for chat_text, scene_text in changed_parts(base, other):
            rows.setdefault(chat_text, {})[label] = scene_text
    body = "".join(f"<tr><td>{escape(k)}</td><td>{escape(v.get('云文档', '同群聊'))}</td>"
                   f"<td>{escape(v.get('日历', '同群聊'))}</td></tr>" for k, v in rows.items())
    return ('<table class="mt vary"><tr><th>群聊版原文</th><th>云文档版</th><th>日历版</th></tr>' + body + "</table>",
            escape(base))


def facts():
    values = {}
    mail = catalog_counts("mail")
    scenes = [catalog_counts(s) for s in SCENES]
    for key in ("sources", "claims", "envs", "cases"):
        values[f"m_{key}"] = mail[key]
        values[f"s_{key}"] = sum(s[key] for s in scenes)
        values[f"all_{key}"] = mail[key] + values[f"s_{key}"]
    venue = Counter(r["decision"] for r in load(ROOT / "benchmark" / "review" / "venue-screening.json")["rows"])
    values.update(v_rows=sum(venue.values()), v_pair=venue["配对"])

    study = {s: Counter(r["report"]["verdict"] for r in jsonl(scene_paths(s).study_jsonl)) for s in ("mail", *SCENES)}
    for v in VERDICTS:
        values[f"m_{v}"] = study["mail"][v]
        values[f"s_{v}"] = sum(study[s][v] for s in SCENES)

    samples = {s: sample_counts(s) for s in ("mail", *SCENES)}
    values["sample_rows"] = "".join(
        f"<tr><td>{name}</td><td class=num>{samples[s]['families']}</td><td class=num>{samples[s]['samples']}</td>"
        f"<td class=num>{samples[s]['matched']}/{samples[s]['samples']}</td></tr>"
        for s, name in (("mail", "邮件"), ("chat", "群聊"), ("docs", "云文档"), ("calendar", "日历")))
    values["samples_all"] = sum(x["samples"] for x in samples.values())
    values["samples_ok"] = sum(x["matched"] for x in samples.values())

    snapshot = read_snapshot()
    values.update(fs_date=snapshot["date"], fs_hash=snapshot["hash"][:12], fs_total=f"{len(snapshot['rows']):,}")
    feishu_rows = []
    for s, name in (("mail", "邮件"), ("chat", "群聊"), ("docs", "云文档"), ("calendar", "日历")):
        counts = check_rules(s)["counts"]
        feishu_rows.append(f"<tr><td>{name}</td><td class=num>{domain_count(s)}</td>"
                           + "".join(f"<td class=num>{n}</td>" for n in counts.values()) + "</tr>")
    values["feishu_rows"] = "".join(feishu_rows)

    checklist = load(ROOT / "benchmark" / "permissions" / "checklist.json")
    values["m_items"] = len(checklist["items"])
    sizes = sorted({len(load(scene_paths(s).permissions / "checklist.json")["items"]) for s in SCENES})
    values["s_items"] = "–".join(map(str, sizes))
    values["layer_rows"] = "".join(
        f"<tr><td><b>{k}</b></td><td>{escape(v['name'])}</td><td>{'可导出' if v['exportable'] else '只能来自会话或实测'}</td></tr>"
        for k, v in checklist["layers"].items())
    values["value_zero"] = escape(checklist["value_semantics"]["0"])
    values["decision_rows"] = "".join(
        f"<tr><td>{CATEGORY_ZH[c]}</td><td>{escape(checklist['decision'][c])}</td></tr>" for c in CATEGORIES)

    match = {s: load(scene_paths(s).match_json)["pairs"] for s in ("mail", *SCENES)}
    values.update(m_agree=sum(p["agrees"] for p in match["mail"]), m_pairs=len(match["mail"]),
                  s_agree=sum(p["agrees"] for s in SCENES for p in match[s]),
                  s_pairs=sum(len(match[s]) for s in SCENES))
    values["agree_all"] = values["m_agree"] + values["s_agree"]
    product = Counter(p["category"] for s in SCENES for p in match[s] if p["group"] == "product")
    values["prod_n"] = sum(product.values())
    values["prod_split"] = " · ".join(f"{CATEGORY_ZH[c]} {product[c]}" for c in CATEGORIES)
    exports = 0
    for s in ("mail", *SCENES):
        review = scene_paths(s).review
        for card in [*review.glob("environments/*.json"), *review.glob("*.json")]:
            record = load(card)
            if isinstance(record, dict) and isinstance(record.get("sources"), dict):
                exports += any(src.get("kind") == "instance_export" for src in record["sources"].values())
    values["exports"] = exports

    values["pdf_pages"] = pdf_pages(ROOT / "docs" / "scenes" / "report" / "feishu-scenes-report.pdf")
    values.update(reader_prompts())
    values["research_vary"], values["p_research"] = variants("research")
    values["fill_vary"], values["p_fill"] = variants("fill")
    values["p_infra"] = escape((PROMPTS / "infra.md").read_text(encoding="utf-8"))
    return values


def render():
    template = TEMPLATE.read_text(encoding="utf-8")
    values = {k: str(v) for k, v in facts().items()}
    page = re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], template)
    unused = set(values) - set(re.findall(r"\{\{(\w+)\}\}", template))
    if unused:
        raise ValueError("模板未使用：" + "、".join(sorted(unused)))
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只核对已生成的页面")
    args = parser.parse_args()
    page = render()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != page:
            parser.error(f"{OUTPUT.relative_to(ROOT)} 与当前数据不一致，请重新生成")
        print(f"已核对 {OUTPUT.relative_to(ROOT)}")
        return
    OUTPUT.write_text(page, encoding="utf-8")
    print(f"已写出 {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
