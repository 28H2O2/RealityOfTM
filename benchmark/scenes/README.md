# 多场景评审

邮件使用原目录和原命令。群聊（`chat`）、云文档（`docs`）和日历（`calendar`）分别使用 `benchmark/scenes/<场景>/` 下的输入。新增场景时，在此目录下添加含 `scene.json` 的子目录即可注册。

| 文件 | 格式 |
| --- | --- |
| `scene.json` | `id` 与目录名一致，另填 `name`（中文名）、`object`（对象名词）、`title`（仪表盘标题）、`as_of`（整理日期）、`bizTags`（飞书业务域数组）、`permissions_title`（分域权限目录标题）。 |
| `samples.json` | 与 [邮件合成样例](../email.json)同格式。每个变体只改变一个已声明的原子事实。 |
| `review/catalog.json` | 与 [邮件评审目录](../review/catalog.json)同格式。登记文献及主张 ID、环境 ID 和带四类预期判定的配对。 |
| `review/articles/<主张>.json` | 与 [邮件主张卡](../review/articles/bipia-email-qa.json)同格式。可填 `short`（主张简称）、`group`（来源组）。同一来源也可在目录的 `papers` 条目中填 `group`。 |
| `review/environments/<环境>.json` | 与 [邮件环境卡](../review/environments/gmail-native-current.json)同格式。可填 `short`（环境简称）。环境卡中的 `sources.*.kind` 可用 `instance_export` 标记归档的实例导出。 |
| `permissions/checklist.json` | 与 [邮件权限清单](../permissions/checklist.json)同格式。条目可填 `short`。条件审批使用 `S.approve`，唯一入口使用 `C.sole`，清单完整性使用 `C.complete`，模型是否照做使用 `M.comply`。 |
| `permissions/claims.json` | 与 [邮件条目映射](../permissions/claims.json)同格式。每条 `unmapped` 保留 `premise` 和 `reason`。可填顶层 `atom_map`。 |
| `permissions/environments.json` | 与 [邮件条目取值](../permissions/environments.json)同格式。环境组使用 `product`、`counterfactual` 或 `paper`。原实验可使用 `paper.construction` 和 `paper.overrides`，有直接向量时写入 `environments`。`fixtures` 可省略，有值时沿用本地夹具格式。 |
| `permissions/vendors.json` | 与 [邮件厂商映射](../permissions/vendors.json)同格式。当前比对使用环境取值，无厂商映射或夹具时文件可为 `{}`。 |
| `feishu-rules.json` | 群聊、云文档、日历已从归档页面提取。包含任务、身份、列结构、规则、API 路径映射、整理日期及来源。邮件规则位于 `mail-rules.json`。 |

`atom_map` 按动作映射到本场景清单条目。例如 `{"read": "R.body", "relations": {"attacker_control": "S.ingest", "environment_condition": {"allow_flow": "G.flow"}}}`。有匹配的 relation 规则时优先使用，可给某 relation 配置 `"*"` 作为默认动作。没匹配到的原子会标为未映射。省略整个字段时，报告省略原子覆盖小节。

`scene.json` 还可用 `claim_short`、`environment_short`、`item_short`、`layer_short` 覆盖显示名，用 `claim_groups`（组名到主张 ID 数组）、`environment_groups`（组名到 `{"ids": [...], "class": "p"}`，样式 `p` 为原实验、`c` 为对照）和 `matrix_order`（环境 ID 数组）指定显示顺序。未列出的条目仍从输入归组。邮件的显示配置位于 `mail.json`。

## 离线生成

在仓库根目录运行，下例使用 `chat`。

```bash
python3 benchmark/verify.py --scene chat
python3 benchmark/run_study.py --scene chat --write
python3 benchmark/permissions/match.py --scene chat --write
python3 benchmark/scenes/check_rules.py --scene chat
python3 docs/scenes/build.py --scene chat
python3 docs/scenes/build.py --scene chat --check
```

中间结果位于 `results/scenes/chat/`。打开 `docs/scenes/chat.html` 查看仪表盘。`build.py --scene all` 同时生成四个场景的总览页 `docs/scenes/index.html`。长文报告由 `docs/scenes/report/make_report.py` 从中间结果生成 HTML 与 Kami 内容契约，PDF 用 Kami 的 `--deliver` 渲染，`--check` 核对报告是否与当前数据一致。`build.py --scene all` 处理已有输入的场景，列出尚未填写的场景。输入齐备时，缺失的中间结果会报错。`match.py --case ID` 可打印单组判定。验证、评审、比对的邮件默认入口等同于 `--scene mail`。

规则核对与协作场景仪表盘读取工作区里的完整飞书快照 `docs/feishu/permissions.html`。快照及原始规则 HTML 沿用本地归档的忽略规则，新检出时需从工作区归档恢复。核对也可用 `--snapshot` 指定其他完整快照，`--json` 输出逐项检查值，`null` 表示缺少可核材料。已有规则 JSON 可直接使用，要重新提取时运行以下命令。

```bash
python3 benchmark/scenes/extract_rules.py
python3 docs/feishu/source/refresh.py --snapshot docs/feishu/permissions.html
```

快照日期为 2026-11-22。群聊取 `im`（93 项），云文档取 `ccm`（107 项），日历取 `calendar`（30 项）。飞书的权限关联目录列出文档和调用身份，租户的实际授权与对象角色需要实例证据。
