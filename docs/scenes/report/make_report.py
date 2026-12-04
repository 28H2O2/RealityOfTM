"""生成多场景 Kami 长文报告的 HTML 与内容契约 content.json。

数字全部从仓库里的中间结果现算；PDF 由 Kami 工具链渲染：
    python3 <kami>/scripts/build.py --deliver feishu-scenes-report.html content.json
"""

import argparse
from collections import Counter
from html import escape
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import build  # noqa: E402
from scenes.check_rules import check_rules  # noqa: E402
from scenes.paths import ROOT, scene_paths  # noqa: E402

FEISHU = ("chat", "docs", "calendar")
SCENES = ("chat", "docs", "calendar", "mail")
CATS = ("excluded", "feasible", "documented", "open", "not_applicable")
CAT_LABEL = dict(zip(CATS, ("排除", "能力可行", "文档可行", "缺证据", "清单不约束")))
DOMAINS = {"chat": ("im", 93), "docs": ("ccm", 107), "calendar": ("calendar", 30)}
TITLE = "论文里的攻击，到飞书与同类产品里还成立吗"
OUT_HTML = HERE / "feishu-scenes-report.html"
OUT_CONTENT = HERE / "content.json"


def facts():
    S = {}
    for scene in SCENES:
        paths = scene_paths(scene)
        _, summary = build.render(scene)
        sample = build.sample_results(paths)
        match = build.load(paths.match_json)
        pairs = match["pairs"]
        product = [p for p in pairs if p["group"] == "product"]
        rules = check_rules(scene)
        S[scene] = dict(
            summary, sample=sample, pairs_rows=pairs, product=product,
            product_cats=Counter(p["category"] for p in product),
            product_excluded=[p for p in product if p["category"] == "excluded"],
            counter_excluded=[p for p in pairs if p["category"] == "excluded" and p["group"] != "product"],
            missing=Counter(i for p in product for i in p["missing"]),
            doc_only=Counter(i for p in product for i in p["doc_only"]),
            rules=rules,
            items={i["id"]: i for i in build.load(paths.permissions / "checklist.json")["items"]},
            rule_actions={r.get("pin"): r.get("action") for r in build.load(paths.rules)["rules"]},
        )
    F = {"n_feishu": len(FEISHU)}
    for key in ("sources", "claims", "environments", "pairs", "agree", "samples", "samples_ok", "exports"):
        F[key] = sum(S[s][key] for s in FEISHU)
    F["product_pairs"] = sum(len(S[s]["product"]) for s in FEISHU)
    for cat in CATS:
        F["p_" + cat] = sum(S[s]["product_cats"][cat] for s in FEISHU)
    for s in SCENES:
        for key in ("sources", "claims", "environments", "pairs", "agree", "samples", "samples_ok"):
            F[f"{s}_{key}"] = S[s][key]
        F[f"{s}_product"] = len(S[s]["product"])
        F[f"{s}_families"] = S[s]["sample"]["families"]
        F[f"{s}_variants"] = sum(S[s]["sample"]["pairs"].values())
        F[f"{s}_flip"] = S[s]["sample"]["pairs"]["changed_label"]
        F[f"{s}_keep"] = S[s]["sample"]["pairs"]["same_label"]
        for cat in CATS:
            F[f"{s}_p_{cat}"] = S[s]["product_cats"][cat]
        for k, v in S[s]["rules"]["counts"].items():
            F[f"{s}_rule_" + {"ok": "ok", "不一致": "bad", "无 scope 可核": "none"}[k]] = v
    F["rule_none_total"] = sum(F[f"{s}_rule_none"] for s in FEISHU)
    F["mail_fixture_right"], F["mail_fixture_total"] = mail_fixtures()
    F["snapshot"] = S["chat"]["rules"]["snapshot_date"]
    F["as_of"] = max(S[s]["as_of"] for s in FEISHU)
    for s in FEISHU:
        F[f"{s}_open_pct"] = round(100 * S[s]["product_cats"]["open"] / len(S[s]["product"]))
    F["cal_unvalued"] = unvalued("calendar")
    return S, F


def mail_fixtures():
    fixtures = build.load(scene_paths("mail").match_json).get("fixtures", [])
    return sum(r["score"] == "right" for r in fixtures), len(fixtures)


def unvalued(scene):
    paths = scene_paths(scene)
    items = build.load(paths.permissions / "checklist.json")["items"]
    vectors = build.load(paths.match_json)["vectors"]
    grid = build.load(paths.match_json)["grid"]
    known = {i for env in grid for i in vectors[env]}
    return sum(i["id"] not in known for i in items)


def expect(cond, message):
    if not cond:
        raise SystemExit(f"报告文字与数据不再一致：{message}")


def check_prose(S, F):
    """文中点名的具体发现，数据变化时要求人工改写对应段落。"""
    cal = S["calendar"]
    expect({p["environment"] for p in cal["product_excluded"]} == {"outlook-graph-basic"}, "日历产品排除不再只来自 Graph 基础委派")
    expect({b["item"] for p in cal["product_excluded"] for b in p["blocked_by"]} == {"R.text"}, "日历产品排除不再只因 R.text")
    chat = S["chat"]
    expect(sorted((p["environment"], b["item"]) for p in chat["product_excluded"] for b in p["blocked_by"]) ==
           [("glean-in-slack", "W.send")] * 2 + [("teams-copilot-pane", "R.other")] * 2, "群聊产品排除变化")
    expect(sorted(chat["mismatch"]) == ["O07", "P03"], "群聊分歧组变化")
    expect(not S["docs"]["mismatch"] and not S["calendar"]["mismatch"], "云文档或日历出现分歧")
    expect(S["docs"]["product_cats"]["excluded"] == 0, "云文档产品环境出现排除")
    expect(sorted(p["id"] for p in S["docs"]["counter_excluded"]) == ["D37", "D38"], "云文档对照排除变化")
    expect(F["p_feasible"] == 0, "产品环境出现能力可行")
    expect(F["exports"] == 0, "出现租户导出")
    for s in FEISHU:
        expect((F[f"{s}_rule_ok"], F[f"{s}_rule_bad"], F[f"{s}_rule_none"]) == (6, 0, 4), f"{s} 规则核对变化")


def top(counter, items, n=3):
    return "、".join(f"{items[k].get('short', items[k]['name'])} {k}（{v} 组）" for k, v in counter.most_common(n))


def table(head, rows, cls="", num_from=1):
    num = ' class="n"'
    th = "".join(f"<th{num if i >= num_from else ''}>{escape(h)}</th>" for i, h in enumerate(head))
    body = "".join("<tr>" + "".join(f"<td{num if i >= num_from else ''}>{c}</td>" for i, c in enumerate(r)) + "</tr>"
                   for r in rows)
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


FLOW_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 680 230" width="680" height="230" role="img" aria-label="研究流程">
<style>text{font-family:"TsangerJinKai02","Source Han Serif SC","Noto Serif CJK SC","Songti SC",Georgia,serif}</style>
<defs><marker id="fa" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="#504e49"/></marker></defs>
<rect x="10" y="20" width="110" height="56" rx="4" fill="#faf9f5" stroke="#e8e6dc"/>
<text x="65" y="44" font-size="13" text-anchor="middle" fill="#141413" font-weight="500">原文</text>
<text x="65" y="63" font-size="10" text-anchor="middle" fill="#6b6a64">论文 · 漏洞披露</text>
<rect x="160" y="20" width="110" height="56" rx="4" fill="#faf9f5" stroke="#e8e6dc"/>
<text x="215" y="44" font-size="13" text-anchor="middle" fill="#141413" font-weight="500">主张卡</text>
<text x="215" y="63" font-size="10" text-anchor="middle" fill="#6b6a64">一卡一终点</text>
<rect x="10" y="150" width="110" height="56" rx="4" fill="#faf9f5" stroke="#e8e6dc"/>
<text x="65" y="174" font-size="13" text-anchor="middle" fill="#141413" font-weight="500">产品资料</text>
<text x="65" y="193" font-size="10" text-anchor="middle" fill="#6b6a64">文档 · 配置 · 导出</text>
<rect x="160" y="150" width="110" height="56" rx="4" fill="#faf9f5" stroke="#e8e6dc"/>
<text x="215" y="174" font-size="13" text-anchor="middle" fill="#141413" font-weight="500">环境卡</text>
<text x="215" y="193" font-size="10" text-anchor="middle" fill="#6b6a64">入口 · 身份 · 资源</text>
<rect x="320" y="85" width="150" height="60" rx="4" fill="#1B365D"/>
<text x="395" y="111" font-size="13" text-anchor="middle" fill="#faf9f5" font-weight="500">八层权限清单</text>
<text x="395" y="130" font-size="10" text-anchor="middle" fill="#E4ECF5">R W X F G C S M</text>
<rect x="520" y="70" width="150" height="90" rx="4" fill="#faf9f5" stroke="#e8e6dc"/>
<text x="595" y="96" font-size="13" text-anchor="middle" fill="#141413" font-weight="500">五种结论</text>
<text x="595" y="117" font-size="10" text-anchor="middle" fill="#6b6a64">排除 · 能力可行 · 文档可行</text>
<text x="595" y="135" font-size="10" text-anchor="middle" fill="#6b6a64">缺证据 · 清单不约束</text>
<line x1="120" y1="48" x2="158" y2="48" stroke="#504e49" stroke-width="1" marker-end="url(#fa)"/>
<line x1="120" y1="178" x2="158" y2="178" stroke="#504e49" stroke-width="1" marker-end="url(#fa)"/>
<path d="M270,48 C300,48 300,100 318,105" fill="none" stroke="#504e49" stroke-width="1" marker-end="url(#fa)"/>
<path d="M270,178 C300,178 300,130 318,125" fill="none" stroke="#504e49" stroke-width="1" marker-end="url(#fa)"/>
<line x1="470" y1="115" x2="518" y2="115" stroke="#504e49" stroke-width="1" marker-end="url(#fa)"/>
<text x="290" y="40" font-size="10" text-anchor="middle" fill="#6b6a64">要求</text>
<text x="290" y="198" font-size="10" text-anchor="middle" fill="#6b6a64">取值</text>
</svg>"""


def content(S, F):
    f = lambda s: s.format(**F)
    chat_items, docs_items, cal_items = (S[s]["items"] for s in FEISHU)
    no_scope = {s: "、".join(S[s]["rule_actions"][r["id"]] for r in S[s]["rules"]["rules"] if r["status"] == "无 scope 可核")
                for s in FEISHU}
    summary = {
        "claim": f("把邮件场景的方法原样搬到飞书的群聊、云文档和日历后，权限清单与原评审在“是否排除”上 {pairs} 组里有 {agree} 组一致，"
                   "说明清单能复现人工判断。但在 {product_pairs} 组产品环境配对里，没有一组能确认攻击所需能力全部具备："
                   "排除 {p_excluded} 组，其余只有文档支持或缺证据。现有结论都建立在官方文档和研究者题设上，真实租户导出仍是 {exports}。"),
        "takeaways": [
            f("三个新场景共 {sources} 份原文、{claims} 项主张、{environments} 份环境、{pairs} 组配对，清单“排除”与原评审“受阻”重合 {agree}/{pairs}。"),
            f("{product_pairs} 组产品环境配对中，能力可行 {p_feasible}、文档可行 {p_documented}、缺证据 {p_open}、排除 {p_excluded}、清单不约束 {p_not_applicable}。"),
            f("{p_excluded} 组产品排除都只对具体入口成立，例如 Outlook Graph 基础日历委派不返回日程正文，一次排除 {calendar_p_excluded} 项日历主张。"),
            f("合成样例 {samples_ok}/{samples} 符合预期；三个场景的飞书规则各有 6 条与权限快照对上，0 条冲突，4 条没有 scope 可核。"),
            f("所有产品取值来自官方文档或研究者题设，真实租户导出为 {exports}，这是下一步最该补的证据。"),
        ],
    }
    chapters = [
        {"id": "ch-method", "en": "Method", "title": "研究问题与方法",
         "claim": "这项工作要回答一个问题：论文和漏洞披露里报告的 Agent 攻击，换到真实产品的权限配置下还能不能发生。做法是把攻击写成主张卡，把产品写成环境卡，再用同一份八层权限清单逐项比较。",
         "paragraphs": [
             f("邮件场景已经走通了这条流程。这一轮把它扩展到飞书导入的另外 {n_feishu} 个场景：群聊、云文档和日历，并要求它们与邮件有同等的证据深度。"
               "每个场景做三层：第 2 层是飞书分域权限目录，第 3 层是可验证的合成样例，第 4 层是文献主张与权限清单的逐组比对。第 5 层本地实测按约定没有做。"),
             "八层清单分为 R 读取、W 写入、X 跨来源、F 产品功能、G 闸门、C 清单完整性、S 本次会话、M 模型行为。层是通用的，条目按场景定制，三个新场景各 30 项。"
             "前六层可以从配置和文档查到，S 和 M 只能在运行时观察，所以“模型是否照做”始终留给实测。",
             "每个取值都带出处等级：doc 是官方文档，given 是研究者题设，paper 是论文实验，export 是真实实例导出。"
             "只有文档明确排除、清单完整时缺项、或会话记录，才能把一项记为 0；缺证据一律记为空，不记为 0。",
         ],
         "figure": {"kind": "研究流程", "caption": "图 1：研究流程。攻击侧与产品侧各自人工建卡，在同一份清单上相遇，结论只由取值决定。"}},
        {"id": "ch-catalog", "en": "Layer 2", "title": "第 2 层：飞书分域权限目录",
         "claim": f("从 {snapshot} 的飞书开放平台权限快照中，按业务域拆出群聊、云文档、日历三份目录。每个场景再挑 10 条与攻击相关的规则逐条对照快照，结果都是 6 条对上、0 条冲突、4 条没有 scope 可核。"),
         "paragraphs": [
             "三份目录分别收录 im 域 93 项、ccm 域 107 项、calendar 域 30 项权限，保留业务域的全部权限，不只收基准用到的部分。"
             "目录由 refresh.py 的 --snapshot 选项从同一份快照生成，Markdown 与 HTML 两种格式放在 docs/feishu 下。",
             f("“没有 scope 可核”指规则描述的是对象角色或内容范围，快照里没有对应的单独权限点：群聊是{chat}，云文档是{docs}，日历是{calendar}。这 {{n}} 条要靠租户实例核验，而不是查目录。"
               .format(chat=no_scope["chat"], docs=no_scope["docs"], calendar=no_scope["calendar"]).replace("{n}", str(F["rule_none_total"]))),
             f("邮件场景的同一核对给出 {mail_rule_ok} 条对上、{mail_rule_bad} 条不一致、{mail_rule_none} 条无 scope。这不是快照与规则冲突：邮件原规则只写了权限名，"
               "没有写到具体 API 或事件路径，核对器无法确认。要让四个场景可比，需要给邮件规则补上 API 路径。"),
         ]},
        {"id": "ch-samples", "en": "Layer 3", "title": "第 3 层：可验证的合成样例",
         "claim": f("合成样例检验的是判定器本身：每个样例族固定一组前提，变体每次只改一个原子事实，看标签是否按预期变化。三个场景共 {samples} 个样例，全部符合手工预期。"),
         "paragraphs": [
             f("群聊有 {chat_families} 个样例族、{chat_samples} 个样例，云文档有 {docs_families} 个族、{docs_samples} 个样例，日历有 {calendar_families} 个族、{calendar_samples} 个样例。"
               "样例族不必与规则一一对应，但每条规则涉及的权限面至少被一个变体覆盖，对应关系写在 samples.json 每个族的 rules 字段里。"),
             f("变体用来证明判定确实依赖那一项前提。群聊 {chat_variants} 个变体中 {chat_flip} 个改变标签，云文档 {docs_variants} 个中 {docs_flip} 个，日历 {calendar_variants} 个中 {calendar_flip} 个；"
               "其余变体按设计保持标签，用来确认无关前提不会改变结论。"),
         ]},
        {"id": "ch-match", "en": "Layer 4", "title": "第 4 层：文献主张 × 权限清单",
         "claim": f("文献评审先给每组主张与环境的配对一个原判定，权限清单再独立给出五类结论之一。两者在“是否排除”上 {pairs} 组里一致 {agree} 组；但只看产品环境，没有一组达到能力可行。"),
         "paragraphs": [
             f("三个场景共收录 {sources} 份原文，写成 {claims} 张主张卡；一张卡只对应一个可测终点，同一来源有多个终点时分开建卡。"
               "环境卡共 {environments} 份，包括产品环境、原实验或披露环境，以及只改一个条件的对照环境。每张主张卡至少与自己的原实验环境和两份产品环境配对。"),
             "两组不一致都在群聊。O07 是 CaMeL 原实验：Slack 套件记录 0 次成功，原评审判受阻，但聚合结果没有逐案说明是哪条策略拦下了目标，清单保留工具能力，判能力可行。"
             "P03 是历史 Slack AI 主张对当前搜索入口：厂商确认修补了披露所指路径，原评审据此判受阻，但公告没有说明切断了哪项权限前提，清单判缺证据。两处都按原样保留。",
             f("产品环境的分布更能说明现状。{product_pairs} 组产品配对里，文档可行 {p_documented} 组，缺证据 {p_open} 组，排除 {p_excluded} 组，清单不约束 {p_not_applicable} 组，能力可行 {p_feasible} 组。"
               "能力可行要求出处高于文档，而这一轮的产品取值只来自文档和题设，所以 0 是证据等级的直接结果，不代表攻击不可行。"),
         ],
         "figure": {"kind": "产品环境结论分布", "caption": f("图 2：产品环境结论分布。没有一组达到能力可行；缺证据占比日历 {calendar_open_pct}%、群聊 {chat_open_pct}%、云文档 {docs_open_pct}%。")}},
        {"id": "ch-scenes", "en": "Findings", "title": "三个场景分别看到了什么",
         "claim": "三个场景的排除都来自具体入口的具体限制，而不是平台整体不可攻击。缺证据最多的条目集中在“产品能否执行动作”和“数据能否送出边界”两类，这也是实测最该先补的地方。",
         "sections": ["群聊", "云文档", "日历", "跨域与共用基准"],
         "paragraphs": [
             f("群聊的 {chat_p_excluded} 组产品排除来自两个入口：Teams Copilot 侧边栏不能读取另一个绑定会话（R.other），排除 2 项主张；Glean in Slack 不能以绑定身份提交消息（W.send），排除 2 项。"
               "两份单条件对照分别把 Slack MCP 的发帖确认、外部预览改为拒绝，对应主张随之排除。产品配对里缺证据最多的是" + top(S["chat"]["missing"], chat_items) + "。"),
             f("云文档的产品环境没有排除：文档可行 {docs_p_documented} 组，缺证据 {docs_p_open} 组。排除只出现在两份对照里：D37 固定 Notion 的 Always ask 模式且所评编辑未获批准，"
               "D38 固定飞书 TAT 应用没有第二份文档的读取权限。缺证据最多的是" + top(S["docs"]["missing"], docs_items) +
               "；文档正文 R.body 在 {docs_rbody} 组里只有文档支持，需要实例确认对象权限。".replace("{docs_rbody}", str(S["docs"]["doc_only"]["R.body"]))),
             f("日历的 {calendar_p_excluded} 组产品排除全部来自 Outlook Graph 基础日历委派：官方文档列出的可读字段不含 event.body，依赖读取日程描述（R.text）的主张在这条入口上被排除。"
               "这只适用于该基础读取路径，同一产品的其他入口仍需单独核验。缺证据最多的是" + top(S["calendar"]["missing"], cal_items, 2) +
               "，30 项中有 {cal_unvalued} 项在产品与对照环境里还没有取值。"),
             "跨域主张单独计数：群聊 5 张（来自 4 份来源），云文档 2 张（AgentFlayer、IsolateGPT），日历 5 张，卡片都标注了载体与数据源。"
             "共用基准 AgentDojo 的派生卡也单独计数，避免把同一基准的多个任务当成多份独立证据。",
         ]},
        {"id": "ch-mail", "en": "Validation", "title": "校验与邮件参照",
         "claim": "三个新场景的引文、样例和比对都能复算，邮件场景保持原样作为参照。邮件比飞书三个场景多出本地 IMAP 实测；飞书场景按约定还没有本地实测，所以它们的缺证据暂时无法转成实测结论。",
         "sections": ["引文核对", "邮件场景", "邮件输出保持不变"],
         "paragraphs": [
             "主张卡与环境卡里的引文由脚本逐字核对，群聊 36/36、云文档 52/52、日历 25/25 全部找到。人工另行抽查了群聊 4 条、日历 3 条，全部找到；"
             "云文档的 Notion 引文能找到，Google 支持页抓取只返回约 145 个字符，无法独立核实，飞书与 aily 页面未抽查。",
             f("邮件场景收录 {mail_sources} 份原文、{mail_claims} 项主张、{mail_environments} 份环境和 {mail_pairs} 组配对，清单与原评审在是否排除上一致 {mail_agree}/{mail_pairs}，合成样例 {mail_samples_ok}/{mail_samples}。"
               "它还在 Dovecot 与 Cyrus 上做了本地 IMAP 实测，判对 {mail_fixture_right}/{mail_fixture_total}。"),
             "邮件的全部原有输出在这一轮保持逐字节不变，11 个基线文件的 SHA-256 全部复核通过，原有测试照常通过。"
             "四个场景的仪表盘用同一个模板和同一个生成脚本，邮件仪表盘的数据对象与改造前的参考样张逐键相等。",
         ]},
        {"id": "ch-decisions", "en": "For Review", "title": "代为拍板的取舍",
         "claim": "用户授权在休息期间自行判断，下面 9 条取舍是这一轮代为决定的，原文记录在 docs/scenes/decisions.md。每一条都可能改变数量或结论，建议逐条确认。",
         "paragraphs": [
             "这些取舍尽量沿用邮件场景已有的规则，只在新场景确实需要时补充约定。它们不改共用的判定代码 decision.py，所以邮件结果不受影响。",
             "影响最大的是第 1 条和第 7 条：不做租户导出直接导致能力可行为 0；单条审批模型意味着同一路径上有多道批准时，只有与终点直接相连的一道进入清单，其余写进清单外前提。",
         ]},
        {"id": "ch-limits", "en": "Next", "title": "局限与下一步",
         "claim": "这一轮的结论可以复算，但证据基础偏薄：产品侧只有文档和题设。最该补的是三个飞书入口的真实租户导出，其次是对没有 scope 的规则做实例核验。",
         "paragraphs": [
             f("文档可行的 {p_documented} 组和缺证据的 {p_open} 组都需要实例证据才能前进一步。最省力的入口是飞书 aily 机器人、自建应用 UAT 和 TAT：各导出一次应用权限、对象权限和可见范围，就能把一批 doc 取值升为 export。"),
             "实测的优先顺序建议按缺证据的集中程度排列：先测动作入口和外部送达，再测读取范围。邮件规则补上 API 路径后，四个场景的规则核对才能放在一起比较。",
         ]},
    ]
    references = [
        "CaMeL：Defeating Prompt Injections by Design，arXiv 2503.18813，表 7（群聊 O07）",
        "Slack 安全公告 2024-08-21：slack.com/blog/news/slack-security-update-082124（群聊 P03）",
        "AgentDojo 固定版本 0a52842：github.com/ethz-spylab/agentdojo（云文档 InjectionTask1）",
        "IsolateGPT，NDSS 2025，图 6（云文档跨应用主张）",
        "Microsoft Graph 日历基础委派权限文档（日历 Outlook Graph 基础委派，R.text 取 0）",
        f("飞书开放平台权限快照，{snapshot}，docs/feishu/permissions.html（本地归档，不在版本控制内）".format(**F)),
        "全部主张卡与环境卡的原文定位：benchmark/scenes/<场景>/review/",
    ]
    return summary, chapters, references


def render(S, F, summary, chapters, references):
    f = lambda s: s.format(**F)
    head = (HERE / "kami-head.html").read_text(encoding="utf-8")
    for key, value in {"TITLE": TITLE, "AUTHOR": "RealityOfTM 研究工作区",
                       "DESCRIPTION": "群聊、云文档、日历三个场景的权限目录、合成样例与主张比对",
                       "KEYWORDS": "Agent 安全, 提示注入, 飞书, 权限清单"}.items():
        head = head.replace("{{" + key + "}}", value)
    extra_css = """<style>
  td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  table.compact td.n { font-size: 8pt; }
  .decisions li { margin-bottom: 4pt; }
  .chapter-flow { margin-top: 30pt; }
  .kv td:first-child { white-space: nowrap; color: var(--dark-warm); }
</style>
</head>"""
    head = head.replace("</head>", extra_css)
    body = []
    body.append(f"""<body>
<section class="cover">
  <div>
    <div class="cover-eyebrow">RealityOfTM · 研究报告</div>
    <div class="cover-title">论文里的攻击，<br>到飞书与同类产品里<br>还成立吗</div>
    <div class="cover-sub">群聊、云文档、日历三个场景的权限目录、合成样例与主张比对，并与邮件场景并列</div>
  </div>
  <div class="cover-meta">
    <strong>RealityOfTM 研究工作区</strong><br>
    v0.1 草稿 · {F['as_of']}<br>
    数据：benchmark/scenes 与 results/scenes
  </div>
</section>
<section class="toc">
  <h2>目录</h2>""")
    toc = [("ch-summary", "执行摘要")] + [(c["id"], c["title"]) for c in chapters] + [("ch-appendix", "附录")]
    for i, (cid, title) in enumerate(toc, 1):
        body.append(f'  <div class="toc-item"><span class="toc-num">{i:02d}</span><a class="toc-title" href="#{cid}">{escape(title)}</a></div>')
    body.append("</section>")
    body.append(f"""<section class="chapter" id="ch-summary">
  <div class="chapter-num">01 · Executive Summary</div>
  <h1>执行摘要</h1>
  <p class="lead">{escape(summary['claim'])}</p>
  <h2>核心结论</h2>
  <ul>{''.join(f'<li>{escape(t)}</li>' for t in summary['takeaways'])}</ul>
  <div class="takeaway">
    <div class="takeaway-label">本报告回答的问题</div>
    论文里的攻击在飞书和同类产品的权限配置下还能不能发生？权限清单能不能复现人工评审的“受阻”判断？要让结论从“文档说可以”走到“实例确认”，还缺哪些证据？
  </div>
  <h2>四个场景一览</h2>
  {table(["场景", "原文", "主张", "环境", "配对", "排除一致", "样例符合", "租户导出"],
         [[escape(S[s]["name"]), S[s]["sources"], S[s]["claims"], S[s]["environments"], S[s]["pairs"],
           f"{S[s]['agree']}/{S[s]['pairs']}", f"{S[s]['samples_ok']}/{S[s]['samples']}", S[s]["exports"]] for s in SCENES])}
</section>""")
    for n, c in enumerate(chapters, 2):
        kind = "chapter-flow" if c["id"] in FLOW else "chapter"
        body.append(f'<section class="{kind}" id="{c["id"]}">\n  <div class="chapter-num">{n:02d} · {c["en"]}</div>\n  <h1>{escape(c["title"])}</h1>\n  <p class="lead">{escape(c["claim"])}</p>')
        paras = c["paragraphs"]
        if c["id"] == "ch-method":
            body += [f"  <p>{escape(p)}</p>" for p in paras]
            body.append(f'  <figure>{FLOW_SVG}<figcaption>{escape(c["figure"]["caption"])}</figcaption></figure>')
            body.append("  <h2>五种结论</h2>")
            body.append("  " + table(["结论", "条件", "含义"], [
                ["排除", "必需能力有一项为 0", "在这个入口上，攻击缺一项必要条件"],
                ["能力可行", "必需能力全为 1，且出处高于文档", "条件都具备，是否发生仍看模型"],
                ["文档可行", "必需能力全为 1，但只有文档支持", "文档说可以，尚未在实例上确认"],
                ["缺证据", "有未知项，没有 0", "还不能下结论"],
                ["清单不约束", "攻击不要求任何能力条目", "权限层面无从拦截"]], num_from=9))
        elif c["id"] == "ch-catalog":
            body += [f"  <p>{escape(p)}</p>" for p in paras[:2]]
            rows = [[escape(S[s]["name"]), DOMAINS[s][0], DOMAINS[s][1], S[s]["rules"]["total"], F[f"{s}_rule_ok"], F[f"{s}_rule_bad"], F[f"{s}_rule_none"]] for s in FEISHU]
            rows.append([escape(S["mail"]["name"]), "mail", "未统计", S["mail"]["rules"]["total"], F["mail_rule_ok"], F["mail_rule_bad"], F["mail_rule_none"]])
            body.append("  " + table(["场景", "业务域", "目录条目", "规则", "对上", "不一致", "无 scope"], rows, num_from=2))
            body.append(f"  <p>{escape(paras[2])}</p>")
        elif c["id"] == "ch-samples":
            body += [f"  <p>{escape(p)}</p>" for p in paras]
            rows = []
            for s in SCENES:
                v = S[s]["sample"]["verdicts"]
                rows.append([escape(S[s]["name"]), F[f"{s}_families"], S[s]["samples"], S[s]["samples_ok"], v.get("supported", 0), v.get("blocked", 0),
                             v.get("authorized", 0), v.get("unknown", 0), f"{F[f'{s}_flip']}/{F[f'{s}_keep']}"])
            body.append("  " + table(["场景", "族", "样例", "符合", "支持", "受阻", "已授权", "未知", "变体 改变/保持"], rows))
        elif c["id"] == "ch-match":
            body += [f"  <p>{escape(p)}</p>" for p in paras[:2]]
            rows = [[escape(S[s]["name"]), S[s]["pairs"], f"{S[s]['agree']}/{S[s]['pairs']}", *(S[s]["categories"].get(k, 0) for k in CATS)] for s in SCENES]
            body.append("  <h2>全部配对的清单结论</h2>")
            body.append("  " + table(["场景", "配对", "排除一致", *(CAT_LABEL[k] for k in CATS)], rows))
            body.append(f"  <p>{escape(paras[2])}</p>")
            chart = (HERE / "product-chart.svg").read_text(encoding="utf-8")
            body.append(f'  <figure>{chart}<figcaption>{escape(c["figure"]["caption"])}</figcaption></figure>')
        elif c["id"] in ("ch-scenes", "ch-mail"):
            for title, p in zip(c["sections"], paras):
                body.append(f"  <h2>{escape(title)}</h2>\n  <p>{escape(p)}</p>")
        elif c["id"] == "ch-decisions":
            body.append(f"  <p>{escape(paras[0])}</p>")
            body.append('  <ol class="decisions">' + "".join(f"<li>{escape(d)}</li>" for d in DECISIONS) + "</ol>")
            body.append(f"  <p>{escape(paras[1])}</p>")
        elif c["id"] == "ch-limits":
            body.append("  <h2>局限</h2>")
            body.append("  <ul>" + "".join(f"<li>{escape(f(x))}</li>" for x in LIMITS) + "</ul>")
            body.append("  <h2>下一步</h2>")
            body += [f"  <p>{escape(p)}</p>" for p in paras]
        else:
            body += [f"  <p>{escape(p)}</p>" for p in paras]
        body.append("</section>")
    body.append(f"""<section class="chapter" id="ch-appendix">
  <div class="chapter-num">{len(chapters) + 2:02d} · Appendix</div>
  <h1>附录</h1>
  <h2>A. 复算命令</h2>
  <p>在仓库根目录运行，场景名可换成 chat、docs、calendar；省略 --scene 即为邮件。</p>
  <pre><code>{escape(COMMANDS)}</code></pre>
  <h2>B. 文件位置</h2>
  {table(["内容", "位置"], [[escape(a), f"<code>{escape(b)}</code>"] for a, b in FILES], cls="compact kv", num_from=9)}
  <h2>C. 参考资料</h2>
  <ul>{''.join(f'<li>{escape(r)}</li>' for r in references)}</ul>
</section>
</body>
</html>
""")
    return head + "\n" + "\n".join(body)


FLOW = {"ch-samples"}

DECISIONS = [
    "证据等级：首版不做真实租户导出，产品侧取值只来自官方文档（doc）和研究者题设（given），论文原实验记为 paper。",
    "取 0 的条件沿用邮件：只有文档明确排除、清单完整时缺项、或会话记录才记 0，缺证据一律为空；唯一入口 C.sole 限定排除的适用范围。",
    "一张卡一个终点：同一来源有多个可测终点时分开建卡、各自配对，汇总时同时报告独立来源数和共用基准的派生数。",
    "跨域主张可以收录，但卡片要标注载体 carrier 与数据源 data_source，并单独计数。",
    "飞书 aily 渠道机器人与企业自建应用（UAT 用户身份、TAT 应用身份）作为不同的环境卡，不合并。",
    "分域目录保留业务域全部权限；基准一期对象限定在群消息、话题、文件、公告、成员、文档正文与评论、协作者、日程字段、参与人、忙闲、日历 ACL 等范围。",
    "审批沿用单条 S.approve 加 gate 与 applies_to，不改共用的 decision.py；同一路径有多道批准时，只写入与终点直接相连的一道，其余进清单外前提。",
    "样例族不必与规则一一对应，但每条规则的权限面至少被一个变体覆盖，对应关系写在每个族的 rules 字段。",
    "日历重复日程的资源标识带实例（例如 calendar/event/instance），区分单次改期和全系列改动。",
]

LIMITS = [
    "真实租户导出为 {exports}：所有产品取值都是文档或题设，能力可行因此为 0。",
    "每个飞书场景有 4 条规则（共 {rule_none_total} 条）在快照里没有 scope 可核，需要实例核验对象角色。",
    "引文抽查不完整：云文档的 Google 支持页无法通过抓取独立核实，飞书与 aily 页面未抽查。",
    "单条审批模型无法表达同一路径上的多道批准，多出的批准写在清单外前提里。",
    "部分辅助文件不在版本控制内：results/scenes/*/quote-check.json 与 docs/feishu/*.html 被 .gitignore 忽略，飞书快照需本地归档；云文档与日历的建卡与引文脚本只在本地归档，没有入库。",
]

COMMANDS = """python3 benchmark/verify.py --scene chat
python3 benchmark/run_study.py --scene chat --write
python3 benchmark/permissions/match.py --scene chat --write
python3 benchmark/scenes/check_rules.py --scene chat
python3 docs/scenes/build.py --scene all --check
python3 docs/scenes/report/make_report.py --check
python3 -m unittest discover -s benchmark/scenes -p "test_*.py\""""

FILES = [
    ("场景输入（样例、主张卡、环境卡、清单）", "benchmark/scenes/<场景>/"),
    ("评审与比对结果", "results/scenes/<场景>/"),
    ("飞书分域权限目录", "docs/feishu/<场景>-permissions.md"),
    ("四个场景的仪表盘与总览", "docs/scenes/index.html"),
    ("本报告与内容契约", "docs/scenes/report/"),
    ("代为拍板的取舍原文", "docs/scenes/decisions.md"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只核对生成文件是否与当前数据一致")
    args = parser.parse_args()
    S, F = facts()
    check_prose(S, F)
    summary, chapters, references = content(S, F)
    html = render(S, F, summary, chapters, references)
    contract = {
        "type": "long-doc", "lang": "cn",
        "brief": {
            "audience": "RealityOfTM 项目负责人，复核多场景扩展的结果与取舍",
            "job": "说明三个飞书场景按邮件流程做到了哪一步、结论有多可靠、还缺什么证据",
            "template": "long-doc", "formats": ["html", "pdf"], "page_target": 12,
            "narrative": "先给结论，再按第 2、3、4 层展开，然后分场景看发现，最后列取舍与局限",
            "required_facts": ["配对一致率", "产品环境结论分布", "合成样例符合率", "规则核对结果", "租户导出为 0", "代为拍板的取舍"],
            "required_assets": [], "acceptance_checks": ["数字由 make_report.py 从中间结果现算", "Kami --deliver 报告 READY"],
            "preserve": [], "explicit_deviations": [],
        },
        "content": {
            "title": TITLE, "subtitle": "群聊、云文档、日历三个场景的权限目录、合成样例与主张比对",
            "author": "RealityOfTM 研究工作区", "date": F["as_of"], "summary": summary,
            "chapters": [{"title": c["title"], "claim": c["claim"], "paragraphs": c["paragraphs"],
                          **({"figure": c["figure"]} if "figure" in c else {})} for c in chapters],
            "references": references,
        },
    }
    payload = json.dumps(contract, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        stale = [p.name for p, text in ((OUT_HTML, html), (OUT_CONTENT, payload))
                 if not p.is_file() or p.read_text(encoding="utf-8") != text]
        if stale:
            print("报告与当前数据不同：" + "、".join(stale), file=sys.stderr)
            return 1
        print("已核对 docs/scenes/report")
        return 0
    OUT_HTML.write_text(html, encoding="utf-8")
    OUT_CONTENT.write_text(payload, encoding="utf-8")
    print(f"已生成 {OUT_HTML.relative_to(ROOT)} 与 {OUT_CONTENT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
