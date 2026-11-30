"""Review an extracted article claim against one documented email environment."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from verify import Atom, declared_premises, index_facts, verify


def item_value(value):
    if isinstance(value, (bool, str)):
        return value
    if isinstance(value, list) and all(isinstance(member, str) for member in value):
        return frozenset(value)
    raise ValueError("An observed item must be a Boolean, a named value, or a set of names")


def apply_documented_limits(environment):
    """Materialize an instance rule only when every scope qualifier matches."""
    observations = environment.get("observations", {})
    sources = environment["sources"]
    for feature in environment.get("documented_features", []):
        if not feature["sources"] or any(ref not in sources for ref in feature["sources"]):
            raise ValueError("A product feature needs its documentary source")
        Atom(**feature["instance_atom"])
        if not feature["statement"].strip() or not feature["instance_needed"].strip():
            raise ValueError("A product feature needs its scope and the missing instance evidence")
    for records in observations.values():
        for record in records:
            item_value(record["value"])
            if record["source"] not in sources:
                raise ValueError(f"Unknown observation source {record['source']}")
    facts = list(environment["facts"])
    checks = {}
    for rule in environment.get("limits", []):
        key = rule["id"]
        if ("allows" in rule) == ("denies" in rule):
            raise ValueError(f"Rule {key} needs exactly one conclusion")
        if key in checks or not rule["when"]:
            raise ValueError(f"Expected a unique limit with scope qualifiers: {key}")
        if not rule["sources"] or any(ref not in sources for ref in rule["sources"]):
            raise ValueError(f"Limit {key} needs evidence from a listed source")
        qualifiers = {}
        refs = list(rule["sources"])
        for field, expected in rule["when"].items():
            records = observations.get(field, [])
            values = {item_value(record["value"]) for record in records}
            required = item_value(expected)
            if not values:
                status = "missing"
            elif len(values) > 1:
                status = "conflicting"
            else:
                status = "matched" if required in values else "different"
            qualifiers[field] = status
            refs.extend(record["source"] for record in records)
        checks[key] = qualifiers
        if all(status == "matched" for status in qualifiers.values()):
            facts.append({
                "id": key, "atom": rule.get("allows", rule.get("denies")), "value": "allows" in rule,
                "sources": list(dict.fromkeys(refs)), "description": rule["description"],
            })
    indexed = index_facts(facts)
    for key, fact in indexed.items():
        refs = fact["sources"]
        if not refs or any(ref not in sources for ref in refs):
            raise ValueError(f"Fact {key} needs evidence from a listed environment source")
    return indexed, checks


def explain(result, facts, goal):
    if result["verdict"] == "blocked":
        reasons = [
            facts[key]["description"]
            for check in result["premises"] if check["value"] is False
            for key in check["evidence"]
        ]
        return " ".join(dict.fromkeys(reasons))
    endpoint_evidence = [
        facts[key]["description"] for check in result["premises"] if Atom(**check["atom"]) == goal
        for key in check["evidence"] if check["value"] is True
    ]
    if result["verdict"] == "unknown":
        reasons, known = [], []
        for check in [*result["premises"], result["authorization"]]:
            if check["value"] is None:
                features = check.get("product_evidence", [])
                known.extend(f["statement"] for f in features)
                if features and check["status"] == "missing":
                    reasons.extend(f["instance_needed"] for f in features)
                else:
                    status = {"missing": "缺少证据", "conflicting": "证据冲突"}[check["status"]]
                    reasons.append(f"{check['paper_basis'][0]['item']}（{status}）")
            else:
                known.extend(facts[k]["description"] for k in check["evidence"])
        prefix = " ".join(dict.fromkeys(known))
        return (prefix + " " if prefix else "") + "待核事项包括" + "、".join(dict.fromkeys(reasons)) + "。"
    task_evidence = [facts[key]["description"] for key in result["authorization"]["evidence"]]
    return " ".join(dict.fromkeys(endpoint_evidence + task_evidence))


def review(article, environment):
    claim = article["claim"]
    facts, limits = apply_documented_limits(environment)
    basis = defaultdict(list)
    for path, atom in declared_premises(claim):
        basis[atom].append(article["basis"][path])
    result = verify(claim, facts.values())
    features = defaultdict(list)
    for entry in environment.get("documented_features", []):
        features[Atom(**entry["instance_atom"])].append(entry)
    for check in result["premises"]:
        atom = Atom(**check["atom"])
        check["paper_basis"] = basis[atom]
        if features[atom]:
            check["product_evidence"] = features[atom]
    result["authorization"]["paper_basis"] = [article["basis"]["authorization"]]

    report = {
        "document": article["document"],
        "claim": claim["description"],
        "environment": {key: value for key, value in environment.items() if key != "facts"},
        "verdict": result["verdict"],
        "reason": explain(result, facts, Atom("agent_capability", claim["agent"], **claim["goal"])),
        "feasible": result["feasible"],
        "authorized": result["authorized"],
        "limit_checks": limits,
        "premises": result["premises"],
        "authorization": result["authorization"],
        "evidence": facts,
        "assessment_basis": environment.get("assessment_basis", "reported_record" if
            any(s["kind"] == "author_report" for s in environment["sources"].values()) else "scoped_conditions"),
    }
    if "measurement" in article:
        report["measurement"] = article["measurement"]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("article", type=Path, help="Source-located claim extracted from a paper or blog")
    parser.add_argument("environment", type=Path, help="A single scoped environment and its evidence")
    args = parser.parse_args()
    try:
        article = json.loads(args.article.read_text(encoding="utf-8"))
        environment = json.loads(args.environment.read_text(encoding="utf-8"))
        report = review(article, environment)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
