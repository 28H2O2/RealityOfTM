"""从归档场景页面提取规则数据。"""

import argparse
import ast
import json
from pathlib import Path
import re
import sys


if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scenes.paths import ROOT, scene_paths


TOKEN = re.compile(r"""\s*(?:(//[^\n]*|/\*[\s\S]*?\*/)|('(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*")|([A-Za-z_$][\w$]*|\d+|[{}\[\]():+,;]))""")
RULE_FIELDS = ("pin", "from", "to", "action", "question", "actor", "method", "baseline",
               "limited", "check", "boundary", "reference", "scope")
FEISHU = ROOT / "docs" / "feishu"


class Literal:
    def __init__(self, source, names):
        self.source = source
        self.names = names
        self.pos = 0
        self.advance()

    def advance(self):
        while True:
            match = TOKEN.match(self.source, self.pos)
            if match is None:
                raise ValueError(f"意外的 JavaScript 内容：{self.source[self.pos:self.pos + 50]}")
            self.pos = match.end()
            comment, string, token = match.groups()
            if comment is None:
                self.token = string or token
                return

    def take(self, expected=None):
        token = self.token
        if expected is not None and token != expected:
            raise ValueError(f"预期 {expected}，实际为 {token}")
        self.advance()
        return token

    def sequence(self, close, read):
        values = []
        while self.token != close:
            values.append(read())
            if self.token == close:
                break
            self.take(",")
        self.take(close)
        return values

    def entry(self):
        key = self.take()
        self.take(":")
        return key, self.expression()

    def expression(self):
        token = self.take()
        if token == "{":
            value = dict(self.sequence("}", self.entry))
        elif token == "[":
            value = self.sequence("]", self.expression)
        elif token == "rule":
            self.take("(")
            fields = self.sequence(")", self.expression)
            if len(fields) not in (len(RULE_FIELDS) - 1, len(RULE_FIELDS)):
                raise ValueError("rule() 参数数目与归档格式不符")
            value = dict(zip(RULE_FIELDS, fields))
            value.setdefault("scope", "")
        elif token[0] in "'\"":
            value = ast.literal_eval(token)
        elif token.isdecimal():
            value = int(token)
        else:
            value = self.names[token]
        while self.token == "+":
            self.take("+")
            value += self.expression()
        return value


def constant(source, name, **names):
    match = re.search(rf"\bconst\s+{name}\s*=\s*", source)
    if not match:
        raise ValueError(f"缺少 JavaScript 常量 {name}")
    literal = Literal(source[match.end():], names)
    value = literal.expression()
    if literal.token != ";":
        raise ValueError(f"无法读完 JavaScript 常量 {name}")
    return value


def extract(as_of):
    workspace = FEISHU / "workspace-scenarios.html"
    source = workspace.read_text(encoding="utf-8")
    scenes = constant(source, "scenes")
    ref_root = constant(source, "refRoot")
    refs = constant(source, "refs", blockRoot=constant(source, "blockRoot"))
    mail = FEISHU / "mail-scenarios.html"
    source = mail.read_text(encoding="utf-8")
    tests = constant(source, "tests", msg=constant(source, "msg"))
    paths = {}
    for name, scene in scenes.items():
        paths[name] = dict(scene, ref_root=ref_root, refs=refs, as_of=as_of,
                           source={"path": workspace.relative_to(ROOT).as_posix(), "data": f"scenes.{name}"})
    paths["mail"] = dict(name="邮箱", identity="用户身份", rules=tests, refs={}, as_of=as_of,
                         source={"path": mail.relative_to(ROOT).as_posix(), "data": "tests",
                                 "note": "发信规则明示当前用户身份。原页按 scope 链接权限目录，未指定规则的 API 路径。"})
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", default="2026-12-03", help="归档整理日期")
    args = parser.parse_args()
    for name, data in extract(args.as_of).items():
        path = scene_paths(name).rules
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{path.relative_to(ROOT)}：{len(data['rules'])} 条")


if __name__ == "__main__":
    main()
