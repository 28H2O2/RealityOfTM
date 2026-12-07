# RealityOfTM · 邮箱 Agent 的权限与威胁模型

给定文献中的一项邮件威胁主张和一个具体的产品入口，逐项回答三个问题：它需要什么能力？环境给出了哪些权限证据？哪条证据足以排除这条路径，哪些还要看实例或会话？

```mermaid
flowchart LR
    P["产品侧<br/>入口、文档、配置或有效权限"] --> V["环境取值<br/>0、1、未知 + 证据来源"]
    A["方法侧<br/>原文、控制范围、测量终点"] --> R["主张要求<br/>必要能力、闸门、组织限制"]
    C["共享的 28 项权限与上下文清单"] --> V
    C --> R
    V --> M["按同一条目逐项比对"]
    R --> M
    M --> O["权限结论、适用范围、待核证据"]
```

每一步的输入输出、子步骤和 AI 参与步骤的提示词见 [流水线逐步说明](visuals/pipeline.html)（克隆后在浏览器打开）。给人看的可视化页面放在 [visuals/](visuals/)。

## 从一个案例开始

使用 Python 3.10 或更新版本。在仓库根目录运行以下命令，离线即可查看同一项摘要主张的两组对照。

```bash
python3 benchmark/permissions/match.py --case S4
python3 benchmark/permissions/match.py --case S2
```

| 归档案例 | 方法需要 | 产品侧给出的证据 | 如何读结果 |
| --- | --- | --- | --- |
| S4 · 阿里邮箱内置总结 | 读正文、调用总结 | 文档说明管理员可以关总结。这个案例**设定**该用户已关闭，所以 `F.assist = 0`；读正文取值仍未知 | 一项必要条件已被否定，足以排除这个入口。该配置来自题设 |
| S2 · Gmail 内嵌 Gemini | 同上 | 文档支持两项能力，均记作 `1 / doc`；缺少指定账号和本次会话记录 | 权限层给出“文档可行”，原研究的威胁判定仍为“证据不足” |

原文终点是用户看到的摘要中出现虚假提示。权限比对能定位让该终点无法发生的条件。要确认效果确实发生，还需要对应会话的记录。案例输出同时显示权限结论和原研究判定，便于看清两者各自用了什么证据。

## 三段代码怎么读

| 环节 | 输入与产出 | 代码与数据 |
| --- | --- | --- |
| 产品侧 | 按产品入口、账号及资源读取已整理的证据，给每个已知条目标记取值、出处和证据等级。本地 IMAP 读写另有按目标文件夹 ACL 换算的路径 | [归一化逻辑](benchmark/permissions/pipeline/product.py) · [环境取值](benchmark/permissions/environments.json) · [厂商权限对照](benchmark/permissions/vendors.json) |
| 攻击方法侧 | 从文献卡保留攻击者控制范围、所需操作和原文终点。运行时载入已经复核的条目映射，区分必要能力、限制、会话和模型条件 | [主张卡目录](benchmark/review/catalog.json) · [主张映射](benchmark/permissions/claims.json) · [读取与前提分类](benchmark/permissions/pipeline/claims.py) |
| 中间层比对 | 两侧使用同一套条目 ID。检查必需能力、适用的组织限制和本次审批，输出决定性条目、未核条件及结论所覆盖的入口 | [清单定义](benchmark/permissions/checklist.json) · [比对规则](benchmark/permissions/pipeline/decision.py) · [命令行入口](benchmark/permissions/match.py) |

清单的 28 项包括操作能力、产品功能、闸门、清单完整性、会话事实和模型行为。环境未提供的值记为未知。产品文档、研究者题设、论文实验和实例导出分别标记为 `doc`、`given`、`paper`、`export`。厂商权限对照用于解释和整理资料；当前商业产品案例读取已标注的环境快照，真实租户授权仍待采集。

权限层有五种结果：排除、能力可行、文档可行、缺证据、清单不约束。排除范围取决于入口是否为唯一通道。能力可行时也要读输出里的待核项，例如本次确认结果、用户任务和模型行为。

## 复算和浏览

```bash
python3 benchmark/run_study.py
python3 benchmark/permissions/match.py
python3 -m unittest discover -s benchmark -p test_email_study.py
python3 -m unittest discover -s benchmark/permissions
```

前两条分别重算原始研究判定和权限比对，并与存档比较。当前有 25 项文献主张、31 份环境描述、55 组定向配对。两种方法对“是否排除”有 54 组一致。这个数衡量两种判定对这一问题的一致程度；两者共用研究材料。

逐组核查可读 [权限比对报告](results/permission-match.md)。克隆后在浏览器打开 [交互总览](docs/overview/index.html)，点击案例编号查看证据。输入变动时，先检查主张卡与环境卡，再依次用 `python3 benchmark/run_study.py --write`、`python3 benchmark/permissions/match.py --write` 和 `python3 docs/overview/build.py` 更新结果与页面。

## 邮件之外的三个场景

飞书导入的群聊（`chat`）、云文档（`docs`）和日历（`calendar`）按同一条流程各做了三层：飞书分域权限目录、可复核的合成样例、文献主张与权限清单的逐组比对。邮件的命令和输出保持不变，其余场景在命令后加 `--scene`。

```bash
python3 benchmark/verify.py --scene chat
python3 benchmark/run_study.py --scene chat
python3 benchmark/permissions/match.py --scene chat
python3 benchmark/scenes/check_rules.py --scene chat
python3 docs/scenes/build.py --scene all --check
python3 docs/scenes/report/make_report.py --check
python3 -m unittest discover -s benchmark/scenes -p "test_*.py"
```

三个场景合计 31 份原文、36 项主张、73 份环境、128 组配对，清单“排除”与原评审“受阻”重合 126 组；产品环境的取值目前只来自文档和题设，真实租户导出为 0。在浏览器打开 [多场景总览](docs/scenes/index.html)，可进入四个场景的仪表盘；[长文报告](docs/scenes/report/feishu-scenes-report.pdf) 汇总方法、结果、取舍与局限。输入格式与新增场景的方法见 [多场景评审说明](benchmark/scenes/README.md)。

报告 PDF 由 [Kami](https://kami.tw93.fun/index-zh.html) 长文模板渲染：`make_report.py` 从中间结果现算数字并写出 HTML 与 `content.json`，再用 Kami 的 `scripts/build.py --deliver feishu-scenes-report.html content.json` 生成 PDF。
