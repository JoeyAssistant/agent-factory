# agent_factory/schema/tests/test_cli_issue.py
import pytest
from click.testing import CliRunner

from agent_factory.cli import main
from agent_factory.cli.common import load_yaml


def _setup_issue(tmp_path):
    """Helper: create .issues/001-test-issue/ISSUE.yaml + index.yaml entry."""
    (tmp_path / ".issues" / "001-test-issue").mkdir(parents=True)
    (tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml").write_text(
        "id: 1\ntitle: '001-test-issue'\ndesc: '用户原始描述'\n"
        "summary: '登录点击提交白屏'\n"
    )
    (tmp_path / ".issues" / "index.yaml").write_text(
        "issues:\n  - id: 1\n    title: '001-test-issue'\n    status: open\n    priority: P2\n"
    )


def test_issue_new_creates_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".issues").mkdir()
    (tmp_path / ".issues" / "index.yaml").write_text("issues: []\n")

    runner = CliRunner()
    result = runner.invoke(main, [
        "issue", "new",
        "--title", "登录崩溃",
        "--slug", "example-issue",
        "--user-input", "用户反馈登录就崩溃了",
        "--priority", "P1",
    ])
    assert result.exit_code == 0
    assert "Created issue 1" in result.output
    assert "001-example-issue" in result.output

    issue = load_yaml(tmp_path / ".issues" / "001-example-issue" / "ISSUE.yaml")
    assert issue["title"] == "001-example-issue"
    assert issue["user_input"] == "用户反馈登录就崩溃了"

    idx = load_yaml(tmp_path / ".issues" / "index.yaml")
    assert idx["issues"][0]["priority"] == "P1"


def test_issue_new_requires_desc(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".issues").mkdir()
    (tmp_path / ".issues" / "index.yaml").write_text("issues: []\n")

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "new", "--title", "X", "--slug", "test"])
    assert result.exit_code != 0  # --user-input required


def test_issue_new_invalid_slug(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".issues").mkdir()
    (tmp_path / ".issues" / "index.yaml").write_text("issues: []\n")

    runner = CliRunner()
    result = runner.invoke(main, [
        "issue", "new",
        "--title", "X",
        "--slug", "INVALID",
        "--user-input", "test",
    ])
    assert result.exit_code == 4  # InvalidSlug


def test_issue_set_field(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "issue", "set", "1", "root_cause", "代码 bug",
    ])
    assert result.exit_code == 0

    issue = load_yaml(tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml")
    assert issue["root_cause"] == "代码 bug"


def test_issue_set_desc(tmp_path, monkeypatch):
    """user_input field can be set after creation."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "issue", "set", "1", "user_input", "新的描述",
    ])
    assert result.exit_code == 0

    issue = load_yaml(tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml")
    assert issue["user_input"] == "新的描述"


def test_issue_new_with_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".issues").mkdir()
    (tmp_path / ".issues" / "index.yaml").write_text("issues: []\n")

    runner = CliRunner()
    result = runner.invoke(main, [
        "issue", "new",
        "--title", "登录崩溃",
        "--slug", "example-issue",
        "--user-input", "用户原话",
        "--summary", "登录点击提交白屏，所有用户无法登录",
    ])
    assert result.exit_code == 0, result.output

    data = load_yaml(tmp_path / ".issues" / "001-example-issue" / "ISSUE.yaml")
    assert data["summary"] == "登录点击提交白屏，所有用户无法登录"


def test_issue_set_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "issue", "set", "1", "summary", "登录点击提交白屏，所有用户无法登录",
    ])
    assert result.exit_code == 0, result.output

    issue = load_yaml(tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml")
    assert issue["summary"] == "登录点击提交白屏，所有用户无法登录"


def test_issue_set_summary_too_long_rejected(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "set", "1", "summary", "一" * 51])
    assert result.exit_code == 1  # ValidationError


def test_issue_show_renders_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    p = tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml"
    p.write_text(p.read_text() + "summary: 登录点击提交白屏，所有用户无法登录\n")

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "show", "1"])
    assert result.exit_code == 0, result.output
    assert "登录点击提交白屏，所有用户无法登录" in result.output


def test_issue_list_table_includes_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    p = tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml"
    p.write_text(p.read_text() + "summary: 登录点击提交白屏\n")

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "list"])
    assert result.exit_code == 0, result.output
    assert "登录点击提交白屏" in result.output


def test_issue_list_json_includes_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    p = tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml"
    p.write_text(p.read_text() + "summary: 登录点击提交白屏\n")

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "list", "--format", "json"])
    assert result.exit_code == 0, result.output
    import json
    rows = json.loads(result.output)
    assert rows[0]["summary"] == "登录点击提交白屏"


def test_issue_set_title_rejected(tmp_path, monkeypatch):
    """title is immutable (equals directory name)."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "issue", "set", "1", "title", "新标题",
    ])
    assert result.exit_code != 0  # title not in ISSUE_FIELDS


def test_issue_show(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "show", "1"])
    assert result.exit_code == 0
    assert "001-test-issue" in result.output
    assert "User Input" in result.output


def test_issue_list_no_type_filter(tmp_path, monkeypatch):
    """issue list no longer has --type filter."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "list"])
    assert result.exit_code == 0
    assert "登录点击提交白屏" in result.output  # 标题列显示 summary（无则 user_input 首行），目录名不进表格


def test_issue_open_to_in_progress_requires_scenario_impact(tmp_path, monkeypatch):
    """open → in_progress must have scenario + impact filled."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)  # has id/title/user_input/summary, missing scenario/impact

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "transition", "1", "--to", "in_progress"])
    assert result.exit_code == 1  # validation failure
    idx = load_yaml(tmp_path / ".issues" / "index.yaml")
    assert idx["issues"][0]["status"] == "open"  # unchanged


def test_issue_open_to_in_progress_succeeds_when_fields_filled(tmp_path, monkeypatch):
    """open → in_progress succeeds when scenario + impact both filled."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    runner = CliRunner()
    runner.invoke(main, ["issue", "set", "1", "scenario", "复现步骤"])
    runner.invoke(main, ["issue", "set", "1", "impact", "影响范围"])

    result = runner.invoke(main, ["issue", "transition", "1", "--to", "in_progress"])
    assert result.exit_code == 0
    idx = load_yaml(tmp_path / ".issues" / "index.yaml")
    assert idx["issues"][0]["status"] == "in_progress"


def test_issue_close_requires_result(tmp_path, monkeypatch):
    """in_progress → closed requires result (via issue close command)."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    runner = CliRunner()
    # Fill scenario/impact and transition to in_progress
    runner.invoke(main, ["issue", "set", "1", "scenario", "x"])
    runner.invoke(main, ["issue", "set", "1", "impact", "y"])
    runner.invoke(main, ["issue", "transition", "1", "--to", "in_progress"])

    # Fill tester fields
    runner.invoke(main, ["issue", "set", "1", "root_cause", "x"])
    runner.invoke(main, ["issue", "set", "1", "fix_plan.permanent_fix", "y"])

    # Try to close without result → should fail
    result = runner.invoke(main, ["issue", "transition", "1", "--to", "closed"])
    assert result.exit_code == 1  # result is empty
    idx = load_yaml(tmp_path / ".issues" / "index.yaml")
    assert idx["issues"][0]["status"] == "in_progress"  # unchanged


def test_issue_close_with_reason(tmp_path, monkeypatch):
    """Close issue without feature via --reason-type + --reason."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    runner = CliRunner()
    result = runner.invoke(main, [
        "issue", "close", "1",
        "--reason-type", "wontfix",
        "--reason", "暂不处理",
    ])
    assert result.exit_code == 0

    issue = load_yaml(tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml")
    assert issue["result"]["type"] == "closed"
    assert issue["result"]["reason_type"] == "wontfix"
    assert issue["result"]["reason"] == "暂不处理"
    idx = load_yaml(tmp_path / ".issues" / "index.yaml")
    assert idx["issues"][0]["status"] == "closed"


def test_issue_close_requires_reason(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    runner = CliRunner()
    result = runner.invoke(main, ["issue", "close", "1", "--reason-type", "invalid"])
    assert result.exit_code != 0  # --reason required


def test_issue_convert_creates_feature_and_closes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    runner = CliRunner()
    runner.invoke(main, ["issue", "set", "1", "scenario", "复现步骤"])
    runner.invoke(main, ["issue", "set", "1", "impact", "影响范围"])
    runner.invoke(main, ["issue", "transition", "1", "--to", "in_progress"])
    runner.invoke(main, ["issue", "set", "1", "root_cause", "根因"])
    runner.invoke(main, ["issue", "set", "1", "fix_plan.permanent_fix", "修复方向"])
    runner.invoke(main, ["issue", "set", "1", "log_gap", "N/A"])

    result = runner.invoke(main, ["issue", "convert", "1", "--slug", "example-issue"])
    assert result.exit_code == 0
    assert "Converted issue 1 to feature 1" in result.output

    issue = load_yaml(tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml")
    assert issue["result"]["type"] == "converted_to_feature"
    assert issue["result"]["feature_id"] == 1

    feature = load_yaml(tmp_path / ".features" / "001-example-issue" / "FEATURE.yaml")
    assert feature["id"] == 1
    assert feature["user_input"] == "用户原始描述"
    assert feature["source_issue"] == 1
    assert feature.get("background") is None  # pain_point 由 PM 重新提炼写入，不从 impact 搬运

    feat_idx = load_yaml(tmp_path / ".features" / "index.yaml")
    assert feat_idx["features"][0]["status"] == "draft"

    idx = load_yaml(tmp_path / ".issues" / "index.yaml")
    assert idx["issues"][0]["status"] == "closed"


def test_issue_convert_requires_in_progress(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    runner = CliRunner()
    result = runner.invoke(main, ["issue", "convert", "1", "--slug", "example-issue"])
    assert result.exit_code == 3  # invalid transition
    assert not (tmp_path / ".features" / "001-example-issue").exists()


def test_issue_convert_requires_analysis(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    runner = CliRunner()
    runner.invoke(main, ["issue", "set", "1", "scenario", "x"])
    runner.invoke(main, ["issue", "set", "1", "impact", "y"])
    runner.invoke(main, ["issue", "transition", "1", "--to", "in_progress"])

    result = runner.invoke(main, ["issue", "convert", "1", "--slug", "example-issue"])
    assert result.exit_code == 1  # root_cause/fix_plan missing
    assert not (tmp_path / ".features" / "001-example-issue").exists()


def test_issue_show_with_converted_result(tmp_path, monkeypatch):
    """show renders converted result and linked feature status."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    runner = CliRunner()
    runner.invoke(main, ["issue", "set", "1", "scenario", "x"])
    runner.invoke(main, ["issue", "set", "1", "impact", "y"])
    runner.invoke(main, ["issue", "transition", "1", "--to", "in_progress"])
    runner.invoke(main, ["issue", "set", "1", "root_cause", "x"])
    runner.invoke(main, ["issue", "set", "1", "fix_plan.permanent_fix", "y"])
    runner.invoke(main, ["issue", "set", "1", "log_gap", "N/A"])
    runner.invoke(main, ["issue", "convert", "1", "--slug", "example-issue"])

    result = runner.invoke(main, ["issue", "show", "1"])
    assert result.exit_code == 0
    assert "converted_to_feature" in result.output
    assert "feature_id" in result.output
    assert "feature_status" in result.output
    assert "draft" in result.output


def test_issue_set_analysis_and_show(tmp_path, monkeypatch):
    """analysis 通过 --file 写入 YAML 列表；show 仅在 --with-analysis 时渲染."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)

    analysis_file = tmp_path / "analysis.yaml"
    analysis_file.write_text(
        "- step: 1\n"
        "  claim: 后端返回 401，响应体不含 token\n"
        "  type: log\n"
        "  locator: prod log/server.log:118\n"
        "  snippet: 'POST /login 401'\n"
    )

    runner = CliRunner()
    result = runner.invoke(main, [
        "issue", "set", "1", "analysis", "--file", str(analysis_file),
    ])
    assert result.exit_code == 0, result.output

    issue = load_yaml(tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml")
    assert issue["analysis"][0]["claim"] == "后端返回 401，响应体不含 token"

    hidden = runner.invoke(main, ["issue", "show", "1"])
    assert hidden.exit_code == 0
    assert "## Analysis" not in hidden.output

    shown = runner.invoke(main, ["issue", "show", "1", "--with-analysis"])
    assert shown.exit_code == 0
    assert "## Analysis" in shown.output
    assert "后端返回 401" in shown.output


def test_issue_open_to_in_progress_requires_summary(tmp_path, monkeypatch):
    """summary is required alongside scenario + impact."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".issues" / "001-test-issue").mkdir(parents=True)
    (tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml").write_text(
        "id: 1\ntitle: '001-test-issue'\nuser_input: '用户原话'\n"
        "scenario: '场景'\nimpact: '影响'\n"
    )
    (tmp_path / ".issues" / "index.yaml").write_text(
        "issues:\n  - id: 1\n    title: '001-test-issue'\n    status: open\n    priority: P2\n"
    )

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "transition", "1", "--to", "in_progress"])
    assert result.exit_code == 1
    assert "summary is empty" in result.output


def test_issue_close_no_action_requires_diagnosis(tmp_path, monkeypatch):
    """close(no_action) requires diagnosis fields; wontfix does not."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    runner = CliRunner()
    runner.invoke(main, ["issue", "set", "1", "scenario", "x"])
    runner.invoke(main, ["issue", "set", "1", "impact", "y"])
    runner.invoke(main, ["issue", "transition", "1", "--to", "in_progress"])

    result = runner.invoke(main, [
        "issue", "close", "1", "--reason-type", "no_action", "--reason", "无需修改",
    ])
    assert result.exit_code == 1

    for field, value in (
        ("root_cause", "x"), ("fix_plan.permanent_fix", "y"),
        ("log_gap", "N/A"),
    ):
        runner.invoke(main, ["issue", "set", "1", field, value])

    result = runner.invoke(main, [
        "issue", "close", "1", "--reason-type", "no_action", "--reason", "无需修改",
    ])
    assert result.exit_code == 0, result.output


def test_issue_set_quick_fix_keeps_legacy_fix_plan_string(tmp_path, monkeypatch):
    """历史 fix_plan 为字符串时，写 quick_fix 不得丢掉原有内容（应迁移为 permanent_fix）."""
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    issue_path = tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml"
    issue_path.write_text(issue_path.read_text() + "fix_plan: '旧版修复方向'\nrepro_steps: '旧复现步骤'\n")

    runner = CliRunner()
    result = runner.invoke(main, ["issue", "set", "1", "fix_plan.quick_fix", "先降级"])
    assert result.exit_code == 0, result.output

    issue = load_yaml(issue_path)
    assert issue["fix_plan"]["permanent_fix"] == "旧版修复方向"
    assert issue["fix_plan"]["quick_fix"] == "先降级"
    assert "repro_steps" not in issue


# === list：默认隐藏 closed、FEATURE 列 ===

def test_issue_list_hides_closed_by_default(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    idx = tmp_path / ".issues" / "index.yaml"
    idx.write_text(idx.read_text() + "  - {id: 2, title: '002-closed', status: closed, priority: P2}\n")
    d = tmp_path / ".issues" / "002-closed"
    d.mkdir()
    (d / "ISSUE.yaml").write_text("id: 2\ntitle: '002-closed'\nuser_input: '已关闭的问题'\n", encoding="utf-8")
    out = CliRunner().invoke(main, ["issue", "list"]).output
    assert "登录点击提交白屏" in out and "已关闭的问题" not in out
    assert "1 closed hidden; use --all" in out
    out = CliRunner().invoke(main, ["issue", "list", "--all"]).output
    assert "已关闭的问题" in out and "hidden" not in out


def test_issue_list_shows_linked_feature_with_status(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    feat = tmp_path / ".features" / "001-f"
    feat.mkdir(parents=True)
    (feat / "FEATURE.yaml").write_text("id: 1\ntitle: '001-f'\nuser_input: 'x'\n", encoding="utf-8")
    (tmp_path / ".features" / "index.yaml").write_text(
        "features:\n  - {id: 1, title: '001-f', status: implementing, priority: P2}\n")
    f = tmp_path / ".issues" / "001-test-issue" / "ISSUE.yaml"
    f.write_text(f.read_text() + "summary: '转走的'\nresult:\n  type: converted_to_feature\n  feature_id: 1\n", encoding="utf-8")
    out = CliRunner().invoke(main, ["issue", "list"]).output
    assert "#1 implementing" in out and "转走的" in out


def test_issue_list_newest_first(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_issue(tmp_path)
    idx = tmp_path / ".issues" / "index.yaml"
    idx.write_text(idx.read_text() + "  - {id: 2, title: '002-newer', status: open, priority: P2}\n")
    d = tmp_path / ".issues" / "002-newer"; d.mkdir()
    (d / "ISSUE.yaml").write_text("id: 2\ntitle: '002-newer'\nuser_input: '更新的事'\n", encoding="utf-8")
    out = CliRunner().invoke(main, ["issue", "list"]).output
    assert out.index("更新的事") < out.index("登录点击提交白屏")
