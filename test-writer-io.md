# test-writer 输入与输出

## 1 输入

PM 每次调度提供一份 YAML：

```yaml
repo: <主仓目录>
worktree: <绝对路径>               # 必填，PM 调度前须已创建
feature_directory: <主仓>/.features/<需求目录>/
feature: 12                        # 返回 JSON 的 feature_number 用
docs:                              # 必填。PM 已读过的项目资料入口（相对 worktree），writer 据此了解项目与所涉模块，不再自行探索
  - README.md
  - <本需求涉及的模块 / 前端目录说明文档>
context: |                         # 必填。PM 掌握的本需求背景与约束，writer 直接采用，不再自行收集
  <自由文本>
phase: E2E test development        # E2E test development | E2E test smoking
specs: [spec-001]                  # 本次处理的 spec 编号
# ── development 必填 ──
frontend_url: <PM 展示效果的前端页面地址；服务未运行时 null>
# ── smoking 必填 ──
spec_updates: <development 之后需求场景 spec的更新：spec 编号与内容；无则 null>
pending_resolution:                # 上一轮 pending_pm 逐项处理；首次为 []
  - item: <pending_pm 条目>
    action: fixed                  # fixed | spec_updated | deferred
```

- **worktree** 缺失或无法取得 HEAD 时不执行，按 §2 返回 `fail`
- **feature_directory** 下 `specs/spec-00N/spec.md` 为需求场景 spec，同目录 `e2e.md` 为 E2E 执行说明

## 2 输出

返回 JSON，字段定义如下：

| 字段 | 含义 |
|---|---|
| `status` | `complete` 本阶段任务完成；`fail` 未完成；E2E test smoking 未取到 E2E 锁时为 `lock_busy` |
| `lock_holder` | `lock_busy` 时必填：acquire 失败时 stderr 中的 holder 信息；其他状态为 `null` |
| `feature_number` / `phase` | 需求编号；本次阶段，值为 `E2E test development` 或 `E2E test smoking` |
| `locators` | 本阶段涉及需求场景的 locator 清单：需求场景、表达式 |
| `pending_pm` | 待 PM 确认项：`kind`（`spec-gap` 需求场景 spec缺失或含糊、`failure` 用例无法通过修正自身解决）、文件、spec 引用、观察到的现象、已采取的动作 |
| `duration_s` | 实测总耗时，整数秒；开始与返回前各执行 `date +%s` 相减，不估算 |
| `reason` | 失败原因及所需操作；完成时为 `null` |
| `commit_sha` | 完成时必填；失败时不返回 |
| `summary` | 完成时说明本次产物与运行结果（`npx playwright test --list` 收集数、套件运行结果与报告路径）；失败时说明进度 |

完成示例（E2E test development）：

```json
{
  "status": "complete",
  "feature_number": "012",
  "phase": "E2E test development",
  "locators": [
    { "scenario": "创建订单", "locator": "getByRole('button', { name: '新建订单' })" },
    { "scenario": "创建订单", "locator": "getByTestId('order-type')" }
  ],
  "pending_pm": [],
  "duration_s": 0,
  "reason": null,
  "commit_sha": "<commit hash>",
  "summary": "新增 test/e2e/orders/create-order.test.ts，扩展 fixtures.ts 登录态；npx playwright test --list 收集 7 条用例；未运行，待 E2E test smoking"
}
```
