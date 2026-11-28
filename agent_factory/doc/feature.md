# feature

FEATURE.yaml 的 schema / state / workflow 见 PM system prompt（部署于 `.claude/agents/agent-pm.md`）——它是这三项的**唯一真源**。
本文件不重复维护它们：重复会导致提示词与 CLI 文档不一致，而不一致没人发现。

CLI 侧约定：

- 状态文件：`.features/<NNN>-<slug>/FEATURE.yaml`（单条）+ `.features/index.yaml`（索引行）
- 子命令与参数见 `agent-factory feature <cmd> --help`
- subagent 调度记录的创建与补全见 `agent-factory feature run start --help` / `finish --help`；schema 见 PM §3.1，执行记录规则见 PM §5.3.3（developer）/ §5.4.4（QA）/ §5.6.4（POC）
- QA 仅调度 qa-static，E2E 由 QA 自己执行，UT 由 developer 执行。静态子任务记录由 QA 返回，PM 使用 `run finish --child-runs-file <JSON 文件>` 写入父执行记录的 `child_runs`；查看时单独展示，不与父 QA 耗时重复累计。文件为 JSON 列表；重复回包保留已知结果与耗时，未知耗时可补齐，重试使用新的子任务编号；已下线角色的历史记录保留可读，不接受新增记录
- 新 Feature 的 `SPEC.md` 只列场景汇总，每个场景规格与验收设计写入 `specs/<SPEC 编号>/spec.md`；进入 approved 前检查汇总链接、编号、名称与文件对应，以及各场景五章结构。历史集中 `SPEC.md`、`FEATURE.yaml` spec 和 `case.md` 保持兼容，不用于新设计
- 报告依据摘要见 `agent-factory feature report basis --help`：新格式摘要根 `SPEC.md` 及全部场景 `spec.md`，不包含执行结果、证据与调度记录；历史 Feature 继续按原格式计算。Markdown 报告内容与验收规则见 QA 提示词 §7

## 退出码

0 成功 / 1 校验失败 / 2 资源不存在 / 3 状态机违规 / 4 参数错误
