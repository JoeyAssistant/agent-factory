# Browser Reference

> 浏览器通道的操作手册。所有 agent（PM / QA / developer / qa-diagnosis / patrol）操作浏览器前先读本文。
> 本文定义 Playwright CLI 的使用、通道核验与会话清理规则；项目页面地址、业务操作与选择器留在项目验证资产里。

## 0 常量与执行入口

全文只在这一处定义，其余各处直接引用，不重复赋值。

| 常量 | 值 | 含义 | 用在 |
|---|---|---|---|
| `CDP_PORT` | `9222` | 调试端口。本机模式由 agent 传给浏览器，远程模式由用户传给浏览器，隧道两端也用同一个值 | 1.2 检查端口、2.4 起浏览器、2.5 建反向隧道 |
| `PLAYWRIGHT_CLI_VERSION` | `0.1.25` | 已实测的 `@playwright/cli` 版本；安装时替换为此值 | 0.2 工具准备 |

profile 目录不是常量，是规则算出来的，见 2.3 确定 profile 目录。

### 0.1 工具选择原则

PM、QA（当前承担 tester 的执行验收职责）及其他浏览器使用者，按以下顺序选择；项目验证 Skill 的脚本也遵守同一规则：

| 优先级 | 方式 | 使用要求 |
|---|---|---|
| 1 | Playwright CLI 原生命令 | 导航、快照、点击、填写、上传、截图、网络取证等已有命令直接复用，不再自写通用封装。 |
| 2 | 同一 CLI 会话的 `run-code` / `run-code --filename` | 多步骤业务流程、等待、复杂定位与业务断言可用 Playwright API 编写，复用 CLI 已连接的 `page`；不在代码中重新连接或启动浏览器。 |
| 3 | 独立 Playwright SDK / 测试 runner | 只有前两种方式无法满足具体要求，或已有完整 runner 能力确有必要时使用；记录缺少的能力及实际验证结果，不以「已有 Python 脚本」作为继续使用的理由。 |

临时交互使用本次快照的元素引用，页面变化后重新取得；长期复用脚本使用稳定的 role、label、test id 等定位，不保存 `e17`、`f1e3` 等当次编号。稳定流程可以合并为一次 `run-code`，避免每一步都交给 LLM 重新判断。项目预期由场景文件传入，不修改预期来迁就实现。

### 0.2 工具准备

先运行 `playwright-cli --version`，与 §0 表中版本核对，再按需查 `playwright-cli --help <command>`。缺失或版本不符时，优先使用项目固定版本的安装；需要安装时使用：

```bash
npm install -g @playwright/cli@<PLAYWRIGHT_CLI_VERSION>
playwright-cli --version
```

需要 Node.js 20 或更高版本。实际能力以固定版本的 `--help` 为准，不混用旧 alpha 命令或其他版本文档；不能把 `npx playwright test` 当作这里的 `playwright-cli`。安装失败记录原因，不静默切回 SDK。CLI 连接已有 Chrome 时，无需另行下载浏览器。

### 0.3 指定会话、核验身份与清理

1. 按 §1.2、§1.3 被动检测既有 CDP；只有确实无通道时才按 §2 建立，不用 `open` 自动启动另一个浏览器代替既有通道。
2. 选择本任务独有的命名会话（如 `pm-feature-<NNN>`、`qa-feature-<NNN>-round-<N>`），后续每条命令都带同一 `-s=<session>`。CLI 命令在 feature worktree 执行，核对前端与 backend 来自本次工作区。

```bash
playwright-cli -s=<session> attach --cdp=http://127.0.0.1:<CDP_PORT>
playwright-cli -s=<session> tab-list
playwright-cli -s=<session> run-code --filename=<身份核验脚本绝对路径>
```

3. 身份核验脚本在此 CLI 会话内按 §1.4 新建 `chrome://version` 检查页，核验后按 §1.5 关闭。下面是可复用的 `run-code` 文件内容，替换 `<profile>` 与 `<CDP_PORT>` 后使用；输入取本项目配置及 §0 / §2.3，不从当前浏览器身份反推预期：

```javascript
async page => {
  const expectedProfile = '<profile>';
  const expectedPort = Number('<CDP_PORT>');
  const check = await page.context().newPage();
  try {
    await check.goto('chrome://version', { timeout: 10000 });
    const actual = await check.evaluate(() => ({
      userAgent: navigator.userAgent,
      profilePath: document.querySelector('#profile_path')?.textContent?.trim(),
      commandLine: document.querySelector('#command_line')?.textContent?.trim()
    }));
    if (!/Chrome\/|Chromium\//i.test(actual.userAgent) || /headless/i.test(actual.userAgent)
        || !actual.profilePath || !actual.commandLine)
      throw new Error('浏览器身份字段不完整或不是有界面 Chrome');
    const segments = actual.profilePath.replace(/\\/g, '/').split('/');
    const windows = actual.profilePath.includes('\\') || /^[a-z]:\//i.test(actual.profilePath);
    const matches = windows
      ? segments.some(s => s.toLowerCase() === expectedProfile.toLowerCase())
      : segments.includes(expectedProfile);
    const ports = [...actual.commandLine.matchAll(/(?:^|\s)["']?--remote-debugging-port(?:=|\s+)["']?(\d+)(?=[\s"']|$)/g)]
      .map(m => Number(m[1]));
    if (!matches || /(?:^|\s)["']?--headless(?:[=\s"']|$)/i.test(actual.commandLine)
        || ports.length !== 1 || ports[0] !== expectedPort)
      throw new Error('浏览器 profile、端口或有界面要求不符');
    return actual;
  } finally {
    await check.close();
  }
}
```

4. 核验通过后才新建业务测试页，记录本任务创建的页面及弹页；所有操作、断言与取证使用同一会话。切换 CDP、重新 attach 或 daemon 重建后，重新核验并确认标签归属；不能用独立 `agent-factory browser check` 的结果替代此会话的核验。

```bash
playwright-cli -s=<session> tab-new <本次工作区页面URL>
playwright-cli -s=<session> snapshot
playwright-cli -s=<session> run-code --filename=<业务操作与断言脚本绝对路径>
playwright-cli -s=<session> screenshot --filename=<本轮证据文件绝对路径>
```

5. pass / fail / 中断均先保存证据并清理场景数据，再关闭本任务创建的标签及确认归属的弹页，最后 `playwright-cli -s=<session> detach`。CLI 不提供 `BrowserSession` 的自动页面清理保证，项目方法须使用 `finally` 或等效兜底；不关闭用户已有页面，不调用 `close-all` / `kill-all`。共享 CDP 的命名会话仍共享浏览器数据与部分状态，动态操作继续受 E2E 锁约束，不并行运行多个控制器。

SDK 确有必要时，独立 Python 脚本继续使用 `agent_factory.browser.BrowserSession` 核验连接与清理页面，不自行 `launch`、另连未经核验的 CDP 或回退到无头浏览器。CLI 与 SDK 是两种执行路径，不要求 CLI 经过 Python 类。

### 0.4 断言、证据与效率

- **断言明确失败**：`eval` 返回 `false` 仍可能 exit 0；业务断言不满足须抛出错误或由明确的判定器返回失败。等待用场景规定的完成条件和超时，不用固定 sleep；保留首次失败，不靠重跑成功覆盖。
- **及时取证**：按场景要求在关键状态截图，复杂交互可启停 `tracing-start` / `tracing-stop`。API 证据优先用 `requests` 定位请求，再用 `request` / `response-body` 保存实际方法、URL、状态码与正文；只有请求列表或成功提示不足以证明业务结果。实际文件写到 PM 指定的本轮证据目录，不留在 CLI 默认输出目录后漏报或被清理。
- **远程文件核实内容**：agent 与 Chrome 不在同一机器时，上传验证实际读取或提交的内容，下载验证可访问文件的落盘位置与内容；文件名或命令成功不等于传输成功。能力不足先核实 CLI 的 `run-code` 或 runner，不能悄悄把下载验收改成直接 HTTP 获取文件。
- **维护项目方法**：首次使用本轮相关的旧浏览器方法前，按上述优先级改造，并更新项目 Skill 的入口、依赖、调用示例和清理说明。保留业务操作、判据和产物要求；只迁移本轮适用方法及其必要依赖。改造后实际运行，记录方法路径、CLI 版本、调用与产物；下一角色复用同一版本。具体维护与交接职责见 PM §3.3.4.4、QA §4。

以上是操作规范和会话内核验，不能阻止持有任意 shell / 写权限的进程绕过。独立的执行记录与验收校验 CLI 尚未提供，不声称已经实现自动验收门禁。

## 1 检测通道

按 §0.3 在实际操作的 CLI 会话中完成以下检查，复用项目已验证的核验脚本；失败时按原因处理。

### 1.1 全局流程

```mermaid
flowchart TD
    S0(["开始"]) --> S1

    S1["<b>1.2 检查端口有无响应</b><br/>GET 127.0.0.1:&lt;CDP_PORT&gt;/json/version"]
    S1 --> R1{"连接结果?"}
    R1 -->|连接被拒| F1["<b>无通道</b><br/>转 2 建立通道"]
    R1 -->|连上但无响应| F1b["<b>隧道在、浏览器未起</b><br/>转 2.4 起浏览器"]
    R1 -->|返回 JSON| S2

    S2["<b>1.3 检查浏览器标记</b><br/>读 User-Agent / Browser"]
    S2 --> R2{"字段有效且无 Headless 标记?"}
    R2 -->|否| F2["<b>连错对象</b><br/>停，报用户"]
    R2 -->|是| S3

    S3["<b>1.4 检查 profile 与启动参数</b><br/>新标签页打开 chrome://version<br/>读 Profile Path / Command Line"]
    S3 --> R3{"本项目 profile、正确调试端口<br/>且无 --headless?"}
    R3 -->|否| F3["<b>连错身份</b><br/>停，报用户"]
    R3 -->|是| S4

    S4["<b>1.5 关闭检查标签页</b>"]
    S4 --> OK["<b>通道可用</b>"]
```

| 节 | 检查什么 | 通过 → | 不通过 → |
|---|---|---|---|
| 1.2 | 端口上有没有东西活着 | 1.3 | 连接被拒→2 建立通道<br>连上无响应→2.4 起浏览器 |
| 1.3 | 是不是无头浏览器 | 1.4 | 停，报用户 |
| 1.4 | 加载的是不是本项目 profile | 1.5 | 停，报用户 |
| 1.5 | —— | 通道可用 | —— |

全局约束：

| # | 约束 |
|---|---|
| 1 | 任何一步判错都停并报用户：不换端口、不重启浏览器、不忽略继续 |
| 2 | 1.2、1.3 被动（一次 HTTP GET），1.4 主动（开标签页）；先被动排除错误对象，不在别人的浏览器上留痕迹 |

### 1.2 检查端口有无响应

| 项 | 内容 |
|---|---|
| 动作 | `GET http://127.0.0.1:<CDP_PORT>/json/version` |
| 判据 | 返回 JSON |
| 判据分支 | 返回 JSON → 通过，进 1.3<br>连接被拒（无人监听）→ 无通道，转 2 建立通道<br>连上但对方立即关闭（无响应）→ 隧道在但转发目标未起，转 2.4 起浏览器 |
| 三种结果的成因 | 连接被拒 = 没有隧道；连上无响应 = 隧道在但浏览器没开端口；返回 JSON = 两端都活 |
| 端口 | 用 `CDP_PORT`（见 0 常量），本机与远程两种模式相同，不做扫描 |
| 边界 | 本步只判连接结果；是不是无头留给 1.3，是什么身份留给 1.4 |

### 1.3 检查是不是无头浏览器

| 项 | 内容 |
|---|---|
| 动作 | 读 1.2 响应里的 `User-Agent` 与 `Browser` |
| 判据 | `User-Agent` 是 Chrome / Chromium 且不含 Headless 标记，`Browser` 也不含 Headless 标记 |
| 判据分支 | 含 Headless → 无头浏览器 → 停，报用户<br>字段缺失或不符 → 无法核验 → 停，报用户<br>满足 → 进 1.4，继续核实实际启动参数 |

### 1.4 检查 profile 与启动参数

| 项 | 内容 |
|---|---|
| 动作 | 新标签页打开 `chrome://version`，读 `Profile Path` / `Command Line` |
| 判据 | `Profile Path` 含按 2.3 规则算出的目录段；`Command Line` 带唯一的 `--remote-debugging-port=<CDP_PORT>`，且不含 `--headless`（包括 `--headless=new` 等形式） |
| 判据分支 | 全部满足 → 通过，进 1.5<br>无头、任一不符或字段读不到 → 停，报用户 |
| 两个字段都看 | 只看 `Profile Path` 能证明身份对，但证明不了调试端口来自这个 profile——Chrome ≥136 在默认目录下静默忽略端口，身份看着对、端口其实来自别处 |
| 路径比对 | 按路径段，不按后缀：`\` 全换成 `/` → 按 `/` 切段 → 判断含 2.3 算出的目录名 → Windows 忽略大小写 |
| 目录关系 | `--user-data-dir` 指父目录，`Profile Path` 报的是其下的 `Default` 子目录 |
| 取命令行 | 走 `chrome://version` 页面；不用 `Browser.getBrowserCommandLine`——该 CDP 方法需 `--enable-automation`，普通启动拿不到，会报错 |

```
--user-data-dir=<浏览器用户数据目录>
Profile Path     <浏览器用户数据目录>/Default
```

### 1.5 关闭检查标签页

| 项 | 内容 |
|---|---|
| 动作 | 关闭 1.4 打开的标签页 |
| 判据 | 该标签页已关闭 |
| 判据分支 | 已关闭 → 通道可用<br>未关闭 → 报用户；不影响通道可用性，但须说明残留 |
| 边界 | 不关用户原有标签、不导航用户当前页 |

## 2 建立通道

仅在 §1 判定无通道时建立。检测到无头浏览器或身份不符时停止并报告，不自行替换或重启。

### 2.1 全局流程

```mermaid
flowchart TD
    S0(["开始：1 检测通道判定无可用通道"]) --> S1

    S1["<b>2.2 检查本地能否启动带图形界面的浏览器</b>"]
    S1 --> R1{"支持?"}

    R1 -->|是，本机模式| S2
    R1 -->|否，远程模式| S2

    S2["<b>2.3 确定 profile 目录</b><br/>chrome-agent-&lt;project&gt;"]
    S2 --> S3

    S3["<b>2.4 检查浏览器启动与身份绑定</b><br/>带该目录 + 调试端口 CDP_PORT"]
    S3 --> R3{"本机模式?"}

    R3 -->|是| S5
    R3 -->|否| S4["<b>2.5 建反向隧道</b><br/>浏览器侧 → agent 侧"]
    S4 --> S5

    S5["<b>2.6 回到 1 检测通道复检</b>"]
    S5 --> R5{"检测四步全部通过?"}
    R5 -->|否| F5["<b>通道不可用</b><br/>停，报用户"]
    R5 -->|是| OK["<b>通道可用</b>"]
```

| 节 | 做什么 | 通过 → | 不通过 → |
|---|---|---|---|
| 2.2 | 本地能否启动带图形界面的浏览器：支持→本机，不支持→远程 | 2.3 | —— |
| 2.3 | 算出 profile 目录名（本机/远程相同，校验统一在 1.4） | 2.4 | —— |
| 2.4 | 带该目录与调试端口启动，确认身份已绑定 | 2.5（远程）/ 2.6（本机） | 停，报用户 |
| 2.5 | 仅远程；浏览器侧建反向隧道 | 2.6 | 停，报用户 |
| 2.6 | 回到 1 检测通道重走一遍 | 通道可用 | 停，报用户 |

全局约束：

| # | 约束 |
|---|---|
| 1 | 任何一步不通过都停并报用户：不换端口、不杀占用者、不重复建、不跳过 |
| 2 | 2.2、2.3 是判定，2.4、2.5 才动环境；先判定，再动手 |

### 2.2 检查本地能否启动带图形界面的浏览器

| 项 | 内容 |
|---|---|
| 判据 | 本地能否启动带图形界面的浏览器 |
| 判据分支 | 支持 → 本机模式<br>不支持 → 远程模式 |
| 产出 | 本机模式或远程模式，进 2.3 |

### 2.3 确定 profile 目录

| 项 | 内容 |
|---|---|
| 规则 | `chrome-agent-<project>`，`<project>` = 项目主仓目录名，不用 feature worktree 目录名；配置 `profile` 有值时直接用它 |
| 根目录 | Windows `%LOCALAPPDATA%`<br>macOS `~/Library/Application Support`<br>Linux `~/.config` |
| 禁止 | 不得用 Chrome 默认目录——≥136 在默认目录下静默忽略调试端口，端口不监听也不报错 |
| 产出 | 目录名，进 2.4 |

### 2.4 检查浏览器启动与身份绑定

| 项 | 内容 |
|---|---|
| 必带参数 | `--user-data-dir=<2.3 算出的目录>` 固定身份<br>`--remote-debugging-port=<CDP_PORT>` 开调试端口 |
| 谁起 | 本机：agent<br>远程：用户 |
| 本机判据 | 进程存在且 `CDP_PORT` 有响应（须设超时）；满足 → 进 2.6，不满足 → 停，报用户 |
| 远程判据 | agent 侧无判据——浏览器与隧道都在用户机器，agent 看不到。本步只交付指令，能否用由 2.6 判定 |
| 远程不采信口头确认 | 用户说"已启动"不等于端口已开，实测出现过命令执行了但端口未监听的情况；一律以 2.6 的探测结果为准 |
| 端口被占 | 停，报用户，不杀占用者 |
| 本机补充 | 起前确认 `CDP_PORT` 空闲；目录不存在则创建<br>首次用该 profile 是空身份，需要登录就按页面提示登录一次<br>任务结束由 agent 关闭进程、删除临时 profile（长期身份除外） |
| 远程补充 | `--` 开头的参数须用 `&` 调用符，否则 PowerShell 把 `--` 当运算符报错<br>通道不通只给动作与判据，由用户执行，不代为关闭、不代为重启 |

本机：

```bash
<chrome> --user-data-dir=<2.3 目录> --remote-debugging-port=<CDP_PORT>
```

远程：

```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=<CDP_PORT> `
  --user-data-dir="$env:LOCALAPPDATA\chrome-agent-<project>"
```

### 2.5 建反向隧道

| 项 | 内容 |
|---|---|
| 适用 | 仅远程模式。调试端口只绑浏览器所在机器的回环地址，agent 的 `127.0.0.1` 到不了对端 |
| 谁建 | 浏览器侧（人） |
| 动作 | 连 agent 所在机器时建立反向隧道 |
| 判据 | `CDP_PORT` 上出现监听 |
| 判据分支 | 有监听 → 通过，进 2.6<br>无监听 → 停，报用户；不换端口、不杀占用者 |
| 为什么不用"隧道进程存在" | `ssh -R` 的客户端跑在浏览器侧，agent 侧看不到该进程；agent 能看到的只有监听是否出现 |
| 约束 | 两端都用 `CDP_PORT`（见 0 常量），端口号相同便于对照<br>浏览器侧调试端口不进局域网，agent 侧也只绑回环 |

```mermaid
flowchart LR
    A["agent<br/>127.0.0.1:CDP_PORT"] -->|"TCP 连接"| B["agent 所在机器<br/>sshd 监听 CDP_PORT"]
    B ==>|"反向隧道"| C["浏览器所在机器<br/>Chrome 监听 CDP_PORT"]
    C --> D["profile<br/>决定身份"]
```

```bash
ssh -N -o ExitOnForwardFailure=yes -R <CDP_PORT>:127.0.0.1:<CDP_PORT> <agent-user>@<agent-host>
```

### 2.6 回到检测通道复检

| 项 | 内容 |
|---|---|
| 动作 | 回到 1 检测通道，重走 1.2 检查端口有无响应 → 1.3 检查是不是无头浏览器 → 1.4 检查 profile 与启动参数 → 1.5 关闭检查标签页 |
| 判据 | 1 检测通道四步全部通过 |
| 判据分支 | 全部通过 → 通道可用<br>任一不通过 → 停，报用户；不重复建、不跳过 |
