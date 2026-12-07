你是实现子 agent，在当前仓库（RealityOfTM）里搭建"多场景"的通用基础设施。另有三个只读调研 agent 正在后台运行，不要动 `.codex/` 目录里除你自己写的文件以外的任何东西。完成后用中文写一份简短报告作为最终回复：改了哪些文件、怎么运行、校验结果（附实际输出的关键行）、遗留问题。

## 背景
仓库研究邮箱 Agent 的权限与威胁模型，已有三层邮件工作流，请先读懂：
1. 合成样例层：`benchmark/email.json` + `benchmark/verify.py`（verify.py 已经接受数据文件路径参数）。
2. 文献主张 × 环境评审：`benchmark/review/{catalog.json,articles/*.json,environments/*.json}`，`benchmark/review.py`、`benchmark/assess.py`、`benchmark/run_study.py` → `results/email-study.{jsonl,md}`。
3. 权限清单比对：`benchmark/permissions/{checklist,claims,environments,vendors}.json`、`pipeline/*.py`、`match.py` → `results/permission-match.{json,md}`。
4. 飞书权限目录：`docs/feishu/source/refresh.py` 生成 `docs/feishu/{permissions,mail-permissions}.{md,html}`；HTML 里内嵌了完整快照 JSON（见 `docs/feishu/source/catalog.template` 的 `{{SNAPSHOT}}`）。
5. 飞书三个协作场景（群聊 chat、云文档 docs、日历 calendar）各 10 条规则目前只写在 `docs/feishu/workspace-scenarios.html` 的 JS `scenes` 对象里（该 HTML 被 gitignore）。
6. 用户想要的"每个场景一份类似的 HTML"参考样张：`.codex/explore/global-reference.html`（邮件场景的总览仪表盘，数据对象 `D` 和清单对象 `C` 内嵌在 `<script>` 里，含 9 个小节：研究方式图、28 项清单结构、输入来源、55 组结论条形图、主张×产品环境热力矩阵、条目使用覆盖、证据来源等级、还差什么、全部条目表）。

接下来会有三个并行 agent 分别为 chat/docs/calendar 填数据。你的任务是把代码和目录准备好，让它们只需往各自目录里放 JSON 就能跑通全部流程并生成仪表盘。

## 硬性约束
- 邮件侧所有已有命令的行为和输出必须逐字节不变。基线校验和在 `.codex/explore/baseline.sha256`（用 `shasum -a 256 -c .codex/explore/baseline.sha256` 核对）。以下命令都必须仍然成功：
  `python3 benchmark/verify.py`、`python3 benchmark/run_study.py`、`python3 benchmark/permissions/match.py`、`python3 -m unittest discover -s benchmark -p test_email_study.py`、`python3 -m unittest discover -s benchmark/permissions`、`python3 docs/overview/build.py`（之后 git diff 为空）。
- 只用 Python 3.10 标准库。沿用仓库的代码风格（简洁、少注释、中文输出文案）。
- 不要联网，不要 git commit，不要删除或改写已有数据文件的内容。

## 要做的事
### A1. 场景配置与路径
新建 `benchmark/scenes/`：
- `benchmark/scenes/paths.py`：`scene_paths(name)` 返回该场景的所有路径。`mail` 指向现有位置（`benchmark/review`、`benchmark/permissions`、`benchmark/email.json`、`results/` 下的 email-study.* 与 permission-match.*）。其他场景 `X` 指向 `benchmark/scenes/X/review/`、`benchmark/scenes/X/permissions/`、`benchmark/scenes/X/samples.json`、`results/scenes/X/{study.jsonl,study.md,permission-match.json,permission-match.md}`。
- `benchmark/scenes/{chat,docs,calendar}/scene.json`：场景元数据（id、中文名、对象名词如"消息/文档/日程"、仪表盘标题如"论文里的群聊攻击，到真实产品里还成立吗？"、相关飞书业务域 bizTag 列表、as_of）。另建 `benchmark/scenes/mail.json`，存放邮件仪表盘需要但仓库里没有的展示信息（主张简称、来源分组、环境简称、环境分组等），内容从参考样张的 `D` 中照抄。
- `benchmark/scenes/README.md`：写明每个场景目录要放哪些文件、各文件格式（直接说"与邮件侧某文件同格式"并列出新增字段）、生成命令顺序。

### A2. 让三条流水线接受 `--scene`
- `benchmark/run_study.py --scene X [--write]`，默认 `mail`，行为完全不变。非 mail 场景用一个通用的 render（标题用 scene.json 的名字，列出计数、全部判定表、原始文献列表、复算命令），不要复用邮件专有的段落。需要的话给 `assess.py` 的 `card_path`/`environment_record` 等加可选根目录参数，邮件默认不变。
- `benchmark/permissions/match.py --scene X [--write] [--case ID]`，默认 `mail`。Data 按场景路径加载；场景没有 `fixtures` 时跳过本地 IMAP 部分；`claims.coverage` 里的 `classify` 是邮件专用的：非 mail 场景改为读取场景 `permissions/claims.json` 顶层可选字段 `atom_map`（形如 `{"read": "R.body", ...}` 和 relation 规则），缺失时跳过该小节。通用 render 的小节标题不要写死"55 组""25 项""IMAP"等邮件数字。
- `benchmark/verify.py` 已支持路径参数，加一个 `--scene X` 便捷参数（等价于传 `scene_paths(X)` 的 samples 路径），默认行为不变。

### A3. 飞书分域权限目录
改 `docs/feishu/source/refresh.py`：
- 新增 `--snapshot docs/feishu/permissions.html`：从已生成 HTML 内嵌的快照 JSON 读出 rows、date、hash，无需联网即可重建。
- 除原有两套外，按每个 `benchmark/scenes/*/scene.json` 的 bizTag 列表额外输出 `docs/feishu/{chat,docs,calendar}-permissions.{md,html}`（标题如"群聊与消息权限"）。先读 permissions.html 快照确认实际存在哪些 bizTag 及条数，把选择写进 scene.json。
- 用 `--snapshot` 重跑后，permissions.* 和 mail-permissions.* 必须与基线逐字节相同。

### A4. 场景规则数据化
写一个一次性脚本（放 `benchmark/scenes/extract_rules.py`，可复跑）从 `docs/feishu/workspace-scenarios.html` 提取三个场景的 `scenes` 数据（task、identity、columns、10 条 rule 全部字段、refs 映射），写入 `benchmark/scenes/X/feishu-rules.json`（加 as_of 和来源说明）。另写 `benchmark/scenes/check_rules.py --scene X`：对每条规则核对 (a) `scope` 字段（若有）是否存在于飞书快照；(b) `reference` 指向的 API 路径是否出现在该 scope 的关联文档中；(c) 调用身份（scene.identity 中的"应用身份/用户身份"）是否在该 scope 支持的身份里。输出每条结果（ok / 不一致 / 无 scope 可核）和汇总，支持 `--json`。对邮件也提供同样核对：邮件 10 条规则在 `docs/feishu/mail-scenarios.html` 的 `tests` 数组里（字段 scope），一并提取到 `benchmark/scenes/mail-rules.json`。核对结果如实输出，不要为了通过而修改规则。

### A5. 场景仪表盘生成器
新建 `docs/scenes/build.py` 和 `docs/scenes/template.html`：
- 模板从 `.codex/explore/global-reference.html` 改造：保留视觉设计和 9 个小节的结构、交互，把所有写死的数字和邮件专有文字（标题、副标题日期、指标、研究方式图 SVG 里的计数、小节标题中的数量、"还差什么"条目、页脚数据路径等）改成由生成器注入。D 和 C 对象由生成器计算后注入。
- `python3 docs/scenes/build.py --scene X|all [--check]` 写出 `docs/scenes/X.html`；`--check` 只比较不写。
- 数据计算只读取各场景的数据文件和 results 下的生成结果（run_study 与 match 的输出、verify 的结果、check_rules 的结果），不要手填数字。场景特有的展示信息（简称、分组）读 scene.json / mail.json 或卡片字段。
- "研究方式"下面三张核对卡：邮件为参考样张的三项；其他场景用 (1) 清单"排除"与原四类判定"受阻"的一致数 / 配对数，(2) 合成样例符合预期数 / 总数，(3) 飞书场景规则核对通过数 / 10。
- "还差什么"：通用地计算真实租户导出数、产品环境中从未取值的条目数 / 总条目数、清单外前提按 reason 分类计数；邮件额外的基线复现那一项只在 mail 出现（数据来源要能在仓库里找到，找不到就从 mail.json 读并在报告里说明）。
- 邮件一致性测试：写 `docs/scenes/test_build.py`（unittest），把参考样张中的 `D` 提取保存为 `docs/scenes/fixtures/mail-reference-D.json`，断言 `build.py` 为 mail 计算出的 D 与之逐键相等（若某键确实无法从仓库数据复现，在测试中列出并在报告中解释原因，不得悄悄删掉）。
- 页面在没有网络时也要能打开（不引外部脚本）。

### A6. 测试与收尾
- `benchmark/scenes/test_scenes.py`：覆盖 `scene_paths`、`--scene mail` 与默认行为一致、check_rules 能跑、对有数据的场景跑通 verify/run_study/match/build（数据缺失的场景 skip 并说明原因）。
- `.gitignore`：放行 `results/scenes/` 下生成的结果文件（保持其他忽略规则不变）。
- 最后执行：所有原有命令 + `shasum -a 256 -c .codex/explore/baseline.sha256` + 新测试 + `python3 docs/scenes/build.py --scene mail`，并用 `git status --short` 列出改动。
