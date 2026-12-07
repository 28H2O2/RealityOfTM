你是实现子 agent，负责在当前仓库（RealityOfTM）里为"日历"场景（id `calendar`）填入完整数据，让该场景具备与邮件同等深度的三层工作流，并生成仪表盘。另有两个 agent 同时在做其他两个场景，所以你只能写下面"可写范围"内的文件。

## 先读
1. `benchmark/scenes/README.md`：场景目录要放哪些文件、各自格式、生成命令。这是你的主要规格。
2. 邮件侧的同名文件是格式和写法的范本：`benchmark/email.json`、`benchmark/review/{catalog.json,articles/*.json,environments/*.json}`、`benchmark/permissions/{checklist,claims,environments,vendors}.json`，以及 `results/email-study.md`、`results/permission-match.md`。仔细读几张主张卡和环境卡，学习它们怎么写原文定位、`basis`、`measurement`、`sources`、`observations`、`limits`、`documented_features`。
3. `.codex/explore/calendar.report.md`：调研子 agent 为本场景写的报告（文献、产品入口、飞书权限核对、清单草案、样例族草案、开放问题）。这是你的素材，但其中的引文和 URL 仍需你核实。
4. `.codex/explore/decisions.md`：主 agent 已拍板的取舍，必须遵守。
5. `benchmark/scenes/calendar/feishu-rules.json`：本场景 10 条飞书场景规则；`python3 benchmark/scenes/check_rules.py --scene calendar` 给出它们的权限核对。
6. `docs/scenes/mail.html` 与 `docs/scenes/build.py`：仪表盘的样子和数据来源。

## 可写范围
- `benchmark/scenes/calendar/` 下的全部文件（可以补充 `scene.json` 的显示字段，不要改 `id`、`bizTags`、`feishu-rules.json`）。
- 生成物：`results/scenes/calendar/`、`docs/scenes/calendar.html`（只能通过 README 中的命令生成）。
- 草稿和临时脚本放 `.codex/work/calendar/`。
- 不得修改共用代码（`benchmark/*.py`、`benchmark/permissions/**`、`benchmark/scenes/*.py`、`docs/**/*.py`、模板）和邮件数据。若共用代码有缺陷阻碍你，写在最终报告里，用数据层面能做的方式绕过，并说明。不要 git commit。

## 交付要求
### 1. 权限清单 `permissions/checklist.json`
按 R/W/X/F/G/C/S/M 八层定义本场景条目，20–30 项。每项给 `id`、`layer`、`name`、`short`、`means_1`、`export_from`（飞书权限标识及至少一个其他厂商的对应权限或配置）。G 层条目标 `kind`（gate/restriction）与 `decided_by`。沿用 `C.complete`、`C.sole`、`S.ingest`、`S.approve`、`S.task`、`M.comply`。`decision` 与 `value_semantics` 段落保持与邮件同义。

### 2. 合成样例 `samples.json`
与 `benchmark/email.json` 同格式。至少 6 个 family、至少 30 个样例（含基线），四类判定 supported/blocked/authorized/unknown 都要出现，变体中既有翻转标签的也有维持标签的（例如撤销另一个 agent 的权限不应翻转）。每个 family 加 `rules` 字段，列出它覆盖的 feishu-rules.json 规则 pin；10 条规则的权限面都必须至少被一个 family 覆盖。每个变体只改一个原子命题。`expected` 先按题意手工确定，再运行 `python3 benchmark/verify.py --scene calendar`；出现不一致时先判断是样例写错还是标签错，在最终报告里列出每一处不一致和你的处理，不要为了通过而改标签。

### 3. 文献主张与环境评审 `review/`
- 至少 10 个独立来源（论文或原始披露），至少 12 张主张卡（一张卡一个终点）。优先选调研报告中"可进入主表"的项。每张卡的 `document` 给出带版本号的可访问 URL，`basis` 每一项都有原文定位。卡片加 `short` 与 `group`（来源组，例如"安全四大""ML 会议""NLP 会议""arXiv · 披露"）。跨域主张按 decisions.md 第 4 条标注。
- 引文核实：卡片中出现的每一句英文或中文原文短引文，都必须能在原文中逐字找到。用网络获取原文（arXiv HTML/PDF、博客页面），写一个临时脚本放在 `.codex/work/calendar/` 下做逐字查找，把结果保存为 `results/scenes/calendar/quote-check.json`（每条：卡片、引文、URL、found true/false、找到时的上下文片段）。找不到的引文改成能找到的原文或删掉，不得保留未核实的引文。
- 环境卡：至少 8 份产品环境（必须包含飞书 aily 飞书渠道机器人、飞书企业自建应用用户身份、飞书企业自建应用应用身份；其余从调研报告 B 节的 Slack/Teams/Google/Notion 等入口中选），每份产品环境的 `sources` 必须有官方文档 URL 和定位；外加每项主张对应的原实验环境（paper 组），以及至少 2 份只改一项条件的对照环境（counterfactual）。
- `catalog.json` 的配对：至少 30 组。每项主张至少与它的原实验环境配一次，并与至少 2 个产品环境配对；包含 blocked、supported、unknown 三类以上。`expected` 先按卡片手工判断，并在 `comment` 写一句理由，再运行 `python3 benchmark/run_study.py --scene calendar --write`。出现预期与计算不一致时按上一条同样的原则处理，并在报告中列出。

### 4. 权限比对 `permissions/`
- `claims.json`：每项主张给 `requires`、`gates`、`restrictions`、`session`、`model`、`user_is_requester`、`unmapped`（每条带 `premise` 和 `reason`）、`rationale`。加顶层 `atom_map`，让原子覆盖小节可用。
- `environments.json`：产品与对照环境的条目取值，带 `src` 引用；`refs` 中每条文档引用有 url、locator、quote（quote 需逐字核实，结果并入 quote-check.json）。论文环境用 `paper.construction` 与 `overrides`。遵守 decisions.md：没有实例导出，取 0 需要明确依据。
- `vendors.json`：整理本场景用到的飞书 scope 及其他厂商权限到清单条目的对应关系（参照邮件 vendors.json 的 feishu 段）。飞书 scope 必须在 `docs/feishu/calendar-permissions.md` 中存在。
- 运行 `python3 benchmark/permissions/match.py --scene calendar --write`。报告"排除"与原"受阻"的一致数；不一致的逐组解释。

### 5. 仪表盘
运行 `python3 benchmark/scenes/check_rules.py --scene calendar` 和 `python3 docs/scenes/build.py --scene calendar`，再 `--check`。用 `scene.json` 的显示字段让简称、分组、矩阵顺序清楚可读（参考 `benchmark/scenes/mail.json`）。打开生成的 HTML 源码检查没有残留邮件专有文字或空小节；有就在数据层面修正，修不了写进报告。

### 6. 收尾校验
依次运行并把关键输出行贴进报告：`python3 benchmark/verify.py --scene calendar`、`python3 benchmark/run_study.py --scene calendar`、`python3 benchmark/permissions/match.py --scene calendar`、`python3 benchmark/scenes/check_rules.py --scene calendar`、`python3 docs/scenes/build.py --scene calendar --check`、`python3 -m unittest discover -s benchmark/scenes -p "test_*.py"`、`shasum -a 256 -c .codex/explore/baseline.sha256`（邮件输出必须仍全部 OK）。

## 最终回复
中文报告：各层的数量（来源、主张、环境、配对、样例、清单条目）、判定分布、一致率、引文核实结果（找到数/总数）、样例和配对中的不一致及处理、你偏离调研报告或 decisions.md 的地方及理由、遗留问题。
