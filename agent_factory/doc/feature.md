# feature

FEATURE.yaml 的 schema / state / workflow 见 PM system prompt（部署于 `.claude/agents/agent-pm.md`）——它是这三项的**唯一真源**。
本文件不重复维护它们：重复会导致提示词与 CLI 文档不一致，而不一致没人发现。

CLI 侧约定：

- 状态文件：`.features/<NNN>-<slug>/FEATURE.yaml`（单条）+ `.features/index.yaml`（索引行）
- 子命令与参数见 `agent-factory feature <cmd> --help`
- subagent 调度记录的创建与补全见 `agent-factory feature run start --help` / `finish --help`；schema 见 PM §3.1，执行记录规则见 PM §5.3.3（developer）/ §5.4.4（tester）/ §5.9.3（test-writer）。历史 POC 调度记录仅兼容读取，不能新增。
- E2E 由 tester 直接执行，UT 由 developer 执行。qa-static、qa-ut、qa-e2e 均已下线，CLI 拒绝新增这些角色的子任务记录；历史 `child_runs` 仍可读取、展示和补全未知字段，已有结果与耗时不得覆盖。
- 场景登记在 FEATURE.yaml `spec`（每条 `{id, name, module}`），通过 `feature set <id> spec --file` 整列表写入；正文写入 `specs/<id>/spec.md`，章节按 `spec-template.md`。进入 approved 前 FEATURE.yaml `spec` 与 `specs/*/spec.md` 须一一对应，不校验章节结构
- tester 在各 `spec.md` 第 3 章回填验收结果，不生成报告；规则见 tester 提示词 §7

## 退出码

0 成功 / 1 校验失败 / 2 资源不存在 / 3 状态机违规 / 4 参数错误
