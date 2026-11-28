"""CLI 测试使用的完整 Markdown 用例。"""

CASE_BODY = """# SPEC-001：保存并重新查看

## 1 前置条件

- 环境与入口：dev 页面中的记录列表
- 输入与样本：名称为 sample 的独立记录
- 数据准备：确认列表中不存在该名称的记录

## 2 操作步骤

1. 保存记录
2. 重新打开记录列表

## 3 预期结果与判定

| 验证点 | 预期结果 | 判定方式 |
|---|---|---|
| 保存结果 | 包含新保存的记录 | 查看记录列表中的名称 |

## 4 清理

1. 删除本轮创建的记录
"""


def write_case(directory, spec_id="SPEC-001", body=CASE_BODY):
    path = directory / "e2e-cases" / spec_id / "case.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.replace("SPEC-001", spec_id), encoding="utf-8")
    return path
