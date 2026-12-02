"""新 Markdown 用例的状态校验、摘要隔离与历史读取兼容。"""
from click.testing import CliRunner
import pytest

from agent_factory.cli import main
from agent_factory.cli.common import dump_yaml, load_yaml
from agent_factory.report import acceptance_basis_digest
from agent_factory.schema.feature import Feature
from agent_factory.schema.tests.case_samples import CASE_BODY, write_case


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / ".features" / "001-example"
    directory.mkdir(parents=True)
    data = {"id": 1, "title": "001-example", "user_input": "保存并查看记录",
            "spec": {"records": {"functions": [
                {"id": "SPEC-001", "description": "保存并查看记录"},
                {"id": "SPEC-002", "description": "删除记录"}]}}}
    dump_yaml(directory / "FEATURE.yaml", data)
    dump_yaml(directory.parent / "index.yaml", {"features": [
        {"id": 1, "title": "001-example", "status": "designing", "priority": "P2"}]})
    write_case(directory)
    write_case(directory, "SPEC-002")
    return directory, data, CliRunner()


def approve(runner):
    return runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])


@pytest.mark.parametrize("mutation", ["missing", "empty", "wrong-id", "no-input",
                                      "no-steps", "empty-expectation", "placeholder"])
def test_incomplete_case_blocks_transition_without_changing_state(project, mutation):
    directory, _, runner = project
    case = directory / "e2e-cases" / "SPEC-002" / "case.md"
    body = case.read_text()
    if mutation == "missing":
        case.unlink()
    else:
        replacements = {
            "empty": "",
            "wrong-id": body.replace("# SPEC-002：", "# SPEC-999："),
            "no-input": body.replace("- 输入与样本：名称为 sample 的独立记录", ""),
            "no-steps": body.replace("1. 保存记录\n2. 重新打开记录列表", ""),
            "empty-expectation": body.replace("包含新保存的记录", ""),
            "placeholder": body.replace("包含新保存的记录", "<具体值或可观察状态>"),
        }
        case.write_text(replacements[mutation])
    path = directory / "FEATURE.yaml"
    index = directory.parent / "index.yaml"
    before = path.read_bytes(), index.read_bytes()
    response = approve(runner)
    assert response.exit_code == 1, response.output
    assert "SPEC-002" in response.output
    assert (path.read_bytes(), index.read_bytes()) == before


def test_complete_cases_approve_without_yaml_cases_or_review(project):
    directory, _, runner = project
    response = approve(runner)
    assert response.exit_code == 0, response.output
    assert load_yaml(directory.parent / "index.yaml")["features"][0]["status"] == "approved"
    assert "e2e_test_cases" not in load_yaml(directory / "FEATURE.yaml")


def test_basis_changes_with_case_and_ignores_results_evidence_and_runs(project):
    directory, data, runner = project
    command = ["feature", "report", "basis", "1"]
    original = runner.invoke(main, command)
    assert original.exit_code == 0, original.output
    case = directory / "e2e-cases" / "SPEC-001" / "case.md"
    case.write_text(CASE_BODY.replace("包含新保存的记录", "返回新保存记录的完整内容"))
    changed = runner.invoke(main, command)
    assert changed.exit_code == 0 and changed.output != original.output
    round_dir = case.parent / "round-1"
    (round_dir / "evidence").mkdir(parents=True)
    (round_dir / "result.md").write_text("PASS")
    (round_dir / "evidence" / "response.json").write_text('{"result": "ok"}')
    data["subagent_runs"] = [{"id": 1, "agent": "tester", "task": "验收用例",
                              "dispatched_at": "2026-11-26T06:00:00Z"}]
    dump_yaml(directory / "FEATURE.yaml", Feature.model_validate(data))
    unchanged = runner.invoke(main, command)
    assert unchanged.exit_code == 0 and unchanged.output == changed.output


def test_basis_fails_for_missing_new_case(project):
    directory, _, runner = project
    (directory / "e2e-cases" / "SPEC-002" / "case.md").unlink()
    response = runner.invoke(main, ["feature", "report", "basis", "1"])
    assert response.exit_code == 1 and "SPEC-002" in response.output


def test_legacy_yaml_basis_remains_stable_without_new_case_directory(tmp_path):
    legacy = {"spec": {"records": {"functions": ["既有规格"]}},
              "e2e_test_cases": [{"name": "保存", "precondition": "空列表",
                                  "steps": ["保存"], "observations": [
                                      {"check": "列表", "expect": "记录存在"}]}]}
    assert acceptance_basis_digest(legacy, tmp_path) == acceptance_basis_digest(legacy)


def test_historical_discussion_cases_do_not_switch_yaml_basis(tmp_path):
    legacy = {"spec": {"records": {"functions": [
        {"id": "SPEC-001", "description": "保存记录"}]}},
        "e2e_test_cases": [{"id": "E2E-001", "spec_refs": ["SPEC-001"],
            "name": "保存", "precondition": "空列表", "steps": ["保存"],
            "observations": [{"check": "列表", "expect": "记录存在"}], "cleanup": "N/A"}]}
    (tmp_path / "e2e-cases").mkdir()
    (tmp_path / "e2e-cases" / "case-01-discussion.md").write_text("历史讨论稿")
    assert acceptance_basis_digest(legacy, tmp_path) == acceptance_basis_digest(legacy)
