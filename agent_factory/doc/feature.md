# feature

FEATURE.yaml 的 schema / state / workflow 见 PM system prompt（部署于 `.claude/agents/agent-pm.md`）——它是这三项的**唯一真源**。
本文件不重复维护它们：重复会导致提示词与 CLI 文档不一致，而不一致没人发现。

CLI 侧约定：

- 状态文件：`.features/<NNN>-<slug>/FEATURE.yaml`（单条）+ `.features/index.yaml`（索引行）
- 子命令与参数见 `agent-factory feature <cmd> --help`
- subagent 调度记录的创建与补全见 `agent-factory feature run start --help` / `finish --help`；schema 见 PM §3.1，执行记录规则见 PM §5.3.3（developer）/ §5.4.4（tester）/ §5.9.3（test-writer）。历史 POC 调度记录仅兼容读取，不能新增。
- E2E 由 tester 直接执行，UT 由 developer 执行。qa-static、qa-ut、qa-e2e 均已下线，CLI 拒绝新增这些角色的子任务记录；历史 `child_runs` 仍可读取、展示和补全未知字段，已有结果与耗时不得覆盖。
- 新 Feature 的根 `specs.md` 只列场景汇总，每个场景规格写入 `specs/spec-00N/spec.md`，章节按 `spec-template.md`；进入 approved 前只检查 `specs/` 下至少有一个 `spec.md`，不校验章节结构。历史集中 `SPEC.md`、`FEATURE.yaml` spec 和 `case.md` 保持兼容，不用于新设计
- 报告依据摘要见 `agent-factory feature report basis --help`：新格式摘要根 `SPEC.md` 及全部场景 `spec.md`，不包含执行结果、证据与调度记录；历史 Feature 继续按原格式计算。Markdown 报告内容与验收规则见 tester 提示词 §7

## 退出码

0 成功 / 1 校验失败 / 2 资源不存在 / 3 状态机违规 / 4 参数错误
