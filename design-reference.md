# Design Reference

> PM 需求讨论与设计阶段使用的参考手册。包含架构分层、代码目录结构、doc/ 目录结构与章节契约、schema 设计原则等规则。
> 收到需求后，先读取本文件的架构分层及相关 Layer 的定位、边界与设计原则，再开始需求信息收集与方案讨论。
> 撰写 doc/ 下每个文件前，读取适用的文档撰写要求、目录约定与当前文件类型的章节契约。

## 1. Agent参考架构

```mermaid
graph TD
    User("👤 User")
    UI["UI Layer"]
    AgentCLI["claude code/codex/opencode/pi CLI"]
    Backend["Backend<br/>(HTTP)"]
    CLI["CLI"]
    SrcModules["src/modules/&lt;module_name&gt;/<br/>(业务逻辑 + schema.py) × N"]
    Data[("Data<br/>(JSON / database)")]

    User <--> UI
    User <--> AgentCLI
    UI <--> Backend
    Backend --> SrcModules
    AgentCLI <--> CLI
    CLI --> SrcModules
    SrcModules <--> Data
```

### 1.1 Module Layer

#### 1.1.1 定位与边界

- 模块是系统的功能单元，提供独立的业务功能或服务。
- Module 承载业务逻辑、业务数据结构与数据读写，通过公开接口向 CLI、Backend 等调用方提供业务能力。

#### 1.1.2 设计原则

- **职责清晰**：按独立业务能力划分模块，在模块 `README.md` 中明确功能、职责与依赖关系。
- **公开接口协作**：其他层及其他模块通过本模块 `__init__.py` 的公开符号调用能力，不访问内部实现或私有符号。
- **模块 UT。** 通过本模块公开 API 验证 `api.md` 约定的可观察行为。
- **数据结构与接口一致**：业务数据结构以本模块 `schema.md` 为准，`api.md` 的接口定义、`schema.py` 与调用方使用的数据结构保持一致；具体规则见第 4 章。

#### 1.1.3 代码与文档约定

一个模块由以下要件构成：

| # | 要件 | 路径 | 条件 |
|---|------|------|------|
| 1 | 独立源码 | `src/modules/<module_name>/` | 所有模块 |
| 2 | 独立文档 | `doc/modules/<module_name>/` | 所有模块 |
| 3 | 独立单元测试 | `test/unit/<module_name>/` | 所有模块 |

**命名**：`<module_name>` 统一使用下划线（`module_name`），三处路径同名。

代码与文档目录结构见第 3 章；各模块文档的章节要求见第 4 章。

### 1.2 CLI Layer

#### 1.2.1 定位与边界

- CLI 是模块能力的命令行 wrapper（封装），供用户或工具调用。
- CLI 负责命令定义、参数解析、结构化输入输出与错误反馈。
- 主要功能与业务逻辑在 Module 中实现；CLI 将命令输入转换为模块公开接口的调用，并将返回结果封装为命令输出。

#### 1.2.2 设计原则

- **围绕模块能力设计命令**：命令对应模块的公开能力，命令与入参设计保持精简，CLI 不新增或重复实现业务逻辑。
- **结构化输入输出**：除了常规 CLI 的 arguments/options，提供 JSON 格式输入全量入参，输出格式统一使用 JSON，方便代码或 agent 解析。
- **帮助信息完整**：通过 `--help` 提供命令的功能、输入、输出与使用示例。
- **契约一致**：`cli.md` 是 developer 实现 `cli.py` 的设计契约，完成后 `--help` 输出应与 `cli.md` 一致，tester 验收时机械比对。

#### 1.2.3 代码与文档约定

##### 1.2.3.1 设计文档与帮助输出

仅暴露 CLI 的模块提供 `src/modules/<module_name>/cli.py`（单文件 wrapper），`<module_name>` 与所属模块同名。设计文档与实现按以下位置组织：

| 阶段 | 文件 | 内容 |
|------|------|------|
| `designing`（设计） | `doc/modules/<module_name>/cli.md` | 命令清单、每个命令的 JSON 输入与输出、退出码与失败映射、使用示例。详细要求见 §4.5。 |
| `implementing`（developer 实现） | `src/modules/<module_name>/cli.py` → 运行时 `--help` | 实现命令入口与帮助信息，运行 `--help` 输出应与 `cli.md` 一致 |

产品级命令清单在讨论中与用户确定后直接写入 `cli.md`；developer 实现 `cli.py` 时按 `cli.md` 写命令入口与帮助信息，`--help` 输出应与 `cli.md` 一致。

**`--help as doc`**：在项目根目录执行 `python3 -m src.modules.<module_name>.cli --help`，通过运行时输出获得 CLI 命令文档，包含：

- **功能说明**：脚本用途、内部实现原理
- **输入说明**：参数、选项、结构化输入格式
- **输出说明**：成功与失败的输出结构、进程退出码，以及失败输出中约定的错误标识
- **使用示例**：典型调用场景

##### 1.2.3.2 CLI 调用方式

在项目根目录通过 Python 模块方式调用 CLI：

- 查看帮助：`python3 -m src.modules.<module_name>.cli --help`
- 执行命令：`python3 -m src.modules.<module_name>.cli <command> [args]`

`cli.py` 在 `if __name__ == "__main__":` 分支调用命令入口函数，负责参数解析、Module 公开接口调用和输出封装。

CLI 通过正常的包导入调用 Module 公开接口，不在 CLI 中计算目录层级或修改 `sys.path` 来解决导入问题。具体调用示例写入所属模块的 `cli.md`。

### 1.3 UI Layer

#### 1.3.1 定位与边界

- UI 是面向用户的交互层，负责页面布局、信息展示、用户操作、界面状态与反馈。
- Web UI 通过 Backend 的公开 HTTP 接口使用业务能力。

#### 1.3.2 设计原则

##### 1.3.2.1 Nielsen 可用性原则

遵循 [Nielsen 十条可用性原则](https://www.nngroup.com/articles/ten-usability-heuristics/)。以下为中文转述，并结合本工作流的交互要求；按需求场景检查适用项。

1. **系统状态可见**：及时、清晰地告知用户当前状态和操作结果，让用户知道系统正在处理什么、是否需要自己采取行动。需要用户输入、操作、选择、确认或反馈时，明确所需内容，并提供清晰的操作入口。
2. **系统与现实世界匹配**：使用用户熟悉的语言、概念和表达方式，按符合现实习惯的顺序组织信息与操作。
3. **用户控制与自由**：提供清晰的取消、返回或退出入口；适用时支持撤销和重做，让用户掌控操作流程。
4. **一致性与标准**：同一概念使用同一名称，同类控件与操作的含义和行为保持一致，遵循用户熟悉的平台与交互惯例。
5. **错误预防**：通过明确的输入要求、约束和校验减少出错；对可能造成损失或难以恢复的操作，提供适当的确认或撤销机制。
6. **识别优于回忆**：让操作入口、选项和使用所需信息可见或容易获取，减少用户记忆和跨页面回忆的负担。
7. **灵活性与使用效率**：兼顾新用户和熟练用户的需要，在适用场景为高频操作提供快捷方式，允许用户调整操作方式以提高效率。
8. **美观与简洁设计**：保持信息层次清晰，优先呈现完成目标所需的内容，次要信息按需提供，减少无关信息对用户注意力的干扰。
9. **帮助用户识别、诊断和恢复错误**：用用户能理解的语言说明错误和已知原因，提供可行的解决或恢复方式。输入错误时，保留仍有效的内容，帮助用户修正出错部分。
10. **帮助与文档**：必要的帮助与说明应容易查找，围绕用户要完成的操作，提供简明、具体的步骤。

##### 1.3.2.2 从用户需求出发，把复杂留给系统

理解用户目标和使用场景，由系统承担复杂处理，为用户提供清晰的操作流程和反馈，减少不必要的步骤与理解负担。

来源：[GOV.UK 设计原则](https://www.gov.uk/guidance/government-design-principles)第 1 条「Start with user needs」与第 4 条「Do the hard work to make it simple」。

##### 1.3.2.3 数据表达准确

- 呈现数值、统计或分析结果时，说明适用的单位、统计范围、时间窗口、分母及空值含义；区分零值、缺失数据与获取失败。
- 按阅读和比较需要选择合适的表格或图表；聚合或截断内容时说明范围，并按需提供明细或数据来源，帮助用户理解和核对结果。

参考：[Government Analysis Function 数据可视化指南](https://analysisfunction.civilservice.gov.uk/policy-store/data-visualisation-charts/)；统计口径与缺失值表达等要求为实践经验的通用化补充。

##### 1.3.2.4 布局适应

- Web UI 优先使用项目已有布局组件或 Flexbox、CSS Grid 等布局方式：Flexbox 适合单方向的排列与空间分配，Grid 适合行列布局。
- 结合弹性尺寸与按需设置的媒体查询，使布局随窗口或容器空间调整；根据内容与操作的实际需要确定断点，调整排列方向、列数和控件布局。
- 在项目支持的窗口尺寸与实际内容长度下，保持内容可读、控件可用，避免遮挡或溢出影响阅读与操作。

参考：[MDN CSS 布局与响应式设计](https://developer.mozilla.org/en-US/curriculum/core/css-layout/)。

#### 1.3.3 代码与文档约定

- **代码组织**：基于 feature worktree 中的真实项目前端修改，沿用项目已有目录、路由、组件和样式约定；参考目录见第 3 章。重复出现的界面问题优先通过共享组件解决。
- **规格与验收设计**：页面需求及验收设计写入 Feature Directory 的 `specs/spec-00N/spec.md`，按 PM §3.3.5 与 `spec-template.md` 编写；根 `specs.md` 只列汇总及详情链接。页面入口、用户操作、展示内容、状态反馈及异常行为与用户确认效果一致。页面/UI 契约不在 `doc/` 中重复维护。
- **所见即所得**：以用户确认的实际页面与交互效果作为实现依据，最终的布局、控件、操作流程与状态反馈保持一致；需要改变时，先展示修改后的实际效果，经用户确认后更新对应规格。
- **验收与证据**：PM 自查和 tester 独立验收使用本节适用原则，对照规格与确认效果，在真实浏览器中验证。tester 先 review spec 与 E2E 的一致性、覆盖性和可测性，依据缺口交 PM 处理。报告内容写入主仓 `.features/<NNN>-<name>/QA-REPORT.md`；截图、录屏与原始结果放在该目录的 `evidence/`，关联规格、用例编号与验收 commit。

### 1.4 Backend Layer

#### 1.4.1 定位与边界

- Backend 是 HTTP 适配与编排层，对外提供 HTTP/REST 接口。
- Backend 负责请求解析、参数校验、鉴权、限流、响应封装，以及跨 Module 的流程编排。
- 主要功能、业务逻辑与业务数据结构由 Module 实现；Backend 通过 Module 的公开接口完成请求处理与流程编排。
- **Service**：Backend 内部围绕明确的功能职责组织的一组 HTTP 接口及其请求处理流程。它通过一个或多个 Module 的公开接口完成处理，源码与设计文档按 Service 组织。Service 与 Module 不要求一一对应，同一 Module 可以被多个 Service 使用。

#### 1.4.2 设计原则

- **公开接口调用**：直接 import Module `__init__.py` 的公开符号，不经过 CLI，不访问内部实现或私有符号。
- **按功能职责划分 Service**：职责相关、接口和处理流程紧密关联的功能组织在同一个 Service 中；职责明显不同的功能分别组织。业务对象、生命周期和调用场景作为划分参考。
- **Service API 与 HTTP 适配分层。** Service API 接收普通 Python 参数，调用 Module 公开接口完成编排和结果转换。HTTP 路由负责请求解析、HTTP 参数校验、鉴权、限流、异常到状态码的映射及响应封装。
- **导入隔离。** 导入 Service 公开 API 时，只加载该 API 所需的实现与依赖。HTTP 路由在注册时加载，应用显式完成各 Service 的装配。
- **契约一致**：请求、响应与状态码以对应 Service 的 OpenAPI 文档为准，处理流程以 API 说明文档为依据；调用 Module 时遵循其公开接口契约。

#### 1.4.3 代码与文档约定

| 内容 | 路径 | 说明 |
|------|------|------|
| 进程入口 | `src/backend/app.py` | 注册各 Service 的路由 |
| Service 包入口 | `src/backend/<service_name>/__init__.py` | 导出公开 Python API |
| Service API | `src/backend/<service_name>/api.py` | 编排与结果转换，复杂实现可按职责拆分 |
| HTTP 路由 | `src/backend/<service_name>/routes.py` 或 `routes/` | HTTP 适配，多个职责组可拆为 `routes/` 下的文件 |
| Backend 总览 | `doc/backend/README.md` | Service 注册表、启动与路由、进程级配置 |
| Service 文档 | `doc/backend/<service_name>/` | 职责、HTTP 契约与 API 实现说明 |

- **命名**：`<service_name>` 使用 `snake_case`，源码与文档目录同名。
- **进程组织**：一个 Backend 进程内聚合多个 Service，新增、删除或重命名 Service 时同步 `doc/backend/README.md` 的注册表。
- **文档依据**：`openapi.external.yaml` / `openapi.internal.yaml` 定义 HTTP 契约，对应的 `api.external.md` / `api.internal.md` 描述处理流程；按实际端点范围产出。

完整目录结构见第 3 章；Backend 文档的章节要求见第 5 章。

## 2. 文档撰写要求（全部章节适用）

- **图表优先**：流程、交互与依赖关系优先用 Mermaid 表达；数据结构、接口定义、判断条件与错误处理使用代码、表格或文字明确说明。同一信息避免重复表达，图与文字相互补充。
- **聚焦核心**：文档重点写清职责与依赖、数据结构、持久化方案、接口与命令定义、处理流程及关键约束。内容按所属层的职责组织，背景与概述保持精简。
- **术语标注**：文档引用所属 Module、Service 或依赖模块术语表中已定义的词时，使用其完整名称，并用【】标注；未定义的词不加【】。

## 3. 目录结构

```
{Root}/
  src/
    modules/
      <module_name>/
        __init__.py         # 对外接口：re-export 公开符号（__all__）—— api.md 的落点
        schema.py           # 数据结构：dataclass + enum —— schema.md 的落点
        *.py                # 业务逻辑：按模块自身形态命名与拆分
        cli.py              # 仅暴露 CLI 的模块才有：在项目根目录执行 python3 -m src.modules.<module_name>.cli --help
    backend/                # 非模块
      app.py                # 进程入口：路由注册
      <service_name>/       # HTTP 端点 + 编排逻辑，按 service 自身形态拆分
    frontend/               # 非模块
    skill/                  # 非模块
    mcp/                    # 非模块
  doc/
    modules/
      <module_name>/
        README.md
        schema.md
        persistence.md      # 仅含持久化对象的模块才有
        api.md
        cli.md              # 仅暴露 CLI 的模块才有
    backend/
      README.md
      <service_name>/
        README.md
        openapi.external.yaml   # 该 service 有对外端点
        openapi.internal.yaml   # 该 service 有内部端点
        api.external.md         # 与 external.yaml 成对
        api.internal.md         # 与 internal.yaml 成对
  test/
    unit/
      <module_name>/
        test_<接口函数名>.py   # 每个 api.md 接口一个文件，文件内只测该接口
      <service_name>/
        test_<接口函数名>.py
```

## 4. doc/modules/<module_name>/ 章节契约

`{Root}/doc/` 下的所有文件是**最终正式文档**，仅承载"是什么"（定义、契约、方案），**不承载"为什么"**（决策、讨论、分析过程）。

每个 doc/modules/<module_name>/ 文件按以下章节组织。撰写前对照契约，撰写后自检章节是否合规。

**不写进 doc/**（写完自检，命中即删）：

| 内容 | 关键词 | 去处 |
|------|--------|------|
| 设计决策 / 决策对比 / 权衡 | `决策` `为什么` `权衡` `相比` `vs` | commit message / PR 描述 |
| 实测数据 / 可行性验证命中率 | `实测` | commit message / PR 描述 |
| Issue / feature 编号引用 | `feature #` `issue #` `(#NNN)` | 删（commit 已关联） |
| 范围决策 | `YAGNI` `留给后续` `待定` `本期明确排除` | 删（不落库） |
| 变更记录 | `变更记录` `第一版` `第二版` `架构调整` | 删（git history 已记录） |

### 4.1 README.md

> 模块说明。

#### 4.1.1 应有章节

- 模块标题 + 一句话模块功能与职责

- `## 1. 术语表` —— 本模块文档中反复出现、且读者可能理解不一致的词，三列表格：中文名 | 英文名 | 定义
  - **收录判据**（任一成立即收录，取自 arc42 §12）：
    1. 是否在本文档多个章节、或同模块多个文档中出现？
    2. 两个读者是否可能把它理解成不同的东西？
    3. 是否是与邻近系统的契约？
    4. 新接触本模块的人是否会在这里卡住？
  - 定义面向不了解本模块的人，写清「是什么 + 用来干什么」，不写实现细节；英文名用 Title Case 短语，不写代码标识符
  - **中英文须一致**：英文名与中文名指同一个东西；同一概念在 schema、api、代码中出现的英文名与本表一致，不得一处一名

- `## 2. 功能与职责` 概述模块的主要能力，帮助读者判断调用方能用它完成什么，以及相关需求由哪个模块承接。
  - **先核实能力。** 新设计依据已确认的规格和模块分工。整理已有模块时，对照 API 契约、公开入口和代表性调用方核实。
  - **按调用目的组织。** 服务同一目的的多个入口可以合写。目的、结果用途或责任归属不同的，分别说明。每条用短标题和一句话写清动作、业务对象与关键结果。
  - **写清职责边界。** 相邻模块容易混淆时，说明各自负责什么。详细规则按需链接到对应契约。

  **避免的写法**

  - 逐个转述公开 API，把能力概览写成接口清单。
  - 在已有条目后不断追加筛选条件、字段、阈值、异常分支和实现步骤，把一条能力写成详细规格。
  - 把缓存、重试等内部机制列成独立能力，或把前端展示、调用方决策、一次性部署操作归为本模块职责。
  - 精简时把有条件的行为写成普遍承诺，或删掉仅在 README 中有记录的重要约定。

  改写后核对主要能力是否齐全、模块承诺是否准确、移出的重要约定是否仍有出处。

- `## 3. 依赖关系` —— 本模块的边界，由「一张图 + 两张表」构成；同一信息只在一处表达，图与表不得互相复述

  - `### 3.1 依赖关系图` —— 画图规格：
    - **图类型与方向**：mermaid `graph`，方向 `TD`（消费者在上、本模块居中、依赖模块在下）
    - **箭头语义**：表达**调用方向或数据流向**，按流转内容取方向；同一对模块之间可有多条箭头，根据实际业务场景确定：
      - 调用方请求被调用方执行动作 → 箭头由调用方指向被调用方（`A --> B`）
      - 调用方从被调用方获取数据 → 箭头由被调用方指向调用方（mermaid 写作 `B --> A`）
    - **背景框**：用两个 `subgraph` 背景框区分「消费者」与「依赖模块」，框线用虚线以与关系线区分
    - **本模块位置**：本模块节点置于两框之外（两侧都是围绕它的关系，入框即选边）
    - **节点命名**：一律用模块名（`<module_name>`，下划线），不写目录路径
    - **非模块对象**：系统内资源目录、外部服务等按其归属着色，并在标签注明性质
    - **配色**：
      - 本模块紫 `#e1d5e7`/`#9673a6`
      - 本系统其他模块蓝 `#dae8fc`/`#6c8ebf`
      - 外部系统红 `#f8cecc`/`#b85450`
      - 消费者框绿底 `#eaf7ea`/`#82b366`
      - 依赖模块框黄底 `#fff8e6`/`#d6b656`

    示例：

    `### 3.1 依赖关系图`

    ```mermaid
    graph TD
        subgraph Consumers["消费者"]
            PeerConsumer["&lt;本系统其他模块&gt;"]
        end

        Module["&lt;module_name&gt;"]

        subgraph Dependencies["依赖模块"]
            PeerDep["&lt;本系统其他模块&gt;"]
            Ext["&lt;外部系统&gt;"]
        end

        PeerConsumer -->|所调用的能力| Module
        Module -->|所提供的数据| PeerDep
        Module -->|所调用的能力| Ext

        classDef module fill:#e1d5e7,stroke:#9673a6,stroke-width:2px
        classDef peer fill:#dae8fc,stroke:#6c8ebf
        classDef external fill:#f8cecc,stroke:#b85450

        class Module module
        class PeerConsumer,PeerDep peer
        class Ext external

        style Consumers fill:#eaf7ea,stroke:#82b366,stroke-dasharray:5 5
        style Dependencies fill:#fff8e6,stroke:#d6b656,stroke-dasharray:5 5
    ```

  - `### 3.2 依赖模块` —— 表格写法：列出本模块取用其能力的对象，两列 `<模块名> | 使用方式与场景`

    示例：

    `### 3.2 依赖模块`

    | 模块 | 使用方式与场景 |
    |---|---|
    | `<本系统其他模块>` | <说明> |
    | `<外部系统>` | <说明> |

  - `### 3.3 消费者` —— 表格写法：列出取用本模块能力的对象，两列同上；可点明调用的公开接口名，但不得抄 `api.md` 的签名 / docstring / 异常（属其正文）

    示例：

    `### 3.3 消费者`

    | 模块 | 使用方式与场景 |
    |---|---|
    | `<本系统其他模块>` | <说明> |

### 4.2 schema.md

> 业务数据结构定义。

#### 4.2.1 术语

本节固定 `schema.md` 的四个术语。后文一律使用这四个词，不再使用「实体」「属性」等别名。

| 术语 | 定义 |
|---|---|
| **entity** | `schema.md` 的数据结构定义单元 —— 每个 **dataclass** 或 **enum** 各是一个 entity。一个 entity 在文档中落两处：`## 数据结构总览` 图中的一个节点、正文中的一节 `## <EntityName>`。命名用 `PascalCase` |
| **field** | **dataclass** entity 的成员项。每个 field 一行 `名: 类型 = 默认值`，下跟缩进注释（描述 / 约束 / 示例）。field 可引用其它 entity。命名用 `snake_case` |
| **dataclass** | 承载业务数据的 entity 形态，由若干 field 组成；可嵌套其它 entity |
| **enum** | 取值受限的 entity 形态，由若干**成员**（member，形如 `NAME = "value"`，行尾注释）组成；继承 `str` 以便与字符串直接比较与序列化；总览图中标注 `<<enumeration>>` |

判定：`schema.md` 里出现的每个 `class` 定义都是一个 entity；总览图中的节点数 = 正文 `## <EntityName>` 节数 = entity 数。

#### 4.2.2 文件结构

##### 4.2.2.1 应有章节

- 文件标题
- `## 数据结构总览` —— mermaid classDiagram，展示模块内**全部** entity 及关系：
  - 节点：每个 dataclass 与 enum（enum 标注 `<<enumeration>>`）
  - 边：**组合**（field 持有子对象）用 `-->`；**按值引用**（引用其它 entity 的标识）与引用 enum 用 `..>`
  - field 类型：列表统一写作 `List~T~`
- N × `## <EntityName>` —— 每个 entity 一节

##### 4.2.2.2 模板

````markdown
# <Module> Schema

## 数据结构总览

```mermaid
classDiagram
    class <EntityA> {
        +field_a: <EnumName>
        +field_b: List~<EntityB>~
    }
    class <EntityB> {
        +field_c: str
    }
    class <EnumName> {
        <<enumeration>>
        VALUE_A
        VALUE_B
    }
    <EntityA> --> <EntityB> : field_b
    <EntityA> ..> <EnumName> : field_a
```

## <EntityName>

@dataclass
class <EntityName>:
    """<业务说明>"""
    field_a: str
        # <field 描述>

## <EnumName>

```python
class <EnumName>(str, Enum):
    VALUE_A = "value_a"   # <成员说明>
    VALUE_B = "value_b"   # <成员说明>
```
````

#### 4.2.3 设计原则

##### 4.2.3.1 命名原则

**命名风格**

- entity 名：`PascalCase`
- field 名：`snake_case`

**原则一：名称必须自解释**——单位、时间点、标识等语义要素编进名字本身，不靠注释或上下文补齐。如 `timeout_seconds` 而非 `timeout` 加注释 "(s)"；`created_at` 而非 `create_time`。

**原则二：名称承载业务语义**

**原则三：entity 名必须是名词或名词短语**

##### 4.2.3.2 类型选型原则

设计每个 field 时，按以下原则选类型。**违反任一 = 设计缺陷**，需重新设计。

| 原则 | 反例 | 正解 |
|------|------|------|
| **str 仅用于自由文本**——需被解析/比较/计算/含结构化语义时禁用 | `value: str  # "X 个" / "无限制"` | `value_type: <EnumName>`<br>`value_count: Optional[int]` |
| **时间戳 / 日期用 `str`（上条的例外）**——时间戳统一 ISO 8601（UTC，如 `2026-07-26T10:00:00Z`）；纯日期用 `YYYY-MM-DD` | `create_time: str  # YYYY-MM-DD HH:MM:SS` | `created_at: str  # ISO 8601, UTC` |
| **Optional 表"未提供"**——与零值区分（None ≠ 0 ≠ ""） | `count: int = 0  # 无数据时填 0` | `count: Optional[int] = None  # None = 未提供, 0 = 显式零` |
| **成组 field 封装 dataclass**——N 个 field 一起出现一起消失 | `tag_k1: str`<br>`tag_k2: str`<br>`tag_k3: str` | `tags: list[TagItem]`（`TagItem` 含 key + value，可扩展） |

**field 自检**（写完每个 field 前对照）：

| field 类型 / 形态 | 自检 |
|---------------|------|
| `str` | 值是自由文本或时间戳吗？其余需解析/比较/计算的值 → 改类型 |
| `Optional[X]` | None 语义是"未提供"还是"零值"？后者用默认值 |
| 多个相关 field | 总是一起出现？若是 → 封装 dataclass |

##### 4.2.3.3 注释原则

每个 field 按三个维度写注释：

| 维度 | 必要性 | 装什么 |
|------|--------|--------|
| 描述 | 必需 | field 是什么、做什么、从哪来、与其它 field 是什么关系 |
| 约束 | 按需 | field 的有值条件与取值范围 |
| 示例 | 按需 | 实际业务真实值 |

**注释格式**：

- dataclass field → 下一行缩进注释
- enum 成员 → 行尾注释
- 每个维度**各占一行**，示例不内联在描述里

##### 4.2.3.4 一致性原则

- `schema.md` 是该 module 全部 entity 的**唯一真值**，跨文档一致性以本文件为准
- 与 `README.md`「术语表」**不要求互相覆盖**；两边都出现的概念，名称必须一致（英文名 ↔ class 名）、定义不得矛盾，冲突时以本文件 docstring 为准

### 4.3 persistence.md

> 数据存储方案。仅含持久化对象的模块才有。
>
> 聚焦"怎么存"。以**持久化对象**为单元组织：逐个对象讲清它的持久化方案、存储形式、存储内容、序列化与持久化操作。**引用 `schema.md` 的 dataclass，不重复定义 field 语义**。

#### 4.3.1 应有章节

- `## 1. 持久化数据对象` —— 汇总表，列出本模块全部持久化对象：

  | # | 持久化对象 | 英文名 | 落盘文件 | 说明 |
  |---|-----------|--------|---------|------|

  表下按需附边界说明（有需排除的落盘内容时才写）。

- N × `## N. <中文名>（<英文名>）` —— 每个持久化对象一节，`N` 从 `2` 起；每节含 5 个子章节：

  | 子章节 | 内容 |
  |--------|------|
  | `### N.1 持久化方案` | 该对象持久化方案的整体描述（自由段落，不预设维度） |
  | `### N.2 持久化存储形式` | 两项要点：**形式**（文件格式 / 载体）、**位置**（真实路径或环境变量名） |
  | `### N.3 持久化存储内容` | 该对象存了什么（field / 数据段）；结构复杂时可附实际示例，示例须取自代码真值 |
  | `### N.4 序列化` | 序列化与反序列化的方式，以及与 `schema.md` 的对应关系；不涉及序列化时直写「不涉及」 |
  | `### N.5 持久化操作` | 三部分：**写规格** / **读规格** / **数据生命周期** |

#### 4.3.2 存储介质选型

优先 json、yaml 等简单持久化；较复杂场景使用数据库。

### 4.4 api.md

> 对外接口契约 + 流程 + 配置。

#### 4.4.1 应有章节

对外 API 是本模块「功能与职责」（`README.md`）中「负责」各项功能的接口表达；一项功能对应一个或多个接口，粒度在设计讨论中结合实际需求确定。

- `## 1. 对外接口` —— N × `### N.M <接口>`，每个接口三小节：

  | 小节 | 内容 |
  |------|------|
  | `#### N.M.1 接口定义` | **只有一个 ```python 代码块**：签名 + 完整 docstring（含 `参数:` / `返回:` / `异常:` 段，各出现一次）。**代码块外零文字**。参数段定义合法输入，返回段说明成功结果及约定的空结果或部分结果，异常段与 `N.M.3` 的类型和触发条件一致。签名与 docstring 是本接口的**设计契约、编码依据** |
  | `#### N.M.2 实现方案` | **实现描述**（能够指导正确编码，要求见下）+ **图**（要求见下） |
  | `#### N.M.3 异常` | 列出接口承诺的异常，表格列为「异常类型｜定义归属｜触发条件」。定义归属注明标准库、本模块或具体依赖。无公开异常承诺时写「无额外公开异常承诺」。参数违反约束时，只有接口承诺了具体异常类型和触发条件，才列入此节。 |

  **Python 公开 API 的返回与异常约定**（适用于模块和 Backend Service）

  - 成功 `return`，失败 `raise`。以接口承诺的操作判断成败。查询完成但无匹配项时，返回约定的空结果。接口承诺返回部分结果时，写明已完成的操作、可能缺失的数据和已发生的副作用。
  - 优先使用语义准确的标准异常。只有调用方需要区分某类失败并采取不同动作，且标准异常不足以表达时，才定义专用异常。调用方统一处理多个子类时，列父类并说明覆盖范围。
  - 内部捕获、重试和异常转换由 Developer 决定。调用方需要捕获某个异常来采取不同处理时，在公开函数的 docstring 中写明异常类型和触发条件。模块 API 同步更新对应 `api.md` 的「异常」小节。

  **实现描述**（能够指导正确编码）

  - 接口实现步骤、流程
  - 关键规格，判断条件
  - 调用的外部接口与存储
  - 关键约束

  **图**

  - 标题写作 `**<类型>：<该图画的是什么>**`；类型取 `时序图`（多方交互）或 `流程图`（单方处理与分支）
  - **参与者命名**：
    - 调用方一律抽象为 `调用方`，**不写具体模块名**
    - 本模块一律以模块名（`<module_name>`）出现，**不得拆成内部类名 / 组件名**（如 `Handler` / `配置存储`）
    - 本模块读写的外部资源（文件、目录、表）与本模块调用的外部服务，用**资源 / 服务自身的名字**
  - **只画本模块的逻辑**：
    - 模块内部的处理步骤，用流程图节点表达，或用时序图的自调用消息（`<module_name> -> <module_name>`）表达
    - **不为内部类单开 lifeline**（内部类的拆分属实现细节，不进文档）

- `## 2. 模块配置` —— 环境变量、路径参数；无配置项时写一句「本模块无可配置项。」
- `## 3. 模块常量` —— 可选，仅当模块存在对外共享的常量时才有；无则整节省略

#### 4.4.2 模板

````markdown
# <Module> API

## 1. 对外接口

### 1.1 <接口名>

#### 1.1.1 接口定义

```python
def <签名>:
    """<一句话语义>。

    参数:
        <name>: <说明>

    返回:
        <说明>

    异常:
        <ExceptionName>: <触发条件>
    """
```

#### 1.1.2 实现方案

**实现描述**

<实现步骤 / 关键规格 / 调用的外部接口与存储 / 关键约束>

**流程图：<该图画的是什么>**

```mermaid
<mermaid 内容：时序图或流程图，按内容选择>
```

#### 1.1.3 异常

| 异常类型 | 定义归属 | 触发条件 |
|---|---|---|
| `<ExceptionName>` | <标准库、本模块或具体依赖> | <与 docstring 一致的触发条件> |

### 1.2 <下一个接口>

## 2. 模块配置

| 环境变量 | 默认值 | 说明 |
|---|---|---|
````

### 4.5 cli.md

> CLI 契约。仅暴露 CLI 的模块才有。
>
> 设计期产出，作为 developer 实现 `src/modules/<module_name>/cli.py` 的契约。`--help` 运行时输出应与本文档一致。

**应有章节**：
- 文件标题 + 一句话说明
- N × `## <command>` 章节，每个含：
  - 功能说明（脚本用途、内部实现原理）
  - 输入 schema（arguments / options / `--json-input` 示例）
  - 输出 schema（成功输出、失败输出及其约定的错误标识）
  - 退出码与失败映射（列出成功和各类约定失败的退出码，说明 CLI 入口如何将模块公开异常和命令参数校验失败转换为对应的退出码及输出）
  - 使用示例（典型调用）

## 5. doc/backend/ 章节契约

### 5.1 doc/backend/README.md

> 进程级说明：整个 backend 进程的目录结构、service 注册表、启动与路由、进程级配置。

#### 5.1.1 应有章节

- 文件标题 + 一句话 backend 职责

- `## 1. 目录结构` —— 本项目的 backend 代码与文档目录树：
  - 代码：`src/backend/` 的进程入口与各 `<service_name>/`
  - 文档：`doc/backend/` 的 `README.md` 与各 `<service_name>/`
  - 只呈现结构，不解释实现；通用结构规则见 §3，此处只写本项目实际结构

- `## 2. service 注册表` —— 本进程内全部 service 的索引表：

  | service | 职责 |
  |---|---|

  - 一行一个 service；`<service_name>` 与代码目录、文档目录同名
  - 端点清单、依赖 module、消费者均在各自 service 的 `README.md` 中，本表不重复
  - 本表是 service 划分的唯一索引；新增 / 删除 / 重命名 service 必须同步本表

- `## 3. 启动与路由` —— 由「一张图 + 要点」构成；同一信息只在一处表达，图与要点不得互相复述
  - **图**：mermaid `flowchart`，画请求从调用方进入路由分发、到 service 处理、再到 module 调用的路径；不展开 service 内部实现
  - **要点**：
    - 启动入口与启动方式
    - 监听端口 / 地址
    - 各 service 的路由如何注册到同一 app

- `## 4. 配置` —— 进程级配置表：

  | 配置项 | 来源 | 默认值 | 说明 |
  |---|---|---|---|

  - 只列影响整个进程或多个 service 的配置
  - service 级配置写在对应 service 的 `README.md`，此处不重复
  - 无配置项时写「本进程无可配置项。」

#### 5.1.2 模板

````markdown
# Backend

> <一句话说明 backend 的职责>

## 1. 目录结构

```
src/backend/
  app.py                    # 进程入口：路由注册
  <service_name>/           # HTTP 端点 + 编排逻辑，按 service 自身形态拆分

doc/backend/
  README.md
  <service_name>/
    README.md
    openapi.external.yaml   # 条件
    openapi.internal.yaml   # 条件
    api.external.md         # 条件
    api.internal.md         # 条件
```

## 2. Service 注册表

| service | 职责 |
|---|---|
| `<service_name>` | <一句话职责> |

## 3. 启动与路由

```mermaid
flowchart TD
    Caller["调用方"] --> Router["路由分发"]
    Router --> Svc["<service_name>"]
    Svc --> Mod["<module_name> 公开接口"]
```

- 启动入口：`src/backend/app.py`
- 启动方式：<命令 / 脚本>
- 监听：<地址>:<端口>
- 路由注册：<各 service 如何挂载到同一 app>

## 4. 配置

进程级配置。

| 配置项 | 来源 | 默认值 | 说明 |
|---|---|---|---|
| `<ENV_VAR>` | 环境变量 | <...> | <...> |
````

### 5.2 doc/backend/<service_name>/README.md

> service 说明：单个 service 的职责、术语表、端点清单、依赖 module、消费者与 service 级配置。

#### 5.2.1 应有章节

- 文件标题 + 一句话 service 职责

- `## 1. 术语表` —— 本 service 涉及的术语，三列表格：中文名 | 英文名 | 定义
  - 收录判据与定义写法同模块 README 第 1 节
  - 只写本 service 特有的术语；module 已定义的术语引用对应 module README，不重复定义

- `## 2. 功能与职责` —— 本 service 对外提供的业务能力：
  - 逐条列出，一条一行，一条只承载一个能力
  - 按业务能力列，不按接口列；接口在「端点清单」与契约中

- `## 3. 端点清单` —— 本 service 暴露的全部端点索引：

  | 方法 | 路径 | operationId | 受众 | 契约 |
  |---|---|---|---|---|

  - 一行一个端点
  - `operationId` 必须与 `openapi.*.yaml`、`api.*.md` 中的名称一致
  - 受众取「对外 / 内部」；契约填对应的 `openapi.external.yaml` 或 `openapi.internal.yaml`
  - 本表只是索引，完整定义在契约文件中，不重复

- `## 4. 依赖 module` —— 本 service 编排的 module：

  | module | 使用场景 |
  |---|---|

  - 具体调用的公开接口与调用顺序在 `api.*.md` 中，本表不重复

- `## 5. 消费者` —— 取用本 service 的调用方：

  | 消费者 | 使用方式 |
  |---|---|

- `## 6. 配置` —— service 级配置表：

  | 配置项 | 来源 | 默认值 | 说明 |
  |---|---|---|---|

  - 只列只影响本 service 的配置；进程级配置在 `doc/backend/README.md`
  - 无配置项时整节省略

#### 5.2.2 模板

````markdown
# <Service> Service

> <一句话职责>

## 1. 术语表

| 中文名 | 英文名 | 定义 |
|---|---|---|
| <...> | <...> | <是什么 + 用来干什么；不写实现细节> |

## 2. 功能与职责

- <业务能力 1>
- <业务能力 2>

## 3. 端点清单

| 方法 | 路径 | operationId | 受众 | 契约 |
|---|---|---|---|---|
| POST | `/api/...` | `<operationId>` | 对外 | `openapi.external.yaml` |
| GET | `/api/...` | `<operationId>` | 内部 | `openapi.internal.yaml` |

## 4. 依赖 module

| module | 使用场景 |
|---|---|
| `<module_name>` | <...> |

## 5. 消费者

| 消费者 | 使用方式 |
|---|---|
| <外部系统 / 页面> | <...> |

## 6. 配置

service 级配置。

| 配置项 | 来源 | 默认值 | 说明 |
|---|---|---|---|
| `<ENV_VAR>` | 环境变量 | <...> | <...> |
````

### 5.3 openapi.external.yaml / openapi.internal.yaml

> HTTP 契约：service 暴露的路径、参数、请求/响应 schema 与状态码，按对外/内部受众分别成文件。

#### 5.3.1 约定

- 版本：OpenAPI **3.0.3**
- 每个 service 按受众拆分：
  - `openapi.external.yaml` —— 对外端点
  - `openapi.internal.yaml` —— 内部端点
  - 条件产出；某受众没有端点时不产该文件
- 契约自包含：`components` 全量定义在本文件内，**不跨 service `$ref`**
- 每个操作必须有 `operationId`：
  - 全文件唯一
  - `snake_case`
  - 与 service README 端点清单、`api.*.md` 章节名、实现函数名一致
- 请求 / 响应 schema 定义在 `components.schemas`，`paths` 中用 `$ref` 引用
- 契约在设计期手写，实现必须与契约一致；tester 可据此校验真实响应

#### 5.3.2 模板

````yaml
openapi: 3.0.3

info:
  title: <Service> API
  version: 1.0.0
  description: <一句话说明该契约覆盖的业务域>

servers:
  - url: <Base URL>

paths:
  /api/<resource>:
    post:
      operationId: <verb_resource>   # 必填；全文件唯一；snake_case
      summary: <一句话功能>
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/<Request>'
      responses:
        '200':
          description: <成功语义>
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/<Response>'
        '400':
          description: <错误语义>

components:
  schemas:
    <Request>:
      type: object
      required: [<field>]
      properties:
        <field>:
          type: string
          description: <语义 / 约束 / 示例>

    <Response>:
      type: object
      properties:
        <field>:
          type: string
````

### 5.4 api.external.md 与 api.internal.md

> 对每个 `operationId`，说明实现方案、与模块的交互，以及异常与 HTTP 响应的映射。

#### 5.4.1 应有章节

- 文件标题 + 一句话说明
- 文件开头引用语：指向本受众对应的契约文件，声明本文只写契约之外的实现信息，不重复请求 / 响应字段定义
- N × `## N. <operationId>` —— 契约中每个 operation 一节，顺序与契约文件一致：
  - 元信息：
    - 契约：`openapi.*.yaml` → `<METHOD> <path>`
    - 实现：`src/backend/<service_name>/<file>.py::<函数>`
  - `### N.1 实现方案`：
    - 实现步骤、关键规格、参数校验、并发 / 限流
    - 与 module 的交互：调用了哪些 module、哪些公开接口、顺序、失败处理
    - 时序图：调用方 → service → module；参与者命名与粒度要求同 §4.4.1（调用方抽象为「调用方」、本 service 不拆内部类、module 用模块名）
  - `### N.2 异常与 HTTP 响应映射` —— 列出该 HTTP 接口承诺的失败响应及其转换规则：

    | 异常类型或入口拒绝原因 | 触发条件 | HTTP 状态码 | 响应体或响应头 |
    |---|---|---|---|

    - Backend Service 的公开 Python API 遵循 §4.4.1 的「Python 公开 API 的返回与异常约定」。
    - 模块或 Backend Service 抛出的公开异常由 HTTP 入口统一转换；参数校验、鉴权等入口自身产生的拒绝也写入此表。
    - 响应体或响应头引用对应的 OpenAPI 响应定义，说明本场景使用的稳定错误标识、重定向地址等约定。
    - 意外故障沿用统一的 HTTP 500 处理，引用公共处理规则即可。
- 覆盖要求：契约中每个 operation 有且仅有一节；`operationId` 在契约、README 端点清单、本节标题三处一致

#### 5.4.2 模板

````markdown
# <Service> External API

> 实现说明书。HTTP 契约见同目录 `openapi.external.yaml`；
> 本文只写契约之外的实现信息，不重复请求 / 响应字段定义。

## 1. <operationId>

- 契约：`openapi.external.yaml` → `<METHOD> <path>`
- 实现：`src/backend/<service_name>/<file>.py::<函数>`

### 1.1 实现方案

<实现步骤、关键规格、参数校验、并发 / 限流；
调用了哪些 module、哪些公开接口、顺序、失败处理>

```mermaid
sequenceDiagram
    participant Caller as 调用方
    participant Svc as <service_name>
    participant M1 as <module_a>
    participant M2 as <module_b>

    Caller->>Svc: <METHOD> <path>
    Svc->>M1: <公开接口>
    M1-->>Svc: <返回>
    Svc->>M2: <公开接口>
    M2-->>Svc: <返回>
    Svc-->>Caller: <响应>
```

### 1.2 异常与 HTTP 响应映射

| 异常类型或入口拒绝原因 | 触发条件 | HTTP 状态码 | 响应体或响应头 |
|---|---|---|---|
| `<ExceptionName>` | <异常触发条件> | <实际状态码> | <对应 OpenAPI 响应定义及稳定错误标识或响应头> |
| <入口拒绝原因> | <参数校验或鉴权等触发条件> | <实际状态码> | <对应 OpenAPI 响应定义及稳定错误标识或响应头> |

意外故障沿用统一的 HTTP 500 处理，见 <公共处理规则>。

## 2. <下一个 operationId>

<同上>
````

`api.internal.md` 结构相同，标题改为 `# <Service> Internal API`，契约文件换成 `openapi.internal.yaml`。
