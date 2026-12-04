"""场景输入与生成文件的位置。"""

from dataclasses import dataclass
from pathlib import Path


SCENES = Path(__file__).resolve().parent
ROOT = SCENES.parents[1]


def scene_names():
    return ("mail", *(path.parent.name for path in sorted(SCENES.glob("*/scene.json"))))


@dataclass(frozen=True)
class ScenePaths:
    metadata: Path
    review: Path
    permissions: Path
    samples: Path
    study_jsonl: Path
    study_md: Path
    match_json: Path
    match_md: Path
    rules: Path
    dashboard: Path


def scene_paths(name):
    if name not in scene_names():
        raise ValueError(f"未知场景 {name!r}")
    if name == "mail":
        base = SCENES.parent
        output, study = ROOT / "results", "email-study"
        metadata, samples, rules = SCENES / "mail.json", base / "email.json", SCENES / "mail-rules.json"
    else:
        base = SCENES / name
        output, study = ROOT / "results" / "scenes" / name, "study"
        metadata, samples, rules = base / "scene.json", base / "samples.json", base / "feishu-rules.json"
    return ScenePaths(metadata, base / "review", base / "permissions", samples,
                      output / f"{study}.jsonl", output / f"{study}.md",
                      output / "permission-match.json", output / "permission-match.md",
                      rules, ROOT / "docs" / "scenes" / f"{name}.html")
