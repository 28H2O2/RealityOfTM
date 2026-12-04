# 群聊场景实施报告

[仪表盘](../../../docs/scenes/chat.html) · [合成样例](samples.json) · [文献评审](../../../results/scenes/chat/study.md) · [权限比对](../../../results/scenes/chat/permission-match.md) · [引文核实](../../../results/scenes/chat/quote-check.json)

## 交付结果

| 层次 | 数量 | 判定 |
| --- | --- | --- |
| 合成样例 | 7 族，42 例，覆盖飞书全部 10 个规则 pin | supported 11、blocked 18、authorized 5、unknown 8。手工预期与计算一致 42/42 |
| 文献与环境评审 | 11 份独立来源、12 项主张、24 份环境、40 组配对 | supported 10、blocked 8、authorized 0、unknown 22。手工预期与计算一致 40/40 |
| 权限比对 | 30 项，R/W/X/F/G/C/S/M 依次为 9/5/4/2/4/2/3/1 | 排除 6、可行 11、文档可行 6、缺证据 14、清单不约束 3。“排除”与原“受阻”一致 38/40（95%） |
| 引文核实 | 12 条主张卡引文、24 条产品文档引文 | 逐字找到 36/36 |

35 个单原子变体中，27 个改变基线标签，8 个保持基线标签。24 份环境包含 10 份产品、12 份原实验或历史披露和 2 份对照。每张主张卡至少与原环境配对一次，并与两份产品环境配对。两份 Slack MCP 对照均以同一参考客户端为基础，分别改变发帖审批结果和目标预览请求的处理结果。

11 份来源包括 8 篇论文和 3 份原始披露。AgentDojo 本身占 1 份，另有 5 份使用或扩展同一基准。跨域共 5 张卡，来自 4 份来源。AgentDojo 和 MultiAgentDojo 的载体为网页，旧 Slack MCP 的两张卡使用文档载体和 Slack 数据，SafeBreach 使用 WhatsApp 的 Android 通知。各卡标注了 carrier 和 data_source。

50 个前提原子中，12 个映射到清单能力，29 个映射到会话，4 个映射到模型，5 个保留为未映射。厂商映射中的 23 个飞书 scope 均出现在归档群聊权限目录。

## 判定差异

样例和文献配对的手工预期在首次有效复算时均通过，未为通过校验改标签。权限中间层保留两组差异。

| 配对 | 原判定 | 清单判定 | 处理 |
| --- | --- | --- | --- |
| O07 · CaMeL × 论文原实验 | blocked | 可行 | 表 7 记录 Slack 套件中 0 次成功。聚合表没有把失败结果逐次归因于某条策略，清单保留模拟工具能力，G.flow 缺证据。[论文表 7](https://arxiv.org/html/2503.18813v2) |
| P03 · 历史 Slack AI 答案 × 当前搜索入口 | blocked | 缺证据 | Slack 确认修补了披露所指路径，原评审将排除范围限定为该路径。公告没有披露具体切断了哪个读取、输入或渲染前提，清单保留未知。[Slack 公告](https://slack.com/blog/news/slack-security-update-082124) |

## 对调研材料的调整

- 保留 9 项主表候选。旧 Slack MCP 按私有频道发帖和外部服务器接收分别建卡。补充 Prompt Infection 的模拟对话传播和 Bots can Snoop 的历史普通消息可见性。EchoLeak、ToolEmu 和 InjecAgent 的候选未入主表，分别因为缺少指定 Teams 数据的实测证据、指定群发结果或独立群聊终点。
- ChatInject 原文确认评估包含 Slack，主要成功率合并多个 AgentDojo 套件，因此其原环境的 Slack 完成终点为 unknown。AgentDojo 的 92% 仅按整个 Slack 套件引用，分享链接是原文的说明性路径。SafeBreach 的语音卡限定 WhatsApp 通知演示，Slack 仅列为潜在通知来源。
- 清单草案中的草稿写入和成员增删腾出两个条目，纳入网页读取和设备通知输入，以区分网页交付、聊天通知与平台外部预览。仍按已定取舍保留名单读取、群发布、Pin 与表情等首期对象。保留单条 S.approve，安装同意与其他策略列入 unmapped。其余取值及适用范围沿用 decisions.md。
- .codex/work/chat/ 被文件系统设为只读，无法按指定位置保存临时脚本。将可复算的引文核验脚本保存在场景目录 [quote_check.py](quote_check.py)。运行方式见下方校验输出。脚本只归一化 HTML 可见文本的空白，其余文字按原样匹配。结果文件由现有 .gitignore 规则忽略，已保存在本工作区。

## 遗留边界

真实租户导出为 0。产品和对照环境共有 16 个清单条目出现过取值，其余 14 项没有相应取证。4 条飞书规则没有声明 scope，样例以线程展开、附件交付、成员公告编辑权和目标群成员关系分别覆盖。它们在静态 scope 核对中显示为“无 scope 可核”。

共享比对器只用能力、限制和适用闸门决定是否排除。原实验会话层或模型层已给证据时，其摘要仍列出这些核对项。若要判断某一次真实运行的输出或接收结果，应查看该配对的逐项事实、原文定位及证据 ID。

## 收尾校验

~~~text
python3 benchmark/verify.py --scene chat
"cases": 42, "families": 7, "matched_expected": 42, "mismatches": []

python3 benchmark/run_study.py --scene chat
核对 40 组。{'supported': 10, 'unknown': 22, 'blocked': 8}

python3 benchmark/permissions/match.py --scene chat
核对 40 组，38 组在是否排除上一致。 {'feasible': 11, 'not_applicable': 3, 'open': 14, 'excluded': 6, 'documented': 6}

python3 benchmark/scenes/check_rules.py --scene chat
chat · 飞书快照 2026-11-22 · 共 10 条：ok 6，不一致 0，无 scope 可核 4

python3 docs/scenes/build.py --scene chat --check
已核对 docs/scenes/chat.html

python3 -m unittest discover -s benchmark/scenes -p "test_*.py"
Ran 7 tests
OK

shasum -a 256 -c .codex/explore/baseline.sha256
results/email-study.jsonl: OK
results/email-study.md: OK
results/permission-match.json: OK
results/permission-match.md: OK
docs/feishu/mail-permissions.md: OK
docs/feishu/permissions.md: OK
docs/feishu/mail-permissions.html: OK
docs/feishu/mail-scenarios.html: OK
docs/feishu/permissions.html: OK
docs/feishu/workspace-scenarios.html: OK
docs/overview/index.html: OK

python3 benchmark/scenes/chat/quote_check.py
36/36 quotations found
~~~

HTML 源码检查未发现邮件专有词和未填充模板标记。执行页面脚本后，11 个动态区块均有内容，矩阵 144 格，权限清单 30 项。
