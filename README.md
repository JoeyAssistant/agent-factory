# Agent Factory - PM-Driven Agent System

PM 驱动的 AI Agent 开发体系。PM 作为用户主入口，管理 feature 和 issue；Feature 进入规格设计前，由 PM 与用户在 `exploring` 阶段使用实际业务案例完成需求探索与端到端验证。PM 负责前端实现与默认 Issue 定位，按需调用 qa-diagnosis 做专项诊断或指定结论复核；developer 负责正式实现阶段的 backend、业务模块及其他非前端代码，tester 对完整交付做独立验收。生产取证统一由 PM 执行，subagent 使用 PM 提供的本地数据与证据。

## 架构

### 单项目模式

```
User ←→ PM (agent-pm.md, system prompt)
            ├── developer (subagent, .claude/agents/developer.md)       # 非前端实现与修复
            ├── tester (subagent, .claude/agents/tester.md)                     # 执行 feature E2E 验收
            ├── qa-diagnosis (subagent, .claude/agents/qa-diagnosis.md)  # 按需专项诊断或复核
            └── patrol-comments (subagent)                            # 代码注释巡检
```

### 多项目模式

```
User ←→ PM (agent-pm.md, system prompt)
            ├── .workspace/projects.md (项目注册表)
            ├── Project A (独立 git 仓) ──┐
            ├── Project B (独立 git 仓) ──┤── 共享 subagents
            └── ...                       │
            ├── developer (subagent)     ──┤
            ├── tester (subagent)               │
            ├── qa-diagnosis (subagent)     │
            └── patrol-comments (subagent) │
```

## 安装

一键部署到目标项目（自动完成 subagents 复制、设计参考资产、`.features/` `.issues/` 初始化、git init）：

```bash
script/init-project.sh <target-project-dir> [--prod <prod-root>] [--base-branch <ref>]
```

- `--prod <path>`：生成 `topology: split` 配置
- `--base-branch <ref>`：写入默认基线分支（如 `origin/dev`），顶层 feature 直接采用，不再询问

`agent-factory.yaml` **仅在缺失时生成，已存在则跳过**——重跑部署不会覆盖手写配置（`base_branch`、`prod.log`、`prod.data` 等）。检测到 `--prod` / `--base-branch` 与现有配置不一致时会告警，提示手工编辑。

### 1. 设置 PM 为 system prompt

`agent-pm.md` 与各角色文件是宿主中立的源文件，部署脚本按目标宿主渲染（`script/render-prompt.py <pi-agent|claude>`）后再落盘：正文的「agent 资产目录」「项目 Skill 目录」替换为实际路径，§5.2.1「调用方式」整节从 `<target>-subagent-dispatch.md` 填入；Pi 部署另把角色文件 `tools:` 行替换为 Pi 工具集。

将渲染后的 `agent-pm.md` 内容作为项目的 system prompt 使用：
- 通过 Claude Code 的 `--system-prompt` 参数
- 或写入项目的 `CLAUDE.md`
- 或通过 Claude Code 的 append-system-prompt 机制

### 2. 安装 subagents 与设计资产

将 subagents 与 PM 设计参考资产复制到项目的 `.claude/agents/` 目录（agent-factory 资产落点，不进项目根）：

```bash
mkdir -p <project-root>/.claude/agents
cp developer.md developer-io.md tester.md qa-diagnosis.md patrol.md patrol-py-lint.md patrol-comments.md design-reference.md agent-architecture.drawio browser-reference.md <project-root>/.claude/agents/
```

角色已由 `qa` 更名为 `tester`；已有项目更新部署后，检查并移除旧的 `.claude/agents/qa.md`，避免两个执行验收角色同时可用。历史执行记录仍兼容。`qa-static`、`qa-design-review`、`qa-ut` 和 `qa-e2e` 均已下线；已有项目更新部署时检查并移除对应旧角色文件，初始化脚本不自动删除项目自有文件。历史执行记录继续可读，但不能新增已下线角色的调度记录。Feature 流程已移除 POC；更新已有项目时手工删除 `.claude/agents/poc.md`，初始化脚本不自动删除项目文件。历史 POC 执行记录仍可读取，不能新增 POC 调度。

### 3. 初始化目录结构

在项目根目录创建 Feature、Issue 和 Lint 管理目录：

```bash
mkdir -p .features .issues .lints
```

### 4. 多项目模式初始化（可选）

如需管理多个项目：

```bash
# 创建工作区目录
mkdir agent-workspace && cd agent-workspace

# 复制 PM 作为 system prompt
cp <agent-factory>/agent-pm.md CLAUDE.md

# 安装全局 subagents
mkdir -p .claude/agents
cp <agent-factory>/developer.md .claude/agents/
cp <agent-factory>/tester.md .claude/agents/
cp <agent-factory>/qa-diagnosis.md .claude/agents/
cp <agent-factory>/patrol-comments.md .claude/agents/

# 初始化 workspace
mkdir -p .workspace
cat > .workspace/projects.md << 'EOF'
# Projects

| ID | Name | Path | Status | Created | Last Active |
|----|------|------|--------|---------|-------------|
EOF

# 将项目放入工作区（或使用 symlink）
git clone <repo-url> ./project-a
```

PM 启动时自动检测模式：
- 当前目录有 `.workspace/` → 多项目模式
- 当前目录有 `.features/` → 单项目模式

## 零足迹部署（协作项目）

团队协作仓不能出现 agent-factory 痕迹时的部署方式。

### 1. 安装资产与本地排除

subagents 与配置统一放在 `.claude/agents/`（agent-factory 资产落点）：

```bash
mkdir -p <project>/.claude/agents
cp developer.md developer-io.md tester.md qa-diagnosis.md patrol.md patrol-py-lint.md patrol-comments.md design-reference.md agent-architecture.drawio browser-reference.md <project>/.claude/agents/
```

状态目录与（如被跟踪的）`.claude/` 加入本地排除——**不写 .gitignore**（.gitignore 本身进仓，暴露痕迹）：

```bash
printf '.features/\n.issues/\n.lints/\n.claude/\n' >> <project>/.git/info/exclude
```

### 2. 环境配置

创建 `<project>/.claude/agents/agent-factory.yaml`：

```yaml
topology: split                  # 可选：dev 与 prod 分离；缺省 unified
prod:
  root: /abs/path/to/prod-deploy
base_branch: origin/dev          # 可选：顶层 feature 的默认基线分支
```

一体项目无需此文件（默认 unified）；如需固定基线分支，可只写 `base_branch`。

### 3. 启动

`claude` 可替换为自己的包装命令/别名；split 时通过 `--add-dir` 将 prod 目录加入会话可访问范围。生产取证按 PM §1.2 执行，subagent 使用 PM 提供的本地数据与证据；该参数本身不提供只读限制或角色隔离。

```bash
pm() {
  local prod_root=$(grep -E '^\s*root:' .claude/agents/agent-factory.yaml 2>/dev/null | head -1 | awk '{print $2}')
  claude \
    --append-system-prompt "$(cat .claude/agents/agent-pm.md)" \
    ${prod_root:+--add-dir "$prod_root"}
}
```

### 4. 生产目录编辑限制（建议）

用户级 `~/.claude/settings.json` 添加以下规则，限制 Edit / Write 工具修改指定生产目录：

```json
{
  "permissions": {
    "deny": ["Edit(/abs/path/to/prod/**)", "Write(/abs/path/to/prod/**)"]
  }
}
```

这项配置仅限制所列工具，不能限制 shell、数据库连接或接口调用，也不能保证数据库访问没有副作用。生产访问仍遵守 PM §1.2 与各角色的访问边界。

> agent-factory 资产（prompt + subagents + CLI）可在任意 Claude Code 会话中使用，驱动方式不限。

## 使用

### 公共浏览器入口

PM 与tester 优先使用 Playwright CLI，连接已有的有界面 Chrome。固定版本、Node.js 要求与安装命令统一见 [browser-reference.md](browser-reference.md) §0.2；核对实际 `playwright-cli --version`，不要混用旧 alpha 版本。连接已有 Chrome 无需另行下载浏览器。

```bash
playwright-cli --version
playwright-cli -s=<本任务会话> attach --cdp=http://127.0.0.1:<CDP_PORT>
```

`<CDP_PORT>`、`<profile>` 按公共手册确定。attach 后在同一 CLI 会话核验身份，再创建业务测试页；常规操作用原生命令，多步骤流程与断言用同会话 `run-code`，确有必要才使用独立 SDK / runner。证据及时写到本轮目录，退出时清理本轮页面并 detach。具体规则与示例见公共手册 §0 / §1 / §2。

部署时同步 PM、tester 与公共手册。使用者按 PM §3.3.3 / tester §4 主动迁移项目 `project-verification` 中本轮适用的旧浏览器方法，实际跑通后更新 Skill、依赖和示例并交接；部署脚本只复制工作流资产，不代替项目方法迁移。

独立 Python SDK 确有必要时，额外安装 `python3 -m pip install -e '<agent-factory路径>[browser]'`，使用 `agent_factory.browser.BrowserSession` 核验该 SDK 会话。它是 SDK 的连接辅助，不是 Playwright CLI 的底层入口。

### 查看进度

```bash
agent-factory feature list                  # 未完成的 feature：ID / 状态 / 优先级 / 标题
agent-factory issue list                    # 未关闭的 issue，含关联 feature 与其状态
agent-factory feature list --all            # 含 done / cancelled（issue 为 closed）
agent-factory feature list --status qa-reviewing --priority P1
agent-factory feature show <id>             # 单条详情
```

按创建时间倒序，最新的在前；标题列取 `summary`，没有则取 `user_input` 首行。JSON 格式（`--format json`）保留两者及目录名 `title`。

### 场景登记与验收结果

场景登记在主仓 `.features/<需求目录>/FEATURE.yaml` 的 `spec` 字段，整列表写入：

```bash
agent-factory feature set <id> spec --file scenes.yaml   # yaml: [{id: spec-001, name: <场景名称>, module: <涉及模块>}]
agent-factory feature show <id>                          # 渲染场景表与各 spec.md 链接
```

每个场景正文在 `specs/spec-00N/spec.md`，按 `spec-template.md` 三章编写；前端场景另由 test-writer 编写 E2E 用例与同目录 `e2e.md`。tester 验收后直接在 `spec.md` 第 3 章回填实际结果、验收结果与证据（Markdown 链接指向同目录 `evidence/`），不生成单独报告。完整规则见 `tester.md` §6 / §7。

### 交互模式：讨论需求

```
用户: 我想做一个财务日报功能
PM:   [先阅读相关文档，再创建 feature #NNN，引导讨论背景、价值、范围]
PM:   [涉及前端时，在 feature worktree 的真实项目前端展示可操作效果，逐步确认]
用户: 确认范围
PM:   [逐场景确认 spec.md 中的规格与验收设计，登记 FEATURE.yaml spec，自己写 doc/ 并自检]
用户: [review git diff]
PM:   [调度 developer 完成本需求涉及的非前端任务]
PM:   [非前端完成后，完成前端与真实接口联动、测试、自检并提交]
PM:   [全部实现完成且有提交证据后，调度 tester 独立验收]
```

### 交互模式：提交 Issue

```
用户: 登录页面点击提交就崩溃了
PM:   [创建 issue #NNN，确认复现步骤]
PM:   [默认直接定位；复杂问题或需复核指定结论时，按需调度 qa-diagnosis]
PM:   [确认诊断结果，再确认转 feature 或关闭]
```

### 直接调用 subagent

用户也可以跳过 PM，直接调用 subagent：

```
用户: Use the developer agent to implement the backend of feature #003
```

## 项目目录结构

```
project-root/
  .features/
    index.yaml
    <id>/
      FEATURE.yaml           ← spec 字段登记全部场景
      specs/
        spec-001/
          spec.md            ← 本需求场景 spec；第 3 章由 tester 回填验收结果
          e2e.md             ← E2E 执行说明（前端场景）
          screenshots/       ← 用户确认的设计截图（需要时）
          evidence/          ← 验收证据：截图、录屏、日志
      workflow-issues/        ← 工作流优化项，一项一文件（字段复用 ISSUE.yaml）
        <NNN>-<slug>.yaml
  .issues/
    index.yaml
    <id>/
      ISSUE.yaml
  .claude/
    agents/
      developer.md
      tester.md
      qa-diagnosis.md
      patrol-comments.md
  src/
    modules/
      <module_name>/
    backend/
      app.py
      <service_name>/
    frontend/
    skill/
    mcp/
  doc/
    modules/
      <module_name>/
    backend/
      README.md
      <service_name>/
  test/
    unit/
      <module_name>/
  script/
```

## 多项目工作区目录结构

```
agent-workspace/
├── .claude/
│   └── agents/
│       ├── developer.md
│       ├── tester.md
│       ├── qa-diagnosis.md
│       └── patrol-comments.md
├── .workspace/
│   └── projects.md
├── football-agent/         ← 独立 git 仓
│   ├── .features/
│   ├── .issues/
│   ├── src/
│   ├── doc/
│   └── ...
├── news-agent/             ← 独立 git 仓
│   ├── .features/
│   ├── .issues/
│   └── ...
└── CLAUDE.md               ← PM system prompt
```

## 文件说明

| 文件 | 用途 |
|------|------|
| `agent-pm.md` | PM system prompt 源文件，用户主入口，负责需求设计、前端实现与工作流调度；路径术语与子代理机制为宿主中立写法，部署时渲染 |
| `<target>-subagent-dispatch.md` | 宿主特定的 §5.2.1「调用方式」整节，文件名自带目标名（`pi-agent-` / `claude-`）；占位符 `{{X_Y}}` 对应 `<target>-x-y.md`；资产路径映射内置在渲染器 `TARGET_PATHS` |
| `script/render-prompt.py` | 按目标渲染 PM 正文（`<target> -o <file>`）与全部角色文件（`<target> --agents <dir>`）；供两个 init 脚本调用 |
| `glossary.md` | 工作流通用术语的唯一定义；所有 Agent 的提示词、输出、文档以此为准 |
| `development.md` | 项目部署规范：配置文件、部署脚本、部署指导文档三样东西的位置、格式与要求 |
| `design-reference.md` | PM 设计阶段按需参考手册 |
| `spec-design.md` | PM 进入 spec design 阶段的流程：需求场景讨论 → 逐行编写 → 登记 FEATURE.yaml |
| `spec-template.md` | 需求场景 spec 的三章模板，tester 在第 3 章回填验收结果 |
| `browser-reference.md` | 浏览器通道操作手册，所有 agent 共用（检测通道 → 建立通道 → 证据） |
| `developer.md` | Developer subagent 定义，负责非前端代码实现与修复 |
| `tester.md` | 按需求场景 spec 独立执行验收，在第 3 章回填验收结果与证据 |
| `qa-diagnosis.md` | 按需执行 Issue 专项诊断或指定结论复核的 subagent 定义 |
| `patrol-comments.md` | 检视代码注释，输出优化建议报告 |
| [claude-workflow-monitor](skills/claude-workflow-monitor/SKILL.md) | 在独立会话中观察 PM 与 subagent，分析耗时、返工和工作流改进点 |

## Schema 模块

PM 工作流 YAML 文件的 schema 定义在 `agent_factory/schema/` 目录：

| 文件 | 内容 |
|------|------|
| `agent_factory/schema/enums.py` | 枚举（Priority / FeatureStatus / 等） |
| `agent_factory/schema/feature.py` | Feature / Decision / Option 模型 |
| `agent_factory/schema/issue.py` | Issue 模型 |
| `agent_factory/schema/index.py` | FeatureIndex / IssueIndex 模型 |
| `agent_factory/schema/validate.py` | YAML 校验 CLI |
| `agent_factory/schema/examples/` | 4 个通用示例 YAML 文件 |

校验单个文件：

```bash
python3 -m agent_factory.schema.validate path/to/file.yaml
```

校验整个项目：

```bash
python3 -m agent_factory.schema.validate .
```

## 生命周期

### Feature

`draft` → `exploring` → `designing` → `approved` → `implementing` → `qa-reviewing` → `done`

`cancelled` 可从任何状态直接流转。

### Issue

`open → in_progress → closed`

Issue 类型为 `feature-request` 时，可转化为 feature 进入设计流程。
