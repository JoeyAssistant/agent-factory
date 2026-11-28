"""规格关联的写入完整性、既有文件读取与多规格 E2E 行为。"""
from copy import deepcopy

import pytest
import yaml
from click.testing import CliRunner
from pydantic import ValidationError

from agent_factory.cli import main
from agent_factory.schema.feature import Feature, acceptance_design_issues
from agent_factory.schema.tests.case_samples import write_case


def design():
    return {
        "id": 1, "title": "001-example", "user_input": "保存并重新查看记录",
        "spec": {
            "records": {"functions": [{"id": "SPEC-001", "description": "保存记录"}]},
            "frontend": {"functions": [{"id": "SPEC-002", "description": "刷新后仍可查看"}]},
        },
        "e2e_test_cases": [{
            "id": "E2E-001", "spec_refs": ["SPEC-001", "SPEC-002"],
            "name": "保存并刷新查看", "precondition": "空记录列表", "inputs": {"name": "示例记录"},
            "steps": ["填写并保存", "刷新并重新查看"],
            "observations": [{"check": "列表", "expect": "保存的记录仍在"}], "cleanup": "N/A",
        }],
    }


def setup_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / ".features" / "001-example"
    directory.mkdir(parents=True)
    (directory.parent / "index.yaml").write_text(yaml.safe_dump({"features": [
        {"id": 1, "title": "001-example", "status": "designing", "priority": "P2"}
    ]}))
    (directory / "FEATURE.yaml").write_text(yaml.safe_dump(design(), allow_unicode=True))
    write_case(directory, "SPEC-001")
    write_case(directory, "SPEC-002")
    return directory


def test_one_journey_covers_multiple_specs_and_render_preserves_ids(tmp_path, monkeypatch):
    directory = setup_project(tmp_path, monkeypatch)
    runner = CliRunner()
    cases_file = tmp_path / "cases.yaml"
    cases_file.write_text(yaml.safe_dump(design()["e2e_test_cases"], allow_unicode=True))
    result = runner.invoke(main, ["feature", "set", "1", "e2e_test_cases", "--file", str(cases_file)])
    assert result.exit_code == 0, result.output
    result = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
    assert result.exit_code == 0, result.output
    result = runner.invoke(main, ["feature", "show", "1"])
    assert result.exit_code == 0
    assert "E2E-001" in result.output and "SPEC-001, SPEC-002" in result.output
    data = yaml.safe_load((directory / "FEATURE.yaml").read_text())
    assert len(data["e2e_test_cases"]) == 1


@pytest.mark.parametrize("mutation", ["duplicate-spec", "duplicate-case", "unknown-ref", "duplicate-ref"])
def test_invalid_traceability_rejected(mutation):
    data = design()
    if mutation == "duplicate-spec":
        data["spec"]["frontend"]["functions"][0]["id"] = "SPEC-001"
    elif mutation == "duplicate-case":
        data["e2e_test_cases"].append(deepcopy(data["e2e_test_cases"][0]))
    elif mutation == "unknown-ref":
        data["e2e_test_cases"][0]["spec_refs"].append("SPEC-999")
    else:
        data["e2e_test_cases"][0]["spec_refs"].append("SPEC-001")
    with pytest.raises(ValidationError):
        Feature.model_validate(data)


def test_multiple_journeys_can_reference_same_spec():
    data = design()
    second = deepcopy(data["e2e_test_cases"][0])
    second["id"] = "E2E-002"
    data["e2e_test_cases"].append(second)
    assert acceptance_design_issues(Feature.model_validate(data)) == []


def test_legacy_design_readable_but_not_complete_new_design():
    data = design()
    data["spec"] = {"records": {"functions": ["既有规格"]}}
    case = data["e2e_test_cases"][0]
    case.pop("id")
    case.pop("spec_refs")
    feature = Feature.model_validate(data)
    assert feature.spec["records"].functions == ["既有规格"]
    assert acceptance_design_issues(feature)


@pytest.mark.parametrize("change", ["missing-id", "missing-refs", "empty-steps", "empty-observations", "unknown-ref"])
def test_bad_case_write_preserves_feature_file(tmp_path, monkeypatch, change):
    directory = setup_project(tmp_path, monkeypatch)
    source = directory / "FEATURE.yaml"
    before = source.read_bytes()
    cases = deepcopy(design()["e2e_test_cases"])
    case = cases[0]
    if change == "missing-id":
        case.pop("id")
    elif change == "missing-refs":
        case["spec_refs"] = []
    elif change == "empty-steps":
        case["steps"] = []
    elif change == "empty-observations":
        case["observations"] = []
    else:
        case["spec_refs"] = ["SPEC-999"]
    path = tmp_path / "cases.yaml"
    path.write_text(yaml.safe_dump(cases))
    result = CliRunner().invoke(main, ["feature", "set", "1", "e2e_test_cases", "--file", str(path)])
    assert result.exit_code == 1, result.output
    assert source.read_bytes() == before


def test_removing_referenced_spec_is_rejected_without_write(tmp_path, monkeypatch):
    directory = setup_project(tmp_path, monkeypatch)
    source = directory / "FEATURE.yaml"
    before = source.read_bytes()
    result = CliRunner().invoke(main, ["feature", "set", "1", "spec.records", "--remove"])
    assert result.exit_code == 1
    assert "unknown spec_refs" in result.output
    assert source.read_bytes() == before


def test_plain_spec_write_rejected_and_legacy_show_supported(tmp_path, monkeypatch):
    directory = setup_project(tmp_path, monkeypatch)
    path = tmp_path / "spec.yaml"
    path.write_text(yaml.safe_dump({"functions": ["没有稳定编号"]}))
    result = CliRunner().invoke(main, ["feature", "set", "1", "spec.records", "--file", str(path)])
    assert result.exit_code == 1
    data = {"id": 1, "title": "001-example", "user_input": "已有需求",
            "spec": {"records": {"functions": ["既有文本规格"]}}}
    (directory / "FEATURE.yaml").write_text(yaml.safe_dump(data, allow_unicode=True))
    result = CliRunner().invoke(main, ["feature", "show", "1"])
    assert result.exit_code == 0 and "既有文本规格" in result.output
    result = CliRunner().invoke(main, ["feature", "transition", "1", "--to", "approved"])
    assert result.exit_code == 1
