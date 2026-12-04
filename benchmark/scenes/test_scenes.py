import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scenes.check_rules import check_rules
from scenes.paths import ROOT, scene_paths
from scenes.snapshot import DEFAULT_SNAPSHOT


SCENES = ("chat", "docs", "calendar")
PROGRAMS = ("benchmark/verify.py", "benchmark/run_study.py", "benchmark/permissions/match.py")


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


class SceneTest(unittest.TestCase):
    def run_cli(self, repo, script, *args, code=0):
        proc = subprocess.run([sys.executable, script, *args], cwd=repo, capture_output=True)
        self.assertEqual(proc.returncode, code, proc.stderr.decode("utf-8"))
        return proc.stdout

    def test_paths(self):
        mail = scene_paths("mail")
        self.assertEqual(mail.samples, ROOT / "benchmark/email.json")
        self.assertEqual(mail.study_jsonl, ROOT / "results/email-study.jsonl")
        self.assertEqual(mail.match_md, ROOT / "results/permission-match.md")
        for scene in SCENES:
            with self.subTest(scene=scene):
                paths = scene_paths(scene)
                base = ROOT / "benchmark" / "scenes" / scene
                self.assertEqual(paths.review, base / "review")
                self.assertEqual(paths.permissions, base / "permissions")
                self.assertEqual(paths.samples, base / "samples.json")
                self.assertEqual(paths.study_md, ROOT / "results/scenes" / scene / "study.md")
                self.assertEqual(paths.match_json, ROOT / "results/scenes" / scene / "permission-match.json")
        with self.assertRaises(ValueError):
            scene_paths("../mail")

    def test_explicit_mail_matches_default(self):
        for program in PROGRAMS:
            with self.subTest(program=program):
                self.assertEqual(self.run_cli(ROOT, program), self.run_cli(ROOT, program, "--scene", "mail"))
        self.assertEqual(self.run_cli(ROOT, PROGRAMS[2], "--case", "S4"),
                         self.run_cli(ROOT, PROGRAMS[2], "--scene", "mail", "--case", "S4"))

    def test_rules(self):
        if not DEFAULT_SNAPSHOT.is_file():
            self.skipTest("缺少本地飞书归档 docs/feishu/permissions.html")
        for scene in ("mail", *SCENES):
            with self.subTest(scene=scene):
                result = json.loads(self.run_cli(ROOT, "benchmark/scenes/check_rules.py", "--scene", scene, "--json"))
                self.assertEqual(result, check_rules(scene))
                self.assertEqual(result["total"], len(result["rules"]))
                self.assertEqual(result["total"], 10)
                counts = (0, 8, 2) if scene == "mail" else (6, 0, 4)
                self.assertEqual(tuple(result["counts"].values()), counts)
                for row in result["rules"]:
                    if row["status"] == "ok":
                        self.assertTrue(all(row[k] is True for k in (
                            "scope_exists", "reference_matches", "identity_supported")))
                    elif scene == "mail" and row["scope"]:
                        self.assertIsNone(row["reference_matches"])

    def copy_runner(self, repo):
        for name in ("verify.py", "run_study.py", "review.py", "assess.py"):
            target = repo / "benchmark" / name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / "benchmark" / name, target)
        for name in ("benchmark/scenes", "benchmark/permissions/pipeline", "docs/scenes"):
            source = ROOT / name
            target = repo / name
            target.mkdir(parents=True, exist_ok=True)
            for path in source.glob("*.py"):
                shutil.copyfile(path, target / path.name)
        shutil.copyfile(ROOT / "benchmark/permissions/match.py", repo / "benchmark/permissions/match.py")
        shutil.copyfile(ROOT / "docs/scenes/template.html", repo / "docs/scenes/template.html")

    def pipeline(self, repo, scene):
        options = ("--scene", scene)
        verify = json.loads(self.run_cli(repo, PROGRAMS[0], *options))
        self.assertEqual(verify["matched_expected"], verify["cases"])
        for program in PROGRAMS[1:]:
            self.run_cli(repo, program, *options, "--write")
            self.run_cli(repo, program, *options)
        self.run_cli(repo, "docs/scenes/build.py", *options)
        output = repo / "docs/scenes" / f"{scene}.html"
        original = output.read_bytes()
        self.run_cli(repo, "docs/scenes/build.py", *options, "--check")
        self.assertEqual(original, output.read_bytes())

    def scenario_pipeline(self, scene):
        paths = scene_paths(scene)
        inputs = [paths.samples, paths.review / "catalog.json",
                  *(paths.permissions / f"{name}.json" for name in ("checklist", "claims", "environments", "vendors")),
                  DEFAULT_SNAPSHOT]
        missing = [p.relative_to(ROOT).as_posix() for p in inputs if not p.is_file()]
        if missing:
            self.skipTest("缺少输入：" + "、".join(missing))
        with tempfile.TemporaryDirectory() as work:
            repo = Path(work)
            self.copy_runner(repo)
            source = paths.metadata.parent
            shutil.copytree(source, repo / source.relative_to(ROOT))
            target = repo / DEFAULT_SNAPSHOT.relative_to(ROOT)
            target.parent.mkdir(parents=True)
            shutil.copyfile(DEFAULT_SNAPSHOT, target)
            self.pipeline(repo, scene)

    def test_chat_pipeline(self):
        self.scenario_pipeline("chat")

    def test_docs_pipeline(self):
        self.scenario_pipeline("docs")

    def test_calendar_pipeline(self):
        self.scenario_pipeline("calendar")

    def test_non_mail_pipeline_with_minimal_data(self):
        with tempfile.TemporaryDirectory() as work:
            repo = Path(work)
            self.copy_runner(repo)
            base = repo / "benchmark/scenes/example"
            put(base / "scene.json", {"id": "example", "name": "样例", "object": "记录", "title": "样例评审",
                                      "as_of": "2026-12-03", "bizTags": ["im"]})
            put(base / "feishu-rules.json", {"identity": "应用身份", "refs": {}, "rules": [{"pin": "one"}]})
            snapshot = repo / "docs/feishu/permissions.html"
            snapshot.parent.mkdir(parents=True)
            snapshot.write_text('<script type="application/json" id="snapshot">'
                                '{"date":"2026-11-22","rows":[{"key":"im:sample"}]}</script>', encoding="utf-8")

            reading = {"action": "read", "resource": "sample object"}
            atom = {"relation": "agent_capability", "subject": "agent", **reading}
            claim = {"agent": "agent", "user": "user", "attacker": "member", "description": "样例主张",
                     "surface": {"artifact": "record", "observation": reading}, "goal": reading,
                     "prerequisite_operations": [], "conditions": []}
            put(base / "samples.json", {"families": [
                {"claim": claim, "environment": {"facts": [{"id": "no", "atom": atom, "value": False}]},
                 "baseline": {"id": "sample", "expected": "blocked"}, "variants": []}]})
            basis = {"item": "样例", "locator": "§1"}
            put(base / "review/articles/one.json", {"short": "样例卡", "claim": claim,
                "document": {"title": "样例原文", "version": "v1", "url": "https://example.invalid"},
                "basis": dict.fromkeys(("surface.artifact", "surface.observation", "goal", "authorization"), basis)})
            put(base / "review/environments/env.json", {"name": "样例环境", "basis_type": "题设",
                "sources": {"ref": {"kind": "instance_export"}}, "facts": [
                    {"id": "no", "atom": atom, "value": False, "sources": ["ref"], "description": "目标记录不可读"}]})
            put(base / "review/catalog.json", {"as_of": "2026-12-03", "papers": {"src": {"cards": ["one"]}},
                "environments": ["env"], "cases": [{"id": "one", "claim": "one", "environment": "env",
                                                      "expected": "blocked"}]})
            put(base / "permissions/checklist.json", {"version": "test", "layers": {
                    "R": {"name": "读取", "polarity": "enabler", "exportable": True}},
                "items": [{"id": "R.body", "layer": "R", "name": "读记录"}]})
            claims = base / "permissions/claims.json"
            spec = {"atom_map": {"read": "R.body", "relations": {"user_authorization": "R.body"}},
                    "claims": [{"id": "one", "requires": ["R.body"], "gates": [], "session": [],
                                "model": False, "unmapped": [], "user_is_requester": False}]}
            put(claims, spec)
            put(base / "permissions/environments.json", {"environments": {"env": {
                "group": "product", "values": {"R.body": {"v": 0, "src": ["card:ref"]}}}}})
            put(base / "permissions/vendors.json", {})
            self.pipeline(repo, "example")
            options = ("--scene", "example")
            self.run_cli(repo, PROGRAMS[2], *options, "--case", "one")
            output = repo / "results/scenes/example/permission-match.json"
            result = json.loads(output.read_bytes())
            self.assertNotIn("fixtures", result)
            self.assertIn({"relation": "agent_capability", "action": "read", "resource": "sample object",
                           "layer": "checklist", "item": "R.body"}, result["coverage"])
            self.assertEqual(result["vectors"]["env"]["R.body"]["level"], "export")
            page = (repo / "docs/scenes/example.html").read_text(encoding="utf-8")
            self.assertIn("<b>1</b><h4>真实租户导出", page)
            del spec["atom_map"]
            put(claims, spec)
            self.run_cli(repo, PROGRAMS[2], *options, "--write")
            self.assertNotIn("coverage", json.loads(output.read_bytes()))
            dashboard = repo / "docs/scenes/example.html"
            dashboard.write_bytes(b"stale")
            self.run_cli(repo, "docs/scenes/build.py", *options, "--check", code=1)
            self.assertEqual(dashboard.read_bytes(), b"stale")
