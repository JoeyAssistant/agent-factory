"""场景目录的准入、汇总一致性、依据漂移与执行产物隔离。"""
from pathlib import Path

from click.testing import CliRunner
import pytest

from agent_factory.cases import read_spec_designs
from agent_factory.cli import main
from agent_factory.cli.common import dump_yaml, load_yaml
from agent_factory.report import acceptance_basis_digest


SCENARIO = """# SPEC-001：保存并重新查看记录

## 1 场景与目标

用户在记录页面保存独立记录，重新进入时仍能查看该记录。

## 2 前置条件

- 环境与入口：dev 记录页面
- 输入与准备：名称为 sample 的独立记录；保存前确认同名记录不存在

## 3 操作步骤

1. 填写 sample 并保存
2. 重新打开记录列表

## 4 预期结果与判定

| 验证点 | 预期结果 | 判定方式 |
|---|---|---|
| 保存结果 | 记录列表包含 sample | 查看页面中的记录列表 |

## 5 清理

1. 删除本次创建的独立记录
"""
INDEX_ROW = "| SPEC-001 | 保存并重新查看记录 | records | [spec.md](specs/SPEC-001/spec.md) |\n"
INDEX = "# 场景汇总\n\n| 编号 | 场景名称 | 涉及模块 | 详情 |\n|---|---|---|---|\n" + INDEX_ROW


def write_scenario(directory, spec_id="SPEC-001"):
    path = directory / "specs" / spec_id / "spec.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SCENARIO.replace("SPEC-001", spec_id), encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / ".features" / "001-example"
    directory.mkdir(parents=True)
    data = {"id": 1, "title": "001-example", "user_input": "保存记录"}
    dump_yaml(directory / "FEATURE.yaml", data)
    dump_yaml(directory.parent / "index.yaml", {"features": [
        {"id": 1, "title": "001-example", "status": "designing", "priority": "P2"}]})
    (directory / "SPEC.md").write_text(INDEX, encoding="utf-8")
    write_scenario(directory)
    return directory, data, CliRunner()


def approve(runner):
    return runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])


def test_directory_layout_approves_and_show_stays_a_summary(project):
    directory, _, runner = project
    response = approve(runner)
    assert response.exit_code == 0, response.output
    assert load_yaml(directory.parent / "index.yaml")["features"][0]["status"] == "approved"
    assert read_spec_designs(directory) == {"SPEC-001": SCENARIO}
    response = runner.invoke(main, ["feature", "show", "1"])
    assert response.exit_code == 0, response.output
    assert "specs/SPEC-001/spec.md" in response.output
    assert "记录列表包含 sample" not in response.output
    data = load_yaml(directory / "FEATURE.yaml")
    assert not data.get("spec") and not data.get("e2e_test_cases")


@pytest.mark.parametrize("mutation, message", [
    ("missing-index", "SPEC.md 无法读取"),
    ("missing-detail", "specs/SPEC-001/spec.md 无法读取"),
    ("empty-detail", "一级标题"),
    ("wrong-id", "须与 SPEC.md 汇总行一致"),
    ("wrong-name", "须与 SPEC.md 汇总行一致"),
    ("duplicate-row", "SPEC 编号重复"),
    ("unlisted-file", "未登记"),
    ("wrong-link", "详情须链接"),
    ("remote-link", "详情须链接"),
    ("traversal-link", "详情须链接"),
    ("no-module", "每行须填写"),
    ("placeholder-module", "每行须填写"),
    ("wrong-columns", "汇总表列"),
    ("no-rows", "至少需要一个场景"),
    ("duplicate-body", "只保留场景汇总表"),
    ("no-goal", "场景与目标"),
    ("no-input", "输入与准备"),
    ("no-steps", "操作步骤"),
    ("empty-expectation", "预期结果与判定"),
    ("placeholder-expectation", "预期结果与判定"),
    ("no-cleanup", "清理"),
])
def test_invalid_design_cannot_approve_or_mutate_workflow(project, mutation, message):
    directory, _, runner = project
    index = directory / "SPEC.md"
    detail = directory / "specs" / "SPEC-001" / "spec.md"
    if mutation == "missing-index":
        index.unlink()
    elif mutation == "missing-detail":
        detail.unlink()
    elif mutation == "unlisted-file":
        write_scenario(directory, "SPEC-002")
    elif mutation == "empty-detail":
        detail.write_text("")
    else:
        source = detail if mutation in {
            "wrong-id", "wrong-name", "no-goal", "no-input", "no-steps",
            "empty-expectation", "placeholder-expectation", "no-cleanup"} else index
        content = source.read_text()
        changes = {
            "wrong-id": content.replace("# SPEC-001：", "# SPEC-002："),
            "wrong-name": content.replace("# SPEC-001：保存并重新查看记录", "# SPEC-001：删除记录"),
            "duplicate-row": content + INDEX_ROW,
            "wrong-link": content.replace("specs/SPEC-001/spec.md", "specs/SPEC-002/spec.md"),
            "remote-link": content.replace("specs/SPEC-001/spec.md", "https://example.com/spec.md"),
            "traversal-link": content.replace("specs/SPEC-001/spec.md", "../outside.md"),
            "no-module": content.replace("| records |", "| |"),
            "placeholder-module": content.replace("| records |", "| <涉及模块> |"),
            "wrong-columns": content.replace("涉及模块", "模块"),
            "no-rows": content.replace(INDEX_ROW, ""),
            "duplicate-body": content + "\n## SPEC-001：保存并重新查看记录\n重复的正文\n",
            "no-goal": content.replace("用户在记录页面保存独立记录，重新进入时仍能查看该记录。", ""),
            "no-input": content.replace("- 输入与准备：名称为 sample 的独立记录；保存前确认同名记录不存在", ""),
            "no-steps": content.replace("1. 填写 sample 并保存\n2. 重新打开记录列表", ""),
            "empty-expectation": content.replace("记录列表包含 sample", ""),
            "placeholder-expectation": content.replace("记录列表包含 sample", "<具体结果>"),
            "no-cleanup": content.replace("1. 删除本次创建的独立记录", ""),
        }
        source.write_text(changes[mutation], encoding="utf-8")
    files = [directory / "FEATURE.yaml", directory.parent / "index.yaml"]
    before = [path.read_bytes() for path in files]
    response = approve(runner)
    assert response.exit_code == 1, response.output
    assert message in response.output
    assert [path.read_bytes() for path in files] == before


def test_detail_symlink_outside_feature_is_rejected(project, tmp_path):
    directory, _, runner = project
    outside = tmp_path / "outside.md"
    outside.write_text(SCENARIO)
    detail = directory / "specs" / "SPEC-001" / "spec.md"
    detail.unlink()
    detail.symlink_to(outside)
    response = approve(runner)
    assert response.exit_code == 1 and "Feature Directory 之外" in response.output


def test_multiple_scenarios_and_no_cleanup_are_supported(project):
    directory, _, runner = project
    index = directory / "SPEC.md"
    index.write_text(INDEX + INDEX_ROW.replace("SPEC-001", "SPEC-002"))
    detail = write_scenario(directory, "SPEC-002")
    detail.write_text(detail.read_text().replace("1. 删除本次创建的独立记录", "无需清理"))
    response = approve(runner)
    assert response.exit_code == 0, response.output
    assert set(read_spec_designs(directory)) == {"SPEC-001", "SPEC-002"}


def test_basis_tracks_summary_and_every_detail_but_ignores_results_and_runs(project):
    directory, data, runner = project
    index = directory / "SPEC.md"
    index.write_text(INDEX + INDEX_ROW.replace("SPEC-001", "SPEC-002"))
    detail = write_scenario(directory, "SPEC-002")
    command = ["feature", "report", "basis", "1"]
    original = runner.invoke(main, command)
    assert original.exit_code == 0, original.output
    index_before = index.read_bytes()
    detail.write_text(detail.read_text().replace("记录列表包含 sample", "记录列表仅包含 sample"))
    changed = runner.invoke(main, command)
    assert changed.exit_code == 0 and changed.output != original.output
    assert index.read_bytes() == index_before
    index.write_text(index.read_text().replace("records", "records / backend"))
    updated = runner.invoke(main, command)
    assert updated.exit_code == 0 and updated.output != changed.output
    round_dir = detail.parent / "round-1"
    (round_dir / "evidence").mkdir(parents=True)
    (round_dir / "result.md").write_text("PASS")
    (round_dir / "evidence" / "response.json").write_text('{}')
    (directory / "evidence" / "round-1").mkdir(parents=True)
    (directory / "evidence" / "round-1" / "SPEC.md").write_text("快照不属于当前设计")
    data["subagent_runs"] = [{"id": 1, "agent": "tester", "task": "验收",
                              "dispatched_at": "2026-11-27T06:00:00Z"}]
    dump_yaml(directory / "FEATURE.yaml", data)
    unchanged = runner.invoke(main, command)
    assert unchanged.exit_code == 0 and unchanged.output == updated.output


def test_report_rejects_detail_drift_even_when_summary_did_not_change(project):
    directory, data, runner = project
    round_dir = directory / "specs" / "SPEC-001" / "round-1"
    round_dir.mkdir()
    (round_dir / "result.md").write_text("# 结果\nPASS\n[验收设计](../spec.md)\n")
    digest = acceptance_basis_digest(data, directory)
    (directory / "QA-REPORT.md").write_text(
        "# tester报告\n\n## 1 验收结论\n\n"
        f"- 规格与验收设计摘要：{digest}\n\n"
        "## 2 场景验收结果\n\n"
        "[SPEC-001结果](specs/SPEC-001/round-1/result.md)\n\n"
        "## 3 其他检查\n\n无\n")
    command = ["feature", "report", "render", "1"]
    response = runner.invoke(main, command)
    assert response.exit_code == 0, response.output
    before = (directory / "QA-REPORT.html").read_bytes()
    detail = round_dir.parent / "spec.md"
    detail.write_text(detail.read_text().replace("记录列表包含 sample", "记录列表仅包含 sample"))
    response = runner.invoke(main, command)
    assert response.exit_code == 1 and "依据已变化" in response.output
    assert (directory / "QA-REPORT.html").read_bytes() == before


@pytest.mark.parametrize("field", ["spec.records", "e2e_test_cases"])
def test_missing_index_does_not_allow_writing_duplicate_yaml_design(project, field):
    directory, _, runner = project
    (directory / "SPEC.md").unlink()
    source = directory / "input.yaml"
    source.write_text("[]")
    before = (directory / "FEATURE.yaml").read_bytes()
    response = runner.invoke(main, ["feature", "set", "1", field, "--file", str(source)])
    assert response.exit_code == 4, response.output
    assert (directory / "FEATURE.yaml").read_bytes() == before
