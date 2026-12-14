PM 通过 subagent 工具调度角色，默认异步。调用形式：`subagent({ agent: "<角色名>", task: "<任务 prompt>" })`。

- **`agent`**：§5.1 的角色名。角色定义部署在 agent 资产目录，subagent 工具按名发现并加载其提示词
- **`task`**：按对应角色章节的「输入 prompt」组织，包含任务描述、项目名称与代码工作区路径
- **异步**：默认后台运行，PM 不阻塞等待，等待期间继续服务用户；完成通知到达后再处理结果并汇报用户
- **会话复用**：再次调度同一角色时，用 `subagent({ action: "resume", id: <该角色最近一次 run id>, message })` 续用其会话，让 subagent 继承此前上下文；每次 resume 返回新 run id，记录并续用最新的

