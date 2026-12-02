"""集中规格的准入、依据漂移和历史兼容。"""
import hashlib

from click.testing import CliRunner
import pytest

from agent_factory.cli import main
from agent_factory.cli.common import dump_yaml, load_yaml
from agent_factory.report import acceptance_basis_digest


SCENARIO = """## SPEC-001：保存并重新查看记录

### 1 场景与目标

用户在记录页面保存一条记录，重新进入时仍能查看该记录。

### 2 前置条件

- 环境与入口：dev 的记录页面
- 输入与准备：名称为 sample 的独立记录；确认列表没有同名记录

### 3 操作步骤

1. 填写 sample 并保存
2. 重新打开记录列表

### 4 预期结果与判定

| 验证点 | 预期结果 | 判定方式 |
|---|---|---|
| 保存结果 | 记录列表包含 sample | 查看记录列表 |

### 5 清理

1. 删除本次创建的记录
"""


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / ".features" / "001-example"
    directory.mkdir(parents=True)
    data = {"id": 1, "title": "001-example", "user_input": "保存记录"}
    dump_yaml(directory / "FEATURE.yaml", data)
    dump_yaml(directory.parent / "index.yaml", {"features": [
        {"id": 1, "title": "001-example", "status": "designing", "priority": "P2"}]})
    (directory / "SPEC.md").write_text("# 需求规格与验收设计\n\n" + SCENARIO, encoding="utf-8")
    return directory, data, CliRunner()


def test_spec_document_approves_and_show_reads_it(project):
    directory, _, runner = project
    response = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
    assert response.exit_code == 0, response.output
    assert load_yaml(directory.parent / "index.yaml")["features"][0]["status"] == "approved"
    response = runner.invoke(main, ["feature", "show", "1"])
    assert response.exit_code == 0, response.output
    assert "SPEC.md" in response.output and "记录列表包含 sample" in response.output
    stored = load_yaml(directory / "FEATURE.yaml")
    assert not stored.get("spec") and not stored.get("e2e_test_cases")


@pytest.mark.parametrize("mutation", [
    "missing", "empty", "no-scenarios", "bad-heading", "duplicate", "no-goal",
    "no-input", "no-steps", "empty-expectation", "no-cleanup", "placeholder",
])
def test_incomplete_spec_preserves_files_and_state(project, mutation):
    directory, _, runner = project
    path = directory / "SPEC.md"
    body = path.read_text()
    replacements = {
        "empty": "",
        "no-scenarios": "# 需求规格\n尚未设计\n",
        "bad-heading": body.replace("## SPEC-001：", "## SPEC-1："),
        "duplicate": body + "\n" + SCENARIO,
        "no-goal": body.replace("用户在记录页面保存一条记录，重新进入时仍能查看该记录。", ""),
        "no-input": body.replace("- 输入与准备：名称为 sample 的独立记录；确认列表没有同名记录", ""),
        "no-steps": body.replace("1. 填写 sample 并保存\n2. 重新打开记录列表", ""),
        "empty-expectation": body.replace("记录列表包含 sample", ""),
        "no-cleanup": body.replace("1. 删除本次创建的记录", ""),
        "placeholder": body.replace("记录列表包含 sample", "<具体结果>"),
    }
    if mutation == "missing":
        path.unlink()
    else:
        path.write_text(replacements[mutation], encoding="utf-8")
    files = [directory / "FEATURE.yaml", directory.parent / "index.yaml"]
    before = [item.read_bytes() for item in files]
    response = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
    assert response.exit_code == 1, response.output
    assert "SPEC" in response.output
    assert [item.read_bytes() for item in files] == before


def test_multiple_scenarios_and_no_cleanup_are_supported(project):
    directory, _, runner = project
    body = "# 需求规格\n\n" + SCENARIO.replace("1. 删除本次创建的记录", "无需清理")
    body += "\n" + SCENARIO.replace("SPEC-001", "SPEC-002")
    (directory / "SPEC.md").write_text(body, encoding="utf-8")
    response = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
    assert response.exit_code == 0, response.output


def test_basis_tracks_spec_document_and_ignores_execution_outputs(project):
    directory, data, runner = project
    command = ["feature", "report", "basis", "1"]
    original = runner.invoke(main, command)
    assert original.exit_code == 0, original.output
    assert original.output.strip() == hashlib.sha256((directory / "SPEC.md").read_bytes()).hexdigest()
    spec = directory / "SPEC.md"
    spec.write_text(spec.read_text().replace("记录列表包含 sample", "记录列表仅包含 sample"), encoding="utf-8")
    changed = runner.invoke(main, command)
    assert changed.exit_code == 0 and changed.output != original.output
    round_dir = directory / "e2e-cases" / "SPEC-001" / "round-1"
    (round_dir / "evidence").mkdir(parents=True)
    (round_dir / "result.md").write_text("PASS", encoding="utf-8")
    (round_dir / "evidence" / "response.json").write_text('{}', encoding="utf-8")
    data["subagent_runs"] = [{"id": 1, "agent": "tester", "task": "验收",
                              "dispatched_at": "2026-11-27T06:00:00Z"}]
    dump_yaml(directory / "FEATURE.yaml", data)
    unchanged = runner.invoke(main, command)
    assert unchanged.exit_code == 0 and unchanged.output == changed.output


def test_duplicate_yaml_design_cannot_be_approved(project):
    directory, data, runner = project
    data["spec"] = {"example": {"functions": [{"id": "SPEC-001", "description": "另一个口径"}]}}
    dump_yaml(directory / "FEATURE.yaml", data)
    response = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
    assert response.exit_code == 1 and "不得同时维护" in response.output


@pytest.mark.parametrize("field", ["spec.example", "e2e_test_cases"])
def test_yaml_design_write_rejected_when_spec_document_exists(project, field):
    directory, _, runner = project
    before = (directory / "FEATURE.yaml").read_bytes()
    source = directory / "temporary.yaml"
    source.write_text("[]", encoding="utf-8")
    response = runner.invoke(main, ["feature", "set", "1", field, "--file", str(source)])
    assert response.exit_code == 4 and "SPEC.md" in response.output
    assert (directory / "FEATURE.yaml").read_bytes() == before


def test_new_report_template_accepts_spec_digest_and_detects_drift(project):
    directory, data, runner = project
    digest = acceptance_basis_digest(data, directory)
    report = directory / "QA-REPORT.md"
    report.write_text(
        "# tester报告\n\n## 1 验收结论\n\n"
        f"- 规格与验收设计摘要：{digest}\n\n"
        "## 2 场景验收结果\n\nSPEC-001 PASS\n\n## 3 其他检查\n\n无\n",
        encoding="utf-8")
    response = runner.invoke(main, ["feature", "report", "render", "1"])
    assert response.exit_code == 0, response.output
    spec = directory / "SPEC.md"
    spec.write_text(spec.read_text().replace("记录列表包含 sample", "记录列表仅包含 sample"), encoding="utf-8")
    response = runner.invoke(main, ["feature", "report", "render", "1"])
    assert response.exit_code == 1 and "依据已变化" in response.output
