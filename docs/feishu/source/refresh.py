"""Refresh the public Feishu custom-app catalog with Python 3 (standard library)."""
import argparse
import datetime
import hashlib
import html
import json
import os
from pathlib import Path
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parents[1] / "benchmark"))

from scenes.paths import SCENES
from scenes.snapshot import read_snapshot

SOURCE = "https://open.feishu.cn/api/tools/scope/list?lang=zh-CN"
GUIDE = "https://open.feishu.cn/document/ukTMukTMukTM/uYTM5UjL2ETO14iNxkTN/scope-list"
LEVEL = {1: "普通", 2: "高级", 3: "等级 3"}
IDENTITY = {1: "用户", 2: "应用"}


def normalize(payload):
    data = payload["data"]
    if payload["code"] != 0 or not data["scopes"]:
        raise ValueError("飞书未返回权限目录")
    groups = {r["name"]: r["desc"] for r in data["bizInfos"]}
    rows = []
    for scope in data["scopes"]:
        apps = scope["supportAppTypes"]
        if "custom" not in apps:
            continue
        docs = []
        for d in scope["documentBasics"]:
            path = d["FullPath"]
            if not path.startswith("/document/"):
                raise ValueError(f"未知文档路径 {path}")
            docs.append([d["Name"], path, {1: "API", 2: "事件"}[d["Meta"]["Type"]]])
        rows.append(dict(key=scope["name"], group=groups.get(scope["bizTag"], scope["bizTag"] or "未标业务域"),
                         name=scope["desc"], detail=scope["detail"], level=LEVEL.get(scope["level"], str(scope["level"])),
                         ids=[IDENTITY[i] for i in sorted(scope["supportIdentityTypes"])],
                         apps=apps, tags=scope["tags"], docs=docs, biz=scope["bizTag"]))
    if not rows or len({r["key"] for r in rows}) != len(rows):
        raise ValueError("权限目录为空或有重复标识")
    return sorted(rows, key=lambda r: (r["group"], r["key"]))


def cell(s):
    return html.escape(s).replace("|", "&#124;").replace("\n", "<br>")


def markdown(title, rows, meta):
    lines = [f"# {title}", "", f"{meta['date']} · {len(rows):,} 项。筛选条件为 `supportAppTypes` 含 `custom`。保留官方历史与下线标记。此处记录公开目录，租户内的有效授权需查应用后台。", "",
             f"[飞书 API 权限列表]({GUIDE}) · [公开数据源]({SOURCE})", "",
             f"源响应 SHA-256：`{meta['hash']}`", ""]
    for group, entries in group_rows(rows).items():
        lines.extend([f"## {group}（{len(entries)}）", "", "| 权限标识 | 名称与说明 | 调用身份 | 等级 | 官方标记 | 关联 API / 事件 |",
                      "|---|---|---|---|---|---|"])
        for r in entries:
            links = "<br>".join(f"[{cell(kind)} · {cell(name)}](https://open.feishu.cn{path})" for name, path, kind in r["docs"])
            desc = cell(r["name"])
            if r["detail"] and r["detail"] != r["name"]:
                desc += "<br>" + cell(r["detail"])
            lines.append(f"| `{r['key']}` | {desc} | {'、'.join(r['ids'])} | {r['level']} | {', '.join(r['tags']) or '—'} | {links or '—'} |")
        lines.append("")
    return "\n".join(lines)


def group_rows(rows):
    groups = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r)
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--input", type=Path, help="已下载的官方 JSON")
    inputs.add_argument("--snapshot", type=Path, help="已生成的完整权限目录 HTML")
    parser.add_argument("--date", type=datetime.date.fromisoformat, help="源响应的抓取日期")
    args = parser.parse_args()
    if args.snapshot:
        if args.date:
            parser.error("--snapshot 使用归档日期")
        snapshot = read_snapshot(args.snapshot)
        if snapshot["stem"] != "permissions":
            parser.error("--snapshot 需要完整权限目录")
        rows = snapshot["rows"]
        meta = {key: snapshot[key] for key in ("date", "hash")}
    else:
        if args.input:
            raw = args.input.read_bytes()
        else:
            with urllib.request.urlopen(SOURCE, timeout=45) as res:
                raw = res.read()
        rows = normalize(json.loads(raw))
        meta = dict(date=str(args.date or datetime.date.today()), hash=hashlib.sha256(raw).hexdigest())
    mail = [r for r in rows if r["biz"] == "mail"]
    if not mail:
        raise ValueError("缺少邮箱业务域")
    catalogs = [("permissions", "企业自建应用权限", rows), ("mail-permissions", "邮箱权限", mail)]
    tags = {r["biz"] for r in rows}
    for path in sorted(SCENES.glob("*/scene.json")):
        scene = json.loads(path.read_text(encoding="utf-8"))
        chosen = set(scene["bizTags"])
        if not chosen or chosen - tags:
            raise ValueError(f"{path} 未指定有效业务域：{sorted(chosen - tags)}")
        catalogs.append((f"{path.parent.name}-permissions", scene["permissions_title"],
                         [r for r in rows if r["biz"] in chosen]))
    template = (ROOT / "source/catalog.template").read_text()
    with tempfile.TemporaryDirectory(dir=ROOT) as work:
        for stem, title, entries in catalogs:
            snapshot = dict(**meta, stem=stem, rows=entries)
            content = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
            page = template.replace("{{TITLE}}", title).replace("{{SOURCE}}", GUIDE).replace("{{SNAPSHOT}}", content)
            (Path(work) / (stem + ".html")).write_text(page)
            (Path(work) / (stem + ".md")).write_text(markdown(title, entries, meta))
        for path in Path(work).iterdir():
            os.replace(path, ROOT / path.name)
    print(f"{len(rows)} 项自建应用权限，{len(mail)} 项邮箱权限")
    if args.snapshot:
        print("，".join(f"{title} {len(entries)} 项" for _, title, entries in catalogs[2:]))


if __name__ == "__main__":
    main()
