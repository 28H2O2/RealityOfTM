"""读取飞书权限目录 HTML 中的归档快照。"""

import json
import re

from .paths import ROOT


DEFAULT_SNAPSHOT = ROOT / "docs" / "feishu" / "permissions.html"


def read_snapshot(path=DEFAULT_SNAPSHOT):
    source = path.read_text(encoding="utf-8")
    match = re.search(r'<script type="application/json" id="snapshot">(.*?)</script>', source, re.S)
    if match is None:
        raise ValueError(f"{path} 未内嵌权限快照")
    snapshot = json.loads(match[1])
    rows = snapshot["rows"]
    if not rows or len({row["key"] for row in rows}) != len(rows):
        raise ValueError(f"{path} 的权限快照为空或有重复标识")
    return snapshot
