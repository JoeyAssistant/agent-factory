"""报告同源生成、依据漂移与证据存续检查。"""
import hashlib

import pytest
import yaml
from click.testing import CliRunner

from agent_factory.cli import main
from agent_factory.report import REPORT_SECTIONS, acceptance_basis_digest
from agent_factory.schema.feature import Feature
from agent_factory.schema.tests.case_samples import write_case


def setup_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / ".features" / "001-example"
    directory.mkdir(parents=True)
    data = {"id": 1, "title": "001-example", "user_input": "示例需求",
            "spec": {"example": {"functions": [{"id": "SPEC-001", "description": "保存记录"}]}},
            "e2e_test_cases": []}
    (directory / "FEATURE.yaml").write_text(yaml.safe_dump(data, allow_unicode=True))
    (directory.parent / "index.yaml").write_text(yaml.safe_dump({"features": [
        {"id": 1, "title": "001-example", "status": "qa-reviewing", "priority": "P2"}
    ]}))
    write_case(directory)
    evidence = directory / "evidence" / "round-1"
    evidence.mkdir(parents=True)
    (evidence / "result.txt").write_text("实际结果")
    (evidence / "state.png").write_bytes(b"image-placeholder")
    (evidence / "journey.webm").write_bytes(b"video-placeholder")
    content = (
        "# tester 格式示例\n\n"
        f"## {REPORT_SECTIONS[0]}\n\n- 规格与用例摘要：{acceptance_basis_digest(data, directory)}\n\n"
        f"## {REPORT_SECTIONS[1]}\n\n"
        "| 规格 | 结果 |\n|---|---|\n| SPEC-001 | 未验证 |\n\n"
        f"## {REPORT_SECTIONS[2]}\n\n"
        "![操作后的状态](evidence/round-1/state.png)\n\n"
        "[操作录屏](evidence/round-1/journey.webm)\n\n"
        "[原始结果](evidence/round-1/result.txt)\n\n"
    )
    (directory / "QA-REPORT.md").write_text(content)
    return directory, data, content


def test_basis_and_render_keep_markdown_and_feature_unchanged(tmp_path, monkeypatch):
    directory, data, content = setup_report(tmp_path, monkeypatch)
    before = (directory / "FEATURE.yaml").read_bytes()
    runner = CliRunner()
    basis = runner.invoke(main, ["feature", "report", "basis", "1"])
    assert basis.exit_code == 0
    assert basis.output.strip() == acceptance_basis_digest(data, directory)
    result = runner.invoke(main, ["feature", "report", "render", "1"])
    assert result.exit_code == 0, result.output
    output = (directory / "QA-REPORT.html").read_text()
    assert "<table>" in output and '<div class="table-scroll">' in output
    assert '<video controls preload="metadata" src="evidence/round-1/journey.webm">' in output
    assert 'class="screenshot"' in output and "操作后的状态" in output
    assert hashlib.sha256(content.encode()).hexdigest() in output
    assert (directory / "QA-REPORT.md").read_text() == content
    assert (directory / "FEATURE.yaml").read_bytes() == before
    assert "<script" not in output


def test_spec_drift_rejected_but_run_records_do_not_invalidate_basis(tmp_path, monkeypatch):
    directory, data, _ = setup_report(tmp_path, monkeypatch)
    data["subagent_runs"] = [{"id": 1, "agent": "tester", "result": "pass"}]
    (directory / "FEATURE.yaml").write_text(yaml.safe_dump(data))
    runner = CliRunner()
    result = runner.invoke(main, ["feature", "report", "render", "1"])
    assert result.exit_code == 0, result.output
    old_output = (directory / "QA-REPORT.html").read_bytes()
    data["spec"]["example"]["functions"][0]["description"] = "另一项规格"
    (directory / "FEATURE.yaml").write_text(yaml.safe_dump(data))
    result = runner.invoke(main, ["feature", "report", "render", "1"])
    assert result.exit_code == 1
    assert "依据已变化" in result.output
    assert (directory / "QA-REPORT.html").read_bytes() == old_output


@pytest.mark.parametrize("reference", [
    "evidence/missing.png", "../outside.png", "%2e%2e/outside.png",
    "https://example.com/state.png", "file:///tmp/state.png",
])
def test_invalid_evidence_reference_rejected(tmp_path, monkeypatch, reference):
    directory, _, content = setup_report(tmp_path, monkeypatch)
    (tmp_path / ".features" / "outside.png").write_bytes(b"outside")
    (directory / "QA-REPORT.md").write_text(content.replace("evidence/round-1/state.png", reference))
    result = CliRunner().invoke(main, ["feature", "report", "render", "1"])
    assert result.exit_code == 1, result.output
    assert not (directory / "QA-REPORT.html").exists()


def test_cleanup_deleted_evidence_prevents_render(tmp_path, monkeypatch):
    directory, _, _ = setup_report(tmp_path, monkeypatch)
    (directory / "evidence" / "round-1" / "result.txt").unlink()
    result = CliRunner().invoke(main, ["feature", "report", "render", "1"])
    assert result.exit_code == 1
    assert "引用文件不存在" in result.output


def test_missing_section_rejected(tmp_path, monkeypatch):
    directory, _, content = setup_report(tmp_path, monkeypatch)
    (directory / "QA-REPORT.md").write_text(content.replace(f"## {REPORT_SECTIONS[1]}", "### 覆盖"))
    result = CliRunner().invoke(main, ["feature", "report", "render", "1"])
    assert result.exit_code == 1
    assert "二级章节" in result.output


def test_raw_html_is_text_and_not_executable(tmp_path, monkeypatch):
    directory, _, content = setup_report(tmp_path, monkeypatch)
    (directory / "QA-REPORT.md").write_text(content + "\n<script>alert('example')</script>\n")
    result = CliRunner().invoke(main, ["feature", "report", "render", "1"])
    assert result.exit_code == 0, result.output
    assert "<script>" not in (directory / "QA-REPORT.html").read_text()


def test_missing_report_exits_resource_not_found(tmp_path, monkeypatch):
    directory, _, _ = setup_report(tmp_path, monkeypatch)
    (directory / "QA-REPORT.md").unlink()
    result = CliRunner().invoke(main, ["feature", "report", "render", "1"])
    assert result.exit_code == 2


def test_basis_survives_legacy_yaml_normalization_and_changes_with_case_expectation():
    legacy = {"id": 1, "title": "001-example", "user_input": "示例需求",
              "spec": {"example": {"functions": ["既有规格"]}},
              "e2e_test_cases": [{"name": "保存", "precondition": "有输入",
                                  "steps": ["保存"], "observations": [{"check": "记录", "expect": "可读取"}]}]}
    normalized = Feature.model_validate(legacy).model_dump(mode="json")
    assert acceptance_basis_digest(legacy) == acceptance_basis_digest(normalized)
    normalized["e2e_test_cases"][0]["observations"][0]["expect"] = "另一预期"
    assert acceptance_basis_digest(legacy) != acceptance_basis_digest(normalized)
