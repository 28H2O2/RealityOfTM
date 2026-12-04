"""按飞书归档快照核对规则的权限、关联文档和调用身份。"""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit


if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scenes.paths import scene_names, scene_paths
from scenes.snapshot import DEFAULT_SNAPSHOT, read_snapshot


STATUSES = ("ok", "不一致", "无 scope 可核")


def check_rules(scene, snapshot_path=DEFAULT_SNAPSHOT):
    snapshot = read_snapshot(snapshot_path)
    data = json.loads(scene_paths(scene).rules.read_text(encoding="utf-8"))
    scopes = {row["key"]: row for row in snapshot["rows"]}
    identity = next((kind for kind in ("应用", "用户") if kind + "身份" in data["identity"]), None)
    rows = []
    for rule in data["rules"]:
        scope = rule.get("scope")
        reference = rule.get("reference")
        url = data["refs"].get(reference)
        if reference and url is None:
            url = reference if reference.startswith(("https://", "/document/")) else data["ref_root"] + reference
        row = dict(id=rule.get("pin", rule.get("menu")), scope=scope, reference=url, identity=identity,
                   scope_exists=None, reference_matches=None, identity_supported=None,
                   status="无 scope 可核", issues=[])
        if scope:
            entry = scopes.get(scope)
            row["scope_exists"] = entry is not None
            if entry is None:
                row["issues"].append("快照中没有该 scope")
            else:
                if url:
                    row["reference_matches"] = urlsplit(url).path.rstrip("/") in {
                        path.rstrip("/") for _, path, _ in entry["docs"]}
                    if not row["reference_matches"]:
                        row["issues"].append("关联文档未列出该路径")
                else:
                    row["issues"].append("原规则未指定 API 或事件路径")
                if identity:
                    row["identity_supported"] = identity in entry["ids"]
                    if not row["identity_supported"]:
                        row["issues"].append(f"该 scope 不支持{identity}身份")
                else:
                    row["issues"].append("原规则未指定调用身份")
            row["status"] = "不一致" if row["issues"] else "ok"
        rows.append(row)
    counts = Counter(r["status"] for r in rows)
    return dict(scene=scene, snapshot_date=snapshot["date"], total=len(rows),
                counts={status: counts[status] for status in STATUSES}, rules=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", choices=scene_names(), default="mail")
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = check_rules(args.scene, args.snapshot)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    for row in result["rules"]:
        detail = " · ".join(filter(None, [row["scope"], *row["issues"]]))
        print(f"{row['id']}：{row['status']}" + (f" · {detail}" if detail else ""))
    summary = "，".join(f"{status} {count}" for status, count in result["counts"].items())
    print(f"{result['scene']} · 飞书快照 {result['snapshot_date']} · 共 {result['total']} 条：{summary}")


if __name__ == "__main__":
    main()
