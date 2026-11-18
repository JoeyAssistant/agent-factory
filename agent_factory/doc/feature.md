# feature

FEATURE.yaml 的 schema / state / workflow 见 PM system prompt（部署于 `.claude/agents/agent-pm.md`）——它是这三项的**唯一真源**。
本文件不重复维护它们：重复会导致提示词与 CLI 文档不一致，而不一致没人发现。

CLI 侧约定：

- 状态文件：`.features/<NNN>-<slug>/FEATURE.yaml`（单条）+ `.features/index.yaml`（索引行）
- 子命令与参数见 `agent-factory feature <cmd> --help`
- subagent 调度记录的创建与补全见 `agent-factory feature run start --help` / `finish --help`；记录规则见 PM §3.1 / §5.2
- 规格编号与 E2E 引用格式见 PM §3.1 / §3.3；新写入使用 `{id, description}` 与 `spec_refs`，已有文本格式保持可读
- 报告依据摘要与 HTML 生成见 `agent-factory feature report basis --help` / `render --help`；报告内容与验收规则见 QA 提示词 §7

## 退出码

0 成功 / 1 校验失败 / 2 资源不存在 / 3 状态机违规 / 4 参数错误
