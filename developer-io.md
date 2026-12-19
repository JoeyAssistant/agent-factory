# developer 输入与输出

## 1 输入

### 1.1 公共输入与路径约定

常规开发、tester 修复和 Lint 整改使用以下公共输入：

| 输入 | 内容 |
|---|---|
| `Task` | 工作模式、任务类型、编号与标题、本次指派范围 |
| `Project` | 项目名称、代码工作区绝对路径 |
| `Base Commit` | 本次任务起点的固定 Git commit，用于识别全部修改及比对存量告警；返修沿用原基线 |
| `Static Check` / `Ruff Config` | Feature 提供适用的检查命令和范围；使用 Ruff 时使用项目配置绝对路径。Lint 按 §1.4 提供 Ruff 配置 |
| `Feature Directory` / `Lint File` | Feature 提供主仓需求目录；Lint 提供主仓 LINT.yaml 文件，见 §1.4 |

```text
## Task
<常规开发或 tester 修复；feature 编号与标题；本次指派范围>

## Project
Name: <project-name>
Workspace: <代码工作区绝对路径>
Base Commit: <固定 commit SHA>
Static Check: <项目适用的命令与范围；使用 Ruff 时提供 Ruff Config 绝对路径>

## Feature Directory
<主仓路径>/.features/<NNN>-<name>/
```

路径约定：

- `Workspace` 是本次任务的代码工作区；Feature 和 Lint 均使用 PM 指定的 worktree。代码与设计文档使用该工作区中的文件，读写路径使用绝对路径，Git 命令使用 `git -C <Workspace>` 或先切换到该工作区。
- `Feature Directory` 是【PM】指定的主仓需求目录，Feature 的 worktree 位于其内的 `worktree/`（即 `Workspace`）。规格、报告与代码在同一目录下；从 `Feature Directory` 读 `specs/spec-00N/spec.md` 的场景目标和验收设计，【tester】报告及证据也以该目录为准，按 developer.md §1.2 只读使用。
- Lint 从 `Lint File` 读取 plan 和 scan_id，对应扫描位于该主仓任务目录同级的 `scans/<scan_id>/`；按 §1.4 使用。

### 1.2 常规开发输入

常规开发任务在公共输入之外明确以下内容：

- 本次实现的 spec 范围。
- 对应的 doc/ 契约文件与章节。
- 【PM】已经核实的实现文件与函数，如有则直接提供。

### 1.3 tester 修复输入

【tester】修复任务在公共输入之外明确以下内容：

- 本次修复的问题编号。
- 回填了验收结果的各 `specs/<id>/spec.md` 绝对路径。
- 已有的复现证据、定位结果与本地数据位置，如有则提供。

路径通过以下输入提供：

```text
## tester 验收结果
<主仓路径>/.features/<NNN>-<name>/specs/<id>/spec.md 第 3 章
```

### 1.4 Lint 整改输入

```text
## Task
Lint 整改：lint #<NNN>: <title>；按已确认的 plan 处理本分组。

## Project
Name: <project-name>
Workspace: <Lint worktree 绝对路径>
Base Commit: <本任务起点的固定 commit SHA>
Ruff Config: <项目 Ruff 配置绝对路径>

## Lint File
<主仓路径>/.lints/<任务目录>/LINT.yaml
```

`LINT.yaml` 只有 `id / title / scan_id / group / plan` 五个字段。从共享扫描确认本组目标；非 safe 分组按 plan 中的诊断编号确定范围。只读任务与扫描，不修改 plan 或索引。发现目标已失效、范围变化或修法不明确时，返回 PM 处理。

## 2 输出

主【developer】向【PM】返回 JSON，字段定义如下：

| 字段 | 含义 |
|---|---|
| `status` | `complete` 表示本次开发任务完成，`fail` 表示未完成；后续复核、验收和 PR 由【PM】推进 |
| `feature_number` / `lint_number` | 按任务类型返回对应编号，只填写其中一个 |
| `summary` | 完成时说明本次完成范围及联动影响（涉及前端时列出接口、字段与影响）；失败时说明已完成的进度及涉及文件 |
| `duration_s` | 本次执行实测总耗时，整数秒，不由模型估算；包含并行子任务等待，不累加并行子任务耗时 |
| `reason` | 失败原因及所需操作；完成时为 JSON `null` |
| `commit_sha` | 完成时必填的本次任务提交；每次任务一个 commit，失败时不返回此字段 |
| `static_check` | 完成时记录配置、范围、命令、实际退出码、结论与原始输出。没有适用检查时填写 `N/A` 和原因。失败时通过 reason 或 summary 说明 |
| `suggested_status` | 完成时固定为 JSON `null`，状态流转由【PM】处理；失败时不返回此字段 |

本次任务全部完成并有提交证据后，返回 `complete`。以下示例中的 `duration_s` 需替换为实测值：

```json
{
  "status": "complete",
  "feature_number": "<NNN>",
  "commit_sha": "<commit hash>",
  "suggested_status": null,
  "summary": "<本次完成范围及联动影响>",
  "static_check": "<静态检查结果>",
  "duration_s": 0,
  "reason": null
}
```

无法完成本次任务时，返回 `fail`：

```json
{
  "status": "fail",
  "feature_number": "<NNN>",
  "summary": "<已完成的进度及涉及文件>",
  "duration_s": 0,
  "reason": "<失败原因及所需操作>"
}
```

【PM】通过 `commit_sha` 查看 Git 提交，获取本次任务的文件清单与改动内容；未完成任务的进度及涉及文件通过 `summary` 返回。

Lint 结果复用上述格式，将 `feature_number` 替换为 `lint_number`；`complete` 表示整改与自检完成，不表示 PR 已合入或任务已 done。

并行子任务向主【developer】返回状态、改动文件、验证结果、实测耗时及阻塞信息；不要求 `commit_sha`。主【developer】负责汇总、验证与统一提交，再按上述 JSON 格式向【PM】交付。
