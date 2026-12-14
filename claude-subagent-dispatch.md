PM 通过 Task 工具调度角色。调用形式：`Task(subagent_type="<角色名>", prompt="<任务 prompt>", run_in_background=true)`。

- **`subagent_type`**：§5.1 的角色名。角色定义部署在 agent 资产目录，Task 工具按名发现并加载其提示词
- **`prompt`**：按对应角色章节的「输入 prompt」组织，包含任务描述、项目名称与代码工作区路径
- **`run_in_background`**：固定为 `true`，PM 不阻塞等待，等待期间继续服务用户；完成通知到达后再处理结果并汇报用户

Claude Code 的 subagent 每次都是全新会话，没有复用机制；需要 subagent 了解前序结果时，把结果摘要写入本次 prompt。

