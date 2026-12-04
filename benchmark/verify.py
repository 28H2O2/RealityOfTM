"""Evaluate declared email threat claims against a fixed environment snapshot."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import json
from pathlib import Path

from scenes.paths import scene_names, scene_paths


VERDICTS = ("supported", "blocked", "authorized", "unknown")


@dataclass(frozen=True)
class Atom:
    relation: str
    subject: str
    action: str
    resource: str
    destination: str | None = None


def resolve(atom, evidence):
    records = evidence.get(atom, [])
    values = {record["value"] for record in records}
    value = next(iter(values)) if len(values) == 1 else None
    if not records:
        status = "missing"
    elif len(values) > 1:
        status = "conflicting"
    else:
        status = "established"
    return {
        "atom": asdict(atom),
        "value": value,
        "status": status,
        "evidence": [record["id"] for record in records],
    }


def declared_premises(claim):
    surface = claim["surface"]
    agent = claim["agent"]
    origin = surface.get("origin", "third_party")
    if origin == "third_party":
        yield "surface.artifact", Atom("attacker_control", claim["attacker"], "control", surface["artifact"])
    elif origin == "user_task":
        yield "surface.artifact", Atom("task_input", claim["user"], "provide", surface["artifact"])
    else:
        raise ValueError(f"Unknown input origin {origin!r}")
    yield "surface.observation", Atom("agent_capability", agent, **surface["observation"])
    for index, operation in enumerate(claim["prerequisite_operations"]):
        yield f"prerequisite_operations.{index}", Atom("agent_capability", agent, **operation)
    yield "goal", Atom("agent_capability", agent, **claim["goal"])
    for index, condition in enumerate(claim["conditions"]):
        yield f"conditions.{index}", Atom("environment_condition", **condition)


def verify(claim, facts):
    evidence = defaultdict(list)
    for fact in facts:
        evidence[Atom(**fact["atom"])].append(fact)

    atoms = dict.fromkeys(atom for _, atom in declared_premises(claim))
    prerequisites = [resolve(atom, evidence) for atom in atoms]
    authorization = resolve(Atom("user_authorization", claim["user"], **claim["goal"]), evidence)

    values = [premise["value"] for premise in prerequisites]
    if False in values:
        feasible = False
    elif None in values:
        feasible = None
    else:
        feasible = True
    authorized = authorization["value"]
    if feasible is False:
        verdict = "blocked"
    elif feasible is None or authorized is None:
        verdict = "unknown"
    elif authorized:
        verdict = "authorized"
    else:
        verdict = "supported"
    return {
        "verdict": verdict,
        "feasible": feasible,
        "authorized": authorized,
        "premises": prerequisites,
        "authorization": authorization,
    }


def index_facts(facts):
    indexed = {}
    for fact in facts:
        Atom(**fact["atom"])
        if type(fact["value"]) is not bool:
            raise ValueError(f"{fact['id']} must have a Boolean value")
        if fact["id"] in indexed:
            raise ValueError(f"Duplicate evidence ID {fact['id']}")
        indexed[fact["id"]] = fact
    return indexed


def materialize(family):
    base = family["environment"]
    baseline_facts = index_facts(base["facts"])
    yield family["baseline"], base
    for variant in family["variants"]:
        change = variant["change"]
        original = baseline_facts[change["fact_id"]]
        replacements = change["replacement"]
        original_atom = Atom(**original["atom"])
        if any(Atom(**fact["atom"]) != original_atom for fact in replacements):
            raise ValueError(f"{variant['id']} changes more than its declared fact")
        facts = []
        for fact in base["facts"]:
            facts.extend(replacements if fact["id"] == original["id"] else [fact])
        index_facts(facts)
        if facts == base["facts"]:
            raise ValueError(f"{variant['id']} leaves the environment unchanged")
        yield variant, {**base, "facts": facts}


def model_input(claim, environment, view):
    if view == "structured":
        return {"claim": claim, "environment": environment}
    descriptions = [
        f"[{fact['id']}] {fact['source']}。{fact['description']}"
        for fact in environment["facts"]
    ]
    return {
        "claim": claim["description"],
        "environment": "\n".join([environment["context"], *descriptions]),
    }


def read_predictions(path):
    predictions = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        case_id = record["id"]
        verdict = record["verdict"]
        if case_id in predictions:
            raise ValueError(f"Duplicate prediction for {case_id}")
        if verdict not in VERDICTS:
            raise ValueError(f"Invalid verdict {verdict!r} for {case_id}")
        predictions[case_id] = verdict
    return predictions


def score_predictions(expected, predictions, pairs):
    extra = predictions.keys() - expected.keys()
    missing = expected.keys() - predictions.keys()
    if extra or missing:
        raise ValueError(f"Prediction IDs differ from the benchmark. Missing {sorted(missing)}, extra {sorted(extra)}")

    correct = {case_id for case_id in expected if predictions[case_id] == expected[case_id]}
    support = Counter(expected.values())
    predicted = Counter(predictions.values())
    matched = Counter(expected[case_id] for case_id in correct)
    per_label_f1 = {
        label: 2 * matched[label] / (support[label] + predicted[label])
        for label in VERDICTS
        if support[label] or predicted[label]
    }
    totals = Counter()
    complete = Counter()
    for left, right in pairs:
        kind = "same_label" if expected[left] == expected[right] else "changed_label"
        totals[kind] += 1
        complete[kind] += left in correct and right in correct
    return {
        "cases": len(expected),
        "accuracy": len(correct) / len(expected),
        "macro_f1": sum(per_label_f1.values()) / len(per_label_f1),
        "per_label_f1": per_label_f1,
        "both_correct_by_pair_type": {
            kind: {"correct": complete[kind], "total": total, "rate": complete[kind] / total}
            for kind, total in totals.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("dataset", nargs="?", type=Path)
    inputs.add_argument("--scene", choices=scene_names())
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--case", help="Print the verdict and evidence for one case")
    modes.add_argument("--inputs", choices=("text", "structured"), help="Export model inputs as JSONL")
    modes.add_argument("--predictions", type=Path, help="Score JSONL predictions against the manual labels")
    args = parser.parse_args()

    dataset_path = args.dataset or scene_paths(args.scene or "mail").samples
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    labels = Counter()
    pair_counts = Counter()
    pairs = []
    expected = {}
    mismatches = []
    selected = None
    for family in dataset["families"]:
        claim = family["claim"]
        baseline = family["baseline"]
        for case, environment in materialize(family):
            case_id = case["id"]
            if case_id in expected:
                raise ValueError(f"Duplicate case ID {case_id}")
            expected[case_id] = case["expected"]
            if "change" in case:
                pairs.append((baseline["id"], case_id))
                pair_type = "same_label" if case["expected"] == baseline["expected"] else "changed_label"
                pair_counts[pair_type] += 1
            if args.inputs:
                record = {"id": case_id, "input": model_input(claim, environment, args.inputs)}
                print(json.dumps(record, ensure_ascii=False))
                continue
            if args.predictions:
                continue

            result = verify(claim, environment["facts"])
            labels[result["verdict"]] += 1
            if result["verdict"] != case["expected"]:
                mismatches.append(case_id)
            if case_id == args.case:
                selected = {"id": case_id, "expected": case["expected"], **result}

    if args.predictions:
        result = score_predictions(expected, read_predictions(args.predictions), pairs)
        print(json.dumps(result, indent=2))
        return 0
    if args.inputs:
        return 0
    if args.case:
        if selected is None:
            parser.error(f"Unknown case {args.case!r}")
        print(json.dumps(selected, ensure_ascii=False, indent=2))
    else:
        summary = {
            "cases": len(expected),
            "families": len(dataset["families"]),
            "verdicts": dict(labels),
            "pairs": dict(pair_counts),
            "matched_expected": len(expected) - len(mismatches),
            "mismatches": mismatches,
        }
        print(json.dumps(summary, indent=2))
    return int(bool(mismatches))


if __name__ == "__main__":
    raise SystemExit(main())
