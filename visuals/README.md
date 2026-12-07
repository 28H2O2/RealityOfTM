# 可视化

这里放给人看的 HTML 页面。页面由脚本从仓库数据生成，数字和提示词不手填。

| 页面 | 内容 | 生成 |
| --- | --- | --- |
| [pipeline.html](pipeline.html) | 流水线说明：6 步主线加 4 个辅助步骤，每步一个细节页，AI 参与的步骤附实际提示词 | `python3 visuals/pipeline/build.py` |

`--check` 只核对已生成的页面是否与当前数据一致，不写文件。生成和核对都需要本地的飞书权限快照 `docs/feishu/permissions.html`，与 `docs/scenes/build.py` 相同。

`pipeline/prompts/` 存档了构建群聊、云文档、日历三个场景时交给 Codex 子 agent 的 7 份原始提示词。`--read-new` 用的 3 段提示词不另存，构建时从 `benchmark/source_reader.py` 现取。

其他已有页面仍在原位置：[多场景总览](../docs/scenes/index.html)、[四个场景仪表盘](../docs/scenes/)、[长文报告](../docs/scenes/report/feishu-scenes-report.pdf)、[邮件交互总览](../docs/overview/index.html)。
