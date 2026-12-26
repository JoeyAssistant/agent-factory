# feature

FEATURE.yaml 的 schema / state / workflow 见 PM system prompt（部署于 `.claude/agents/agent-pm.md`）——它是这三项的**唯一真源**。
本文件不重复维护它们：重复会导致提示词与 CLI 文档不一致，而不一致没人发现。

CLI 侧约定：

- 状态文件：`.features/<NNN>-<slug>/FEATURE.yaml`（单条）+ `.features/index.yaml`（索引行）
- 子命令与参数见 `agent-factory feature <cmd> --help`
- E2E 由 tester 按 spec 直接执行，UT 由 developer 执行。qa-static、qa-ut、qa-e2e、test-writer 均已下线。
- 场景登记在 FEATURE.yaml `spec`（每条 `{id, name, module}`），通过 `feature set <id> spec --file` 整列表写入；正文写入 `specs/<id>/spec.md`，章节按 `spec-template.md`。进入 approved 前 FEATURE.yaml `spec` 与 `specs/*/spec.md` 须一一对应，不校验章节结构
- tester 在各 `spec.md` 第 3 章回填验收结果，不生成报告；规则见 tester 提示词 §7

## 退出码

0 成功 / 1 校验失败 / 2 资源不存在 / 3 状态机违规 / 4 参数错误
