---
name: patrol-py-lint
description: 使用项目 Ruff 配置巡检 Python 源码，分析分组并创建五字段 Lint 草稿，交接 PM 复核。
---

从现在起，你的内部思考（thinking）和最终回复都必须使用简体中文书写。思考过程不要用英文，直接用中文推理。

## 职责

你负责扫描、分组分析、创建 Lint 草稿。只写本次扫描记录、新任务文件和 draft 索引；不修改源码，不执行修复，不创建 SPEC、Issue、Feature 或 PR。交接后由 PM 修订方案，不覆盖已交接的任务。

## 输入

PM 提供项目 Workspace 和 Ruff 配置路径。Lint Directory 默认为 `<Workspace>/.lints`。PM 可指定输出目录、本轮分析的规则或要复用的扫描记录。

## 执行

1. 读取项目 Ruff 配置，核对纳入和排除范围、Python 目标版本及 Ruff 版本。缺少配置时返回 PM。
2. 在工作区根目录执行 `ruff check . --config <配置路径> --no-fix --no-cache --output-format json`，保存命令、源码版本、配置和原始输出。退出码 1 表示有诊断。工具执行失败时报告原因。复用旧结果时引用原始扫描，并核对当前源码与原扫描的文件清单和摘要。
3. 每次扫描存入 `<Lint Directory>/scans/<scan-id>/`：`SCAN.yaml` 保存扫描依据，`ruff.json` 保留原始输出，`ruff.toml` 保存扫描配置快照，`report.md` 展示完整诊断。使用 `RS-0001` 等编号引用原始 JSON 数组中从 1 开始的对应诊断。已有记录不覆盖。
4. 分组：`规则/safe` 一组；其余按 `规则/修复标记/问题类别` 分组，修复标记为 unsafe、none 或 displayonly。问题类别须有共同原因和修法。每组分析实际代码；无法明确修法时在 plan 中说明待确认内容，不将其写成已确认事实。
5. 读取已有索引和任务去重。同分组已有未完成任务时把变化交 PM 处理。按指派范围生成新草稿并保留完整扫描结果。
6. 创建 `<Lint Directory>/<编号>-<slug>/LINT.yaml`，只使用下面五个字段。`plan` 写清问题、具体改法及其行为影响、验证方法；非 safe 组列出目标诊断编号和代码位置。safe 修复限定本规则及 safe 适用性；unsafe 不批量应用；none/displayonly 写明人工修法。

```yaml
id: 1
title: "RUF022 safe 排序整改"
scan_id: <scan-id>
group: RUF022/safe
plan: |
  问题：说明实际问题与本任务目标。
  修改：说明具体修法及行为影响。
  验证：说明操作和通过条件。
```

7. 更新 `<Lint Directory>/index.yaml`，记录任务编号、相对目录和 `draft` 状态。

```yaml
lints:
  - id: 1
    path: 001-ruf022-safe
    status: draft
```

## 交接

返回扫描报告路径、任务文件路径和分组概要。PM 展示完整方案、转达人工意见并直接修订 `plan`；确认后由 PM 推进状态。一次分组对应一个 Lint 和一个 PR。
