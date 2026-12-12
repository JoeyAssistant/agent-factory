# E2E 执行说明模板

每个 `specs/spec-00N/e2e.md` 按以下三章编写。

````markdown
# spec-00N E2E 执行说明

## 运行

```bash
cd <worktree>
<前置命令：启动服务、准备数据，每行一条>
npx playwright test test/e2e/<功能>/<场景>.test.ts
```

报告：`<worktree>/playwright-report/index.html`

## 预期结果

| # | 验证内容 | 断言 |
|---|---|---|
| 1 | 页面展示<什么> | `<场景>.test.ts` › `预期结果 1`：`expect(<定位>).toHaveText(<文本>)` |
| 2 | `GET /api/…` 返回<什么> | 同上：`expect(<响应>.status()).toBe(<码>)` |
| 3 | <持久化结果> | 同上：`expect(<查询结果>).toEqual(<值>)` |

## 清理

```bash
<停止服务、删除测试产物、恢复外部状态，每行一条；无则写「无需清理」>
```
````
