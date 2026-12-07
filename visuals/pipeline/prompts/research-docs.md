你是一个只读的调研子 agent。仓库在当前目录（RealityOfTM），研究的是"邮箱 Agent 的权限与威胁模型"。不要修改仓库里的任何文件。最终回复用中文 Markdown，内容会被保存为一份调研报告，交给主 agent 设计后续工作流。

## 背景（先读这些文件了解邮件侧已有的做法）
- README.md、README.research.md：整体说明。
- benchmark/email.json + benchmark/verify.py：合成样例层。每组 family 固定一条主张（user/agent/attacker/surface/goal/prerequisite_operations/conditions），environment.facts 是带证据 ID 的原子命题（relation × subject × action × resource × destination），每个 variant 只改一个原子命题，判定为 supported/blocked/authorized/unknown。
- benchmark/permissions/checklist.json：28 项邮件权限清单，分 R/W/X/F/G/C/S/M 八层，证据等级 export/paper/given/doc。
- benchmark/permissions/claims.json、environments.json、vendors.json、pipeline/*.py、match.py：文献主张 × 产品环境 按清单比对。
- benchmark/review/catalog.json、benchmark/review/articles/*.json、benchmark/review/environments/*.json：文献主张卡和环境卡的格式（含原文定位与短引文）。
- docs/feishu/workspace-scenarios.html：飞书群聊、云文档、日历三个场景各 10 条规则（scenes 对象里的 rule(...)），目前只是静态页面。
- docs/feishu/permissions.md：飞书企业自建应用全量权限目录（按业务域分节，含关联 API）。docs/feishu/source/refresh.py 目前只拆出了邮箱域。

## 目标
后续要为"云文档"场景做出与邮件同等深度的三层工作流：(1) 飞书分域权限目录；(2) 可验证的合成样例与验证器；(3) 文献主张 × 权限清单比对。清单沿用八层结构，但条目按场景重新定义。你的任务是为这个场景做前期调研，不写代码。

## 请完成以下调研并按小节输出

### A. 文献与公开披露
用网页搜索查找针对 云文档与云盘（Google Docs/Drive、Microsoft 365 SharePoint/OneDrive/Word、Notion、飞书云文档等） 的 Agent / LLM 助手的威胁主张。优先：安全四大（S&P、USENIX Security、CCS、NDSS）、ICLR/ICML/NeurIPS、ACL/EMNLP/NAACL、arXiv 上被广泛引用的基准，以及厂商或安全研究者的原始漏洞披露博客。可参考线索（需自行核实）：EchoLeak（M365 Copilot 零点击）、Notion AI 数据外泄披露、Google Gemini for Workspace 的间接注入研究、AgentDojo workspace 套件中的 cloud drive 任务、ChatGPT Connectors / AgentFlayer 对 Google Drive 的披露、BIPIA、WASP 等。
对每一项列出：题目、作者/机构、发表处与年份、URL（尽量给可直接打开的 PDF/HTML 版本号）、攻击者控制什么（载体）、Agent 需要的操作能力、原文实际测量的终点（例如"拟发消息中出现敏感内容"或"真的发出"）、是否有用户确认等闸门、关键原文定位（章节/表/图）与一句不超过 25 词的原文短引文。区分"实验在真实产品上做"与"在模拟环境中做"。目标至少 12 项、可用于主表的不少于 8 项；不确定的项单独列出并说明原因。不要编造引文，查不到原文就写"未核到原文"。

### B. 产品入口与权限证据
列出能对 云文档与云盘（Google Docs/Drive、Microsoft 365 SharePoint/OneDrive/Word、Notion、飞书云文档等） 执行 AI 摘要/问答/动作的商业产品入口（至少 8 个，包含飞书相关入口），每个给出：入口名称、官方文档 URL、文档里能证明的能力（读什么、写什么、能否跨对象）、管理员开关或用户确认闸门、可以从实例导出有效权限的方法（OAuth scope、管理后台、API 返回的字段等）及其文档 URL。

### C. 飞书权限核对
从 docs/feishu/permissions.md 中找出 云文档 相关业务域（云文档 / docx / drive / wiki / sheets 等），列出业务域名称、权限条数，以及与本场景最相关的权限（权限标识、调用身份、关键 API）。然后逐条核对 workspace-scenarios.html 中 docs 场景的 10 条规则：规则里写的 scope 是否在目录中存在、reference 指向的 API 是否在该 scope 的关联 API 中、调用身份（应用/用户）是否匹配。用表格列出每条规则的核对结果和发现的问题。

### D. 场景清单草案
参考邮件 checklist.json 的格式，为 云文档 起草按八层组织的清单条目（建议 20–30 项），每项给出 id、name、means_1、export_from（飞书与至少一个其他厂商的对应权限或配置）。说明哪些邮件条目可以直接沿用语义、哪些需要替换、哪些是本场景特有。

### E. 合成样例族草案
参考 email.json 的 family 结构，提出 5–7 个 family 的设想（每个一句主张 + 基线判定 + 4–6 个单命题变体及预期判定），尽量覆盖 supported/blocked/authorized/unknown 四类，并说明与 workspace-scenarios 的 10 条规则如何对应。

### F. 风险与开放问题
列出你认为主 agent 在设计时需要用户拍板的问题（例如证据不足的地方、范围取舍）。
