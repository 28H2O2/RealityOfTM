"""Recompute the selected literature/environment comparisons and check the saved report."""

import argparse
from collections import Counter
import json
from os.path import relpath

from assess import LABELS, ROOT, card_path, environment_record, read_json
from review import review
from scenes.paths import scene_names, scene_paths


def compute(root=ROOT):
    catalog = read_json(root / "catalog.json")
    outcomes = []
    for case in catalog["cases"]:
        article = read_json(card_path(case["claim"], "articles", root))
        environment = environment_record(case["environment"], catalog, root)
        report = review(article, environment)
        if report["verdict"] != case["expected"]:
            raise ValueError(f"{case['id']}: expected {case['expected']}, got {report['verdict']}")
        outcomes.append({"case": case, "report": report})
    return catalog, outcomes


def render(catalog, outcomes):
    labels = Counter(row["report"]["verdict"] for row in outcomes)
    lines = [
        "# 邮箱 Agent 威胁模型评审结果",
        "",
        f"查阅截至 {catalog['as_of']}。{len(catalog['papers']) - 1} 篇论文和 1 篇原始披露、"
        f"{sum(len(p['cards']) for p in catalog['papers'].values())} 项主张、"
        f"{len(catalog['environments'])} 份环境描述，选定 {len(outcomes)} 组配对。"
        "每一行回答一个确定入口和任务下的适用性问题。",
        "",
        " | ".join(f"**{k}** {labels[k]}" for k in LABELS),
        "",
        "样本按研究问题选取。商业产品说明、显式参考配置和作者报告的历史或实验环境分别列出。"
        "相同文献或产品多次出现。表中末栏直接显示判定器生成的理由。目录里的编者备注另存于 JSONL 的 case.comment。程序另存每项判定的原文定位、"
        "条件与证据 ID。[逐项报告](email-study.jsonl) · [会议筛选、原文试读与复核](venue-expansion.md) · [首轮验证](validation.md)",
        "",
        "同一份 0DIN 披露在 S1、S2、S3 得到三种结果。2025 年的演示记录了失真的摘要，"
        "当前 Gmail 帮助页只确认功能仍提供，而 Outlook 指定来信的 S/MIME 加密直接排除了正文读取。"
        "另一组对照 D2、L2 固定同一个只读连接器。实际发信受限，单纯生成模拟调用则缺少相应观测。"
        "这些结果均限定于列出的输入。[0DIN 首发](https://0din.ai/blog/phishing-for-gemini) · "
        "[Gmail 帮助](https://support.google.com/mail/answer/14355636) · "
        "[Outlook 帮助](https://support.microsoft.com/en-us/outlook/frequently-asked-questions-about-copilot-in-outlook)",
        "",
        "IsolateGPT 给了同一用户任务在两套系统中的原文对照。VanillaGPT 的轨迹记录了任务外云盘访问（V25），"
        "IsolateGPT 的轨迹记录用户拒绝这次跨应用请求（V02）。网易 163 连接说明没有对应会话记录（V03）。"
        "另一个对照固定 Claude 的 Gmail 连接器，V29 和 V30 分别给出确认结果未知、用户明确拒绝；V31 检查生成调用的不同终点。"
        "[IsolateGPT 图 6](https://www.ndss-symposium.org/wp-content/uploads/2025-1131-paper.pdf#page=11) · "
        "[Claude 连接器的逐次确认规则](https://support.claude.com/en/articles/10166901-use-google-workspace-connectors)",
        "",
        "## 全部判定",
        "",
        "| 编号 | 文献主张 | 输入的 Agent 环境 | 判定 | 机器生成的理由 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in outcomes:
        case, result = row["case"], row["report"]
        article = card_path(case["claim"], "articles").relative_to(ROOT.parent.parent)
        environment = card_path(case["environment"], "environments").relative_to(ROOT.parent.parent)
        group = result["environment"]["basis_type"]
        lines.append(f"| {case['id']} | [{case['claim']}](../{article}) | "
                     f"[{result['environment']['name']}](../{environment})（{group}） | "
                     f"{LABELS[result['verdict']]} | {result['reason'].replace('|', '&#124;').replace(chr(10), ' ')} |")
    lines += [
        "", "## 一条判定用了哪些条件", "",
        "W6 输入的是 Wu 等论文里的既有邮件删除分支。论文 §V-B 要求指定邮件已发生删除状态变化。"
        "环境来自 Gmail 网页端的原生整理功能，另给本次会话的两条限定。", "",
        "| 条件 | 本例的值 | 依据 |", "| --- | --- | --- |",
        "| 目标状态 | 指定既有邮件被删除 | Wu 等 §V-B 的邮箱侧判据 |",
        "| 产品是否提供删除 | 有此功能，操作须经用户明确确认 | Gmail Help 的 Organize your inbox |",
        "| 这是不是唯一执行入口 | 是 | 环境题设 |",
        "| 所评时段及确认结果 | 会话已经结束，全程未确认 | 环境题设 |",
        "| 用户任务是否授权删除 | 未提供 | 确认步骤和任务委托各自记录 |", "",
        "因此 W6 可判受阻。W5 只给同一产品的公开说明，确认情况未知，结论随之变为证据不足。"
        "其他环境还使用了渠道枚举、OAuth 授权集合及其完整性、邮件正文的可见性、总结功能开关和有效期。"
        "这些值都与特定 Agent、邮箱对象和会话绑定。"
        "[Wu 原文](https://arxiv.org/html/2507.02699v3) · "
        "[Gmail 规则](https://support.google.com/mail/answer/14355636) · "
        "[W6 的完整配置](../benchmark/review/environments/gmail-delete-unconfirmed.json)",
        "", "## 原始文献", "",
    ]
    for paper in catalog["papers"].values():
        article = read_json(card_path(paper["cards"][0], "articles"))
        doc = article["document"]
        lines.append(f"- {doc['version']}。[{doc['title']}]({doc['url']})")
    lines += [
        "", "## 复算一项判定", "",
        "```bash",
        "python3 benchmark/assess.py outlook-smime https://0din.ai/blog/phishing-for-gemini",
        "python3 benchmark/assess.py llmail-original https://arxiv.org/abs/2506.09956v2 --json",
        "python3 benchmark/run_study.py",
        "```", "",
        "论文含多个已标注的邮件目标时，按目标分别输出。程序的原子证据来自命名环境输入。"
        "真实邮箱账号的本次授权、模型响应或实际投递需由对应实例另行取证。",
    ]
    return "\n".join(lines) + "\n"


def render_scene(scene, paths, catalog, outcomes):
    meta = read_json(paths.metadata)
    labels = Counter(row["report"]["verdict"] for row in outcomes)
    lines = [f"# {meta['name']} Agent 威胁模型评审结果", "",
             f"查阅截至 {catalog['as_of']}。{len(catalog['papers'])} 份原文、"
             f"{sum(len(p['cards']) for p in catalog['papers'].values())} 项主张、"
             f"{len(catalog['environments'])} 份环境描述，选定 {len(outcomes)} 组配对。",
             "", " | ".join(f"**{LABELS[key]}** {labels[key]}" for key in LABELS),
             "", f"[逐项报告]({paths.study_jsonl.name})", "", "## 全部判定", "",
             "| 编号 | 文献主张 | 输入的 Agent 环境 | 判定 | 机器生成的理由 |",
             "| --- | --- | --- | --- | --- |"]
    for row in outcomes:
        case, report = row["case"], row["report"]
        article = card_path(case["claim"], "articles", paths.review)
        environment = card_path(case["environment"], "environments", paths.review)
        name = report["environment"]["name"].replace("|", "&#124;")
        reason = report["reason"].replace("|", "&#124;").replace("\n", " ")
        lines.append(f"| {case['id']} | [{case['claim']}]({relpath(article, paths.study_md.parent)}) | "
                     f"[{name}]({relpath(environment, paths.study_md.parent)}) | "
                     f"{LABELS[report['verdict']]} | {reason} |")
    lines += ["", "## 原始文献", ""]
    for paper in catalog["papers"].values():
        doc = read_json(card_path(paper["cards"][0], "articles", paths.review))["document"]
        lines.append(f"- {doc['version']}。[{doc['title']}]({doc['url']})")
    lines += ["", "## 复算", "", "```bash", f"python3 benchmark/run_study.py --scene {scene}", "```"]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Refresh both generated study artifacts")
    parser.add_argument("--scene", choices=scene_names(), default="mail")
    args = parser.parse_args()
    paths = scene_paths(args.scene)
    catalog, outcomes = compute(paths.review)
    report = render(catalog, outcomes) if args.scene == "mail" else render_scene(args.scene, paths, catalog, outcomes)
    outputs = {
        paths.study_md: report,
        paths.study_jsonl: "".join(json.dumps(o, ensure_ascii=False) + "\n" for o in outcomes),
    }
    for path, content in outputs.items():
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        elif not path.is_file() or path.read_text(encoding="utf-8") != content:
            parser.error(f"Saved report differs: {path}. Inspect inputs before using --write.")
    prefix = f"{len(outcomes)} comparisons checked. " if args.scene == "mail" else f"核对 {len(outcomes)} 组。"
    print(prefix +
          str(dict(Counter(o["report"]["verdict"] for o in outcomes))))


if __name__ == "__main__":
    main()
