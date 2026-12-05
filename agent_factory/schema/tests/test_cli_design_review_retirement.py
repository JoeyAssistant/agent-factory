"""下线设计评审后，正常审批可用且历史执行记录可追溯。"""
import json
from pathlib import Path
import subprocess

from click.testing import CliRunner
import pytest

from agent_factory.cli import main
from agent_factory.cli.common import dump_yaml, load_yaml
from agent_factory.schema.tests.case_samples import write_case


@pytest.fixture
def feature_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / ".features" / "001-example"
    directory.mkdir(parents=True)
    path = directory / "FEATURE.yaml"
    dump_yaml(path, {
        "id": 1, "title": "001-example", "user_input": "保存后能够再次查看",
        "spec": {"records": {"functions": [
            {"id": "SPEC-001", "description": "保存后重新打开仍可查看记录"},
        ]}},
        "e2e_test_cases": [{
            "id": "E2E-001", "spec_refs": ["SPEC-001"], "name": "保存并重新查看",
            "precondition": "独立空记录库", "inputs": {"name": "sample"},
            "steps": ["保存记录", "重新打开并查询"],
            "observations": [{"check": "查询结果", "expect": "包含新保存的记录"}],
            "cleanup": ["删除本轮创建的记录"],
        }],
    })
    index = directory.parent / "index.yaml"
    dump_yaml(index, {"features": [{
        "id": 1, "title": "001-example", "status": "designing", "priority": "P2",
    }]})
    write_case(directory)
    return CliRunner(), path, index


def historical_review(result, mode):
    record = {
        "id": 1, "agent": "qa-design-review" if mode == "dedicated" else "qa",
        "basis_digest": "a" * 64, "task": "已下线的设计评审",
        "dispatched_at": "2026-11-25T04:55:27Z", "result": result,
        "duration_s": 321 if result else None,
    }
    if mode == "legacy":
        record["qa_mode"] = "e2e-design-review"
    return record


@pytest.mark.parametrize("mode,result", [("none", None)] + [
    (mode, result) for mode in ("dedicated", "legacy")
    for result in (None, "fail", "pass", "interrupted")
])
def test_approve_does_not_require_review_or_matching_historical_basis(feature_project, mode, result):
    runner, path, index = feature_project
    if mode != "none":
        data = load_yaml(path)
        data["subagent_runs"] = [historical_review(result, mode)]
        dump_yaml(path, data)
    before = path.read_bytes()
    response = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
    assert response.exit_code == 0, response.output
    assert load_yaml(index)["features"][0]["status"] == "approved"
    assert path.read_bytes() == before


@pytest.mark.parametrize("args", [
    ["--agent", "qa-design-review"],
    ["--agent", "tester", "--qa-mode", "e2e-design-review"],
])
def test_retired_dispatch_is_rejected_without_writing(feature_project, args):
    runner, path, index = feature_project
    before = path.read_bytes(), index.read_bytes()
    response = runner.invoke(main, ["feature", "run", "start", "1", *args, "--task", "设计评审"])
    assert response.exit_code == 4, response.output
    assert (path.read_bytes(), index.read_bytes()) == before


@pytest.mark.parametrize("mode", ["dedicated", "legacy"])
def test_historical_records_remain_readable_and_normal_dispatch_works(feature_project, mode):
    runner, path, _ = feature_project
    record = historical_review("fail", mode)
    data = load_yaml(path)
    data["subagent_runs"] = [record]
    dump_yaml(path, data)
    for output_format in ("json", "yaml", "markdown"):
        response = runner.invoke(main, ["feature", "show", "1", "--format", output_format])
        assert response.exit_code == 0, response.output
        assert record["agent"] in response.output
    response = runner.invoke(main, ["feature", "run", "start", "1", "--agent", "tester",
                                    "--qa-mode", "acceptance", "--task", "验收全部用例"])
    assert response.exit_code == 0, response.output
    assert json.loads(response.output)["id"] == 2
    assert load_yaml(path)["subagent_runs"][0]["basis_digest"] == record["basis_digest"]
    assert load_yaml(path)["subagent_runs"][0]["result"] == "fail"


@pytest.mark.parametrize("mode", ["dedicated", "legacy"])
def test_pending_historical_result_can_be_recorded_after_basis_changed(feature_project, mode):
    runner, path, _ = feature_project
    data = load_yaml(path)
    data["subagent_runs"] = [historical_review(None, mode)]
    dump_yaml(path, data)
    response = runner.invoke(main, ["feature", "run", "finish", "1", "1",
                                    "--result", "pass", "--duration-s", "45"])
    assert response.exit_code == 0, response.output
    assert load_yaml(path)["subagent_runs"][0]["duration_s"] == 45


@pytest.mark.parametrize("missing", ["spec-id", "case", "steps", "judgement", "cleanup"])
def test_design_validation_still_blocks_incomplete_feature(feature_project, missing):
    runner, path, index = feature_project
    data = load_yaml(path)
    case = path.parent / "e2e-cases" / "SPEC-001" / "case.md"
    if missing == "spec-id":
        data["spec"]["records"]["functions"][0].pop("id")
    elif missing == "case":
        case.unlink()
    else:
        heading = {"steps": "2 操作步骤", "judgement": "3 预期结果与判定", "cleanup": "4 清理"}[missing]
        case.write_text(case.read_text().replace(f"## {heading}", ""))
    dump_yaml(path, data)
    before = path.read_bytes(), index.read_bytes()
    response = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
    assert response.exit_code == 1, response.output
    assert (path.read_bytes(), index.read_bytes()) == before


def test_deployment_preserves_project_roles_and_config(tmp_path):
    root = Path(__file__).resolve().parents[3]
    target = tmp_path / "project"
    agents = target / ".claude" / "agents"
    agents.mkdir(parents=True)
    (target / ".git").mkdir()
    project_roles = [agents / f"{role}.md" for role in ("qa-design-review", "qa-ut", "qa-e2e")]
    for asset in project_roles:
        asset.write_text("project role prompt")
    config = agents / "agent-factory.yaml"
    config.write_text("base_branch: origin/custom\n")
    response = subprocess.run(["bash", str(root / "script/init-project.sh"), str(target)],
                              capture_output=True, text=True)
    assert response.returncode == 0, response.stdout + response.stderr
    assert all(asset.read_text() == "project role prompt" for asset in project_roles)
    for role in ("agent-pm", "developer", "tester"):
        assert (agents / f"{role}.md").is_file()
    assert config.read_text() == "base_branch: origin/custom\n"


def test_new_deployment_omits_retired_static_and_poc_roles(tmp_path):
    root = Path(__file__).resolve().parents[3]
    target = tmp_path / "project"
    target.mkdir()
    (target / ".git").mkdir()
    response = subprocess.run(["bash", str(root / "script/init-project.sh"), str(target)],
                              capture_output=True, text=True)
    assert response.returncode == 0, response.stdout + response.stderr
    agents = target / ".claude" / "agents"
    assert (agents / "tester.md").is_file()
    assert not (agents / "qa-static.md").exists()
    assert not (root / "qa-static.md").exists()
    assert not (agents / "poc.md").exists()
    assert not (root / "poc.md").exists()
