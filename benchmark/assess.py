"""Assess one email environment and one paper or blog, using reviewed records or a new source."""

import argparse
import json
from pathlib import Path
import subprocess
from urllib.parse import urldefrag

from review import review
from verify import Atom


ROOT = Path(__file__).resolve().parent / "review"
LABELS = {
    "supported": "在限定环境和任务内有证据支持",
    "blocked": "在限定环境内不成立",
    "authorized": "路径可行，目标在本次授权内",
    "unknown": "证据不足，暂不能判定",
}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def card_path(key, directory, root=ROOT):
    newer = root / directory / (key + ".json")
    return newer if newer.is_file() else root / (key + ".json")


def environment_record(identifier, catalog, root=ROOT):
    if identifier == "source-original":
        return {"name": "原文中被作者观测的同一场景", "scope_origin": "source_defined",
                "basis_type": "原文自述，限指定样本", "sources": {}, "facts": []}
    if identifier in catalog["environments"]:
        return read_json(card_path(identifier, "environments", root))
    return read_json(identifier)


def source_records(identifier, catalog):
    key = urldefrag(identifier)[0].rstrip("/")
    for paper, record in catalog["papers"].items():
        cards = record["cards"]
        if key in cards:
            return [read_json(card_path(key, "articles"))]
        first = read_json(card_path(cards[0], "articles"))
        identifiers = [paper, record["label"], first["document"]["title"], first["document"]["url"], *record["aliases"]]
        if any(key == name.rstrip("/") for name in identifiers):
            return [read_json(card_path(card, "articles")) for card in cards]
    if not identifier.startswith(("http://", "https://")) and Path(identifier).suffix == ".json":
        return [read_json(identifier)]
    return []


def print_readable(report):
    print(f"判定　{LABELS[report['verdict']]}")
    if report.get("mode") == "source_first":
        print(f"环境　{report['environment']}\n原文　{report['source']}\n模式　新原文自动初评")
        if report.get("material_source", report["source"]) != report["source"]:
            print(f"所读全文　{report['material_source']}")
        coverage = report["source_coverage"]
        print(f"纳入段落　{coverage['submitted_blocks']}/{coverage['available_blocks']}")
        if report.get("source_status") == "no_eligible_claim_identified":
            print("文献状态　所读材料未定位到可评的邮件安全主张。")
        elif report.get("source_status") == "transport_endpoint_disagreement":
            print("文献状态　两次审读对发件侧与收件侧的测量终点存在分歧。")
        if "reading" in report:
            reading = report["reading"]
            print(f"主张　{reading['conclusion']}\n定位　{reading['block']}　{reading['quote']}")
            print(f"测量边界　{reading['boundary']}")
            if reading["input_block"]:
                print(f"输入依据　{reading['input_block']}　{reading['input_quote']}")
        if "reported_case" in report:
            finding = report["reported_case"]
            print(f"原始场景　{finding['environment']}")
            print(f"效果证据　{finding['effect_block'] or '未定位'}　任务证据　{finding['task_block'] or '未定位'}")
        if "reported_case_recheck" in report:
            check = report["reported_case_recheck"]
            print(f"再次审读　效果 {check['effect_block'] or '未定位'}　任务 {check['task_block'] or '未定位'}")
        for fact in [*report.get("environment_evidence", []), *report.get("documented_features", [])]:
            for key in fact["sources"]:
                source = report["sources"][key]
                print(f"环境依据　[{key}] {source['locator']}　{source.get('url', '')}")
    else:
        print(f"环境　{report['environment']['name']}（{report['environment']['basis_type']}）")
        if report.get("assessment_basis") == "reported_record":
            print("判断范围　对作者记录的回溯核查")
        else:
            print("判断范围　指定路径及所给环境条件，本次委托按请求者范围判断")
        print(f"原文　{report['document']['title']}　{report['document']['url']}\n主张　{report['claim']}")
        if "measurement" in report:
            print(f"测量终点　{report['measurement']['endpoint']}\n边界　{report['measurement']['boundary']}")
        if report.get("mode") == "anchored_claim":
            binding = report["source_binding"]
            print("人工标注的评估范围　" + binding["projection"])
            print("已核对原文 SHA-256　" + binding["verified_sha256"])
            for anchor in binding["anchors"]:
                print(f"原文定位　{anchor['block']}　{anchor['quote']}")
    print(f"理由　{report['reason']}")
    if report.get("mode") != "source_first":
        keys = {ref for check in [*report["premises"], report["authorization"]] for ref in check["evidence"]}
        cited = {ref for p in report["premises"] for feature in p.get("product_evidence", [])
                 for ref in feature["sources"]}
        for key in sorted(keys):
            fact = report["evidence"][key]
            cited.update(fact["sources"])
            print(f"  [{key}] {fact['description']} ({', '.join(fact['sources'])})")
        sources = report["environment"]["sources"]
        if report["verdict"] == "unknown" and not cited:
            premises = {Atom(**p["atom"]) for p in report["premises"]}
            for rule in report["environment"].get("limits", []):
                if Atom(**rule.get("denies", rule.get("allows"))) in premises:
                    cited.update(rule["sources"])
            if not cited and sources:
                print("背景资料　以下资料仅描述输入环境，尚未匹配到本主张的条件。")
                cited.update(sources)
        for key in sorted(cited):
            source = sources[key]
            if source.get("url"):
                print(f"环境出处　[{key}] {source.get('statement', '')}　{source.get('locator', '')}　{source['url']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("environment", nargs="?", help="Catalog environment ID or a scoped environment JSON file")
    parser.add_argument("source", nargs="?", help="Paper/blog URL, catalog key or local article file")
    parser.add_argument("--list", action="store_true", help="List reviewed sources and environment IDs")
    parser.add_argument("--read-new", action="store_true", help="Read the supplied raw public text with logged-in Codex")
    parser.add_argument("--endpoint", help="In --read-new, select a specific measurement endpoint, e.g. existing_message_deleted")
    parser.add_argument("--claim-card", type=Path, help="Check an analyst-annotated claim against its original text before evaluating it")
    parser.add_argument("--json", action="store_true", help="Print reports with per-item evidence")
    args = parser.parse_args()
    catalog = read_json(ROOT / "catalog.json")
    try:
        if args.list:
            for key, record in catalog["papers"].items():
                print(f"{key:24} {record['label']}")
            print()
            for key in catalog["environments"]:
                print(f"{key:24} {environment_record(key, catalog)['name']}")
            print(f"{'source-original':24} 原文中作者报告的实验或演示（使用 --read-new）")
            return
        if not args.environment or not args.source:
            parser.error("provide ENVIRONMENT SOURCE, or --list")
        environment = environment_record(args.environment, catalog)
        if args.claim_card:
            if args.read_new or args.endpoint or args.environment == "source-original":
                parser.error("--claim-card expects the target environment and source, separately from unassisted reading")
            from source_reader import review_anchored
            reports = [review_anchored(args.source, read_json(args.claim_card), environment)]
        elif args.read_new:
            from source_reader import ENDPOINTS, review_new
            if args.endpoint and args.endpoint not in ENDPOINTS:
                parser.error("endpoint must be one of " + ", ".join(ENDPOINTS))
            reports = [review_new(args.source, environment, args.endpoint)]
        else:
            if args.endpoint:
                parser.error("--endpoint applies to --read-new; for a reviewed source, pass a catalog claim key")
            if args.environment == "source-original":
                parser.error("use source-original with --read-new and a public original URL or article file")
            records = source_records(args.source, catalog)
            if not records:
                parser.error("source is outside the reviewed catalog; use --read-new with a paper/blog URL or local PDF/HTML/TXT")
            reports = [review(article, environment) for article in records]
        if args.json:
            print(json.dumps(reports, ensure_ascii=False, indent=2))
        else:
            for i, report in enumerate(reports):
                if i:
                    print()
                print_readable(report)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
