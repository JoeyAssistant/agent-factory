# agent_factory/schema/tests/test_cli_feature.py
import json
import pytest
import yaml
from pathlib import Path
from click.testing import CliRunner

from agent_factory.cli import main
from agent_factory.cli.common import load_yaml


def test_feature_new_creates_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # Initialize empty index
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "new",
        "--title", "示例功能",
        "--slug", "example-feature",
        "--user-input", "用户原话：我需要新增示例功能",
        "--priority", "P1",
    ])
    assert result.exit_code == 0, result.output
    assert "Created feature 1" in result.output
    assert "001-example-feature" in result.output

    # FEATURE.yaml created with slug-named directory
    feat = tmp_path / ".features" / "001-example-feature" / "FEATURE.yaml"
    assert feat.exists()
    data = load_yaml(feat)
    assert data["id"] == 1
    assert data["title"] == "001-example-feature"
    assert data["user_input"] == "用户原话：我需要新增示例功能"

    # Index updated
    idx = load_yaml(tmp_path / ".features" / "index.yaml")
    assert len(idx["features"]) == 1
    assert idx["features"][0]["id"] == 1
    assert idx["features"][0]["title"] == "001-example-feature"
    assert idx["features"][0]["status"] == "draft"
    assert idx["features"][0]["priority"] == "P1"


def test_feature_new_requires_desc(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "new",
        "--title", "X",
        "--slug", "x",
    ])
    assert result.exit_code != 0  # --user-input is required


def test_feature_new_invalid_slug(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "new",
        "--title", "X",
        "--slug", "Invalid_Slug",
        "--user-input", "test input",
    ])
    assert result.exit_code == 4  # InvalidSlug


def test_feature_new_slug_must_start_with_letter(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "new",
        "--title", "X",
        "--slug", "123-abc",
        "--user-input", "test",
    ])
    assert result.exit_code == 4


def test_feature_new_default_priority(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "new", "--title", "X", "--slug", "x", "--user-input", "test input"])
    assert result.exit_code == 0

    idx = load_yaml(tmp_path / ".features" / "index.yaml")
    assert idx["features"][0]["priority"] == "P2"  # default


def test_feature_new_with_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "new",
        "--title", "示例功能",
        "--slug", "example-feature",
        "--user-input", "用户原话：我需要新增示例功能",
        "--summary", "解决现有功能缺失的问题，新增示例功能，方案是提供录入与查询",
    ])
    assert result.exit_code == 0, result.output

    data = load_yaml(tmp_path / ".features" / "001-example-feature" / "FEATURE.yaml")
    assert data["summary"] == "解决现有功能缺失的问题，新增示例功能，方案是提供录入与查询"


def test_feature_new_without_summary_is_unchanged(tmp_path, monkeypatch):
    """回归：不传 --summary 时不写 summary 键。"""
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "new", "--title", "X", "--slug", "x", "--user-input", "d"])
    assert result.exit_code == 0, result.output

    data = load_yaml(tmp_path / ".features" / "001-x" / "FEATURE.yaml")
    assert data.get("summary") is None


def test_feature_new_increments_id(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text(
        "features:\n  - id: 1\n    title: '001-a'\n    status: draft\n    priority: P2\n"
    )

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "new", "--title", "B", "--slug", "b", "--user-input", "test"])
    assert result.exit_code == 0
    assert "Created feature 2" in result.output
    assert "002-b" in result.output


def test_feature_set_desc(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "1", "user_input", "新的需求描述",
    ])
    assert result.exit_code == 0, result.output
    assert "Updated feature 1" in result.output

    feat = load_yaml(tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml")
    assert feat["user_input"] == "新的需求描述"


def test_feature_set_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "1", "summary",
        "解决现有功能缺失的问题，新增示例功能，方案是提供录入与查询",
    ])
    assert result.exit_code == 0, result.output
    assert "Updated feature 1" in result.output

    feat = load_yaml(tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml")
    assert feat["summary"] == "解决现有功能缺失的问题，新增示例功能，方案是提供录入与查询"


def test_feature_set_background_sub(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "1", "background.pain_point", "现有系统缺少示例功能",
    ])
    assert result.exit_code == 0, result.output

    feat = load_yaml(tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml")
    assert feat["background"]["pain_point"] == "现有系统缺少示例功能"


def test_feature_set_background_whole(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    bg_file = tmp_path / "bg.yaml"
    bg_file.write_text(yaml.safe_dump({"pain_point": "痛点内容", "benefit": "收益内容"}))

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "1", "background", "--file", str(bg_file),
    ])
    assert result.exit_code == 0, result.output

    feat = load_yaml(tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml")
    assert feat["background"]["pain_point"] == "痛点内容"
    assert feat["background"]["benefit"] == "收益内容"


def test_feature_set_spec_whole_list(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    spec_file = tmp_path / "scenes.yaml"
    spec_file.write_text(yaml.safe_dump([
        {"id": "spec-001", "name": "创建任务", "module": "tasks"},
        {"id": "spec-002", "name": "删除任务", "module": "tasks"},
    ], allow_unicode=True))
    runner = CliRunner()
    result = runner.invoke(main, ["feature", "set", "1", "spec", "--file", str(spec_file)])
    assert result.exit_code == 0, result.output
    data = load_yaml(tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml")
    assert data["spec"] == [
        {"id": "spec-001", "name": "创建任务", "module": "tasks"},
        {"id": "spec-002", "name": "删除任务", "module": "tasks"},
    ]


def test_feature_set_spec_replaces_whole_list(tmp_path, monkeypatch):
    """整列表替换：第二次写入不含的场景被移除。"""
    monkeypatch.chdir(tmp_path)
    _setup_feature_with_spec(tmp_path)

    spec_file = tmp_path / "scenes.yaml"
    spec_file.write_text(yaml.safe_dump([{"id": "spec-002", "name": "查询任务", "module": "tasks"}], allow_unicode=True))
    runner = CliRunner()
    result = runner.invoke(main, ["feature", "set", "1", "spec", "--file", str(spec_file)])
    assert result.exit_code == 0, result.output
    data = load_yaml(tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml")
    assert [scene["id"] for scene in data["spec"]] == ["spec-002"]


@pytest.mark.parametrize("bad", [
    [{"id": "SPEC-001", "name": "x", "module": "m"}],          # 编号格式
    [{"id": "spec-001", "name": "", "module": "m"}],           # name 空
    [{"id": "spec-001", "name": "x", "module": "m", "path": "p"}],  # 多余字段
    [{"id": "spec-001", "name": "x", "module": "m"}, {"id": "spec-001", "name": "y", "module": "m"}],  # 重复
])
def test_feature_set_spec_rejects_invalid_without_write(tmp_path, monkeypatch, bad):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)
    before = (tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml").read_bytes()

    spec_file = tmp_path / "scenes.yaml"
    spec_file.write_text(yaml.safe_dump(bad, allow_unicode=True))
    runner = CliRunner()
    result = runner.invoke(main, ["feature", "set", "1", "spec", "--file", str(spec_file)])
    assert result.exit_code == 1, result.output
    assert (tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml").read_bytes() == before


def test_feature_set_spec_requires_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)
    runner = CliRunner()
    result = runner.invoke(main, ["feature", "set", "1", "spec"])
    assert result.exit_code == 4
    assert "--file" in result.output


def test_feature_set_spec_rejects_non_list(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)
    spec_file = tmp_path / "scenes.yaml"
    spec_file.write_text(yaml.safe_dump({"spec-001": {"name": "x", "module": "m"}}))
    runner = CliRunner()
    result = runner.invoke(main, ["feature", "set", "1", "spec", "--file", str(spec_file)])
    assert result.exit_code == 1
    assert "列表" in result.output


def test_feature_set_invalid_field(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "1", "nonexistent_field", "value",
    ])
    assert result.exit_code == 4
    assert "deploy" in result.output


def test_feature_set_deploy(tmp_path, monkeypatch):
    """deploy 整列表替换：一条一行文本。"""
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    deploy_file = tmp_path / "deploy.yaml"
    deploy_file.write_text(yaml.safe_dump([
        "prod 的 config.yaml 把 retry 从 3 改成 5，改完重启服务确认生效",
        "把 sqlite 旧表数据迁到新 schema，迁完核对行数一致",
    ], allow_unicode=True))

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "1", "deploy", "--file", str(deploy_file),
    ])
    assert result.exit_code == 0, result.output

    feat = load_yaml(tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml")
    assert len(feat["deploy"]) == 2
    assert "retry 从 3 改成 5" in feat["deploy"][0]


def test_feature_set_deploy_accepts_empty_list(tmp_path, monkeypatch):
    """无上线变更时写 []，表示已确认无需执行。"""
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    deploy_file = tmp_path / "deploy.yaml"
    deploy_file.write_text("[]\n")

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "1", "deploy", "--file", str(deploy_file),
    ])
    assert result.exit_code == 0, result.output

    feat = load_yaml(tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml")
    assert feat["deploy"] == []


def test_feature_set_deploy_rejects_blank_item(tmp_path, monkeypatch):
    """空条目拒绝写入，避免占位式清单。"""
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    deploy_file = tmp_path / "deploy.yaml"
    deploy_file.write_text(yaml.safe_dump(["改配置", "  "], allow_unicode=True))

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "1", "deploy", "--file", str(deploy_file),
    ])
    assert result.exit_code == 1
    assert "deploy[2]" in result.output

    feat = load_yaml(tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml")
    assert feat.get("deploy") in (None, [])


def test_feature_set_deploy_requires_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "set", "1", "deploy", "改配置"])
    assert result.exit_code == 4
    assert "--file" in result.output


def test_feature_set_spec_subpath_rejected(tmp_path, monkeypatch):
    """spec 只支持整列表写入；spec.<id> 之类的子路径不合法。"""
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    f = tmp_path / "x.yaml"
    f.write_text("x")
    result = runner.invoke(main, [
        "feature", "set", "1", "spec.spec-001", "--file", str(f),
    ])
    assert result.exit_code == 4
    assert "deploy" in result.output  # 落到 _invalid_field 的合法形式提示


def test_feature_set_unknown_feature(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "999", "user_input", "X",
    ])
    assert result.exit_code == 2


def test_feature_set_title_rejected(tmp_path, monkeypatch):
    """title is immutable (equals directory name)."""
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, [
        "feature", "set", "1", "title", "新标题",
    ])
    assert result.exit_code == 4  # title not a valid field


def _setup_feature(tmp_path):
    """Helper: create .features/001-test-feature/FEATURE.yaml + index.yaml entry."""
    (tmp_path / ".features" / "001-test-feature").mkdir(parents=True)
    (tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml").write_text(
        "id: 1\ntitle: '001-test-feature'\ndesc: test input\n"
    )
    (tmp_path / ".features" / "index.yaml").write_text(
        "features:\n  - id: 1\n    title: '001-test-feature'\n    status: draft\n    priority: P2\n"
    )


def _write_scene(tmp_path, scene_id: str, name: str = "场景") -> Path:
    """在 specs/<id>/spec.md 写一份按模板三章的最小 spec，返回路径。"""
    d = tmp_path / ".features" / "001-test-feature" / "specs" / scene_id
    d.mkdir(parents=True, exist_ok=True)
    p = d / "spec.md"
    p.write_text(
        f"# {scene_id}：{name}\n\n## 1 场景\n\n<一句话>\n\n## 2 用户输入\n\n<输入>\n\n"
        "## 3 预期结果\n\n| 预期结果 | 实际结果 | 验收结果 | 证据 |\n|---|---|---|---|\n|  |  |  |  |\n",
        encoding="utf-8",
    )
    return p


def _setup_feature_with_spec(tmp_path):
    """Helper: 登记一个场景并写好对应 spec.md。"""
    _setup_feature(tmp_path)
    feat_file = tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml"
    data = load_yaml(feat_file)
    data["spec"] = [{"id": "spec-001", "name": "录入数据", "module": "example_module"}]
    feat_file.write_text(yaml.safe_dump(data, allow_unicode=True))
    _write_scene(tmp_path, "spec-001", "录入数据")


def test_feature_show_markdown_default(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "show", "1"])
    assert result.exit_code == 0
    assert "001-test-feature" in result.output
    assert "test input" in result.output


def test_feature_show_renders_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)
    feat_file = tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml"
    data = load_yaml(feat_file)
    data["summary"] = "解决现有功能缺失的问题，新增示例功能"
    feat_file.write_text(yaml.safe_dump(data, allow_unicode=True))

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "show", "1"])
    assert result.exit_code == 0, result.output
    assert "**Summary**: 解决现有功能缺失的问题，新增示例功能" in result.output


def test_feature_show_renders_scene_table(tmp_path, monkeypatch):
    """markdown show 渲染 background 与场景登记表。"""
    monkeypatch.chdir(tmp_path)
    _setup_feature_with_full_data(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "show", "1"])
    assert result.exit_code == 0
    assert "## Background" in result.output
    assert "痛点" in result.output
    assert "## 场景登记" in result.output
    assert "| spec-001 | 录入数据 | example_module | [spec.md](specs/spec-001/spec.md) |" in result.output


def test_feature_show_without_spec_omits_scene_table(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)
    result = CliRunner().invoke(main, ["feature", "show", "1"])
    assert result.exit_code == 0
    assert "场景登记" not in result.output


def test_feature_show_yaml_format(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "show", "1", "--format", "yaml"])
    assert result.exit_code == 0
    assert "id: 1" in result.output
    assert "001-test-feature" in result.output


def test_feature_show_json_format(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "show", "1", "--format", "json"])
    assert result.exit_code == 0
    import json
    data = json.loads(result.output)
    assert data["id"] == 1
    assert data["title"] == "001-test-feature"


def test_feature_show_unknown_feature(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "show", "999"])
    assert result.exit_code == 2


def test_feature_list_default_table(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "list"])
    assert result.exit_code == 0
    assert "1" in result.output
    assert "001-test-feature" in result.output


def test_feature_list_table_includes_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)
    feat_file = tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml"
    data = load_yaml(feat_file)
    data["summary"] = "解决现有功能缺失的问题"
    feat_file.write_text(yaml.safe_dump(data, allow_unicode=True))

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "list"])
    assert result.exit_code == 0, result.output
    assert "解决现有功能缺失的问题" in result.output


def test_feature_list_json_includes_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)
    feat_file = tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml"
    data = load_yaml(feat_file)
    data["summary"] = "解决现有功能缺失的问题"
    feat_file.write_text(yaml.safe_dump(data, allow_unicode=True))

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "list", "--format", "json"])
    assert result.exit_code == 0, result.output
    import json
    rows = json.loads(result.output)
    assert rows[0]["summary"] == "解决现有功能缺失的问题"


def test_feature_list_filter_by_status(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # Setup 2 features: one draft, one done
    _setup_minimal_feature(tmp_path, 1, "001-a", "desc1")
    _setup_minimal_feature(tmp_path, 2, "002-b", "desc2")
    (tmp_path / ".features" / "index.yaml").write_text(
        "features:\n"
        "  - id: 1\n    title: '001-a'\n    status: draft\n    priority: P2\n"
        "  - id: 2\n    title: '002-b'\n    status: done\n    priority: P1\n"
    )

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "list", "--status", "done"])
    assert result.exit_code == 0
    assert "002-b" in result.output
    assert "001-a\n" not in result.output  # filtered out (full line)


def test_feature_transition_requires_exploring_before_designing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)  # no background → should fail

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "transition", "1", "--to", "designing"])
    assert result.exit_code == 3  # draft cannot skip exploring
    assert "draft → designing" in result.output

    result = runner.invoke(main, ["feature", "transition", "1", "--to", "exploring"])
    assert result.exit_code == 0, result.output

    # Now set background
    runner.invoke(main, ["feature", "set", "1", "background.pain_point", "痛点"])
    runner.invoke(main, ["feature", "set", "1", "background.benefit", "收益"])
    result = runner.invoke(main, ["feature", "transition", "1", "--to", "designing"])
    assert result.exit_code == 0, result.output
    assert "exploring → designing" in result.output

    idx = load_yaml(tmp_path / ".features" / "index.yaml")
    assert idx["features"][0]["status"] == "designing"


def _to_designing(tmp_path):
    monkey = pytest.MonkeyPatch()
    monkey.chdir(tmp_path)
    runner = CliRunner()
    runner.invoke(main, ["feature", "transition", "1", "--to", "exploring"])
    runner.invoke(main, ["feature", "transition", "1", "--to", "designing"])
    return runner, monkey


def test_feature_transition_to_approved_requires_spec_dir_and_registry(tmp_path):
    """designing → approved：specs/ 下有 spec.md 且 FEATURE.yaml spec 已登记，两者一一对应。"""
    _setup_feature_with_background(tmp_path)
    runner, monkey = _to_designing(tmp_path)
    try:
        # 两者都没有 → fail，两条提示都给
        result = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
        assert result.exit_code == 1, result.output
        assert "specs/ 下没有 spec.md" in result.output
        assert "FEATURE.yaml spec 为空" in result.output

        # 只有目录，没登记 → fail
        _write_scene(tmp_path, "spec-001")
        result = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
        assert result.exit_code == 1, result.output
        assert "未登记" in result.output and "spec-001" in result.output

        # 登记了但目录不存在 → fail
        _set_spec(tmp_path, [{"id": "spec-002", "name": "x", "module": "m"}])
        result = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
        assert result.exit_code == 1, result.output
        assert "缺失" in result.output and "spec-002" in result.output

        # 一一对应 → pass
        _set_spec(tmp_path, [{"id": "spec-001", "name": "x", "module": "m"}])
        result = runner.invoke(main, ["feature", "transition", "1", "--to", "approved"])
        assert result.exit_code == 0, result.output
        assert "designing → approved" in result.output
    finally:
        monkey.undo()


def _set_spec(tmp_path, scenes):
    f = tmp_path / "scenes.yaml"
    f.write_text(yaml.safe_dump(scenes, allow_unicode=True))
    r = CliRunner().invoke(main, ["feature", "set", "1", "spec", "--file", str(f)])
    assert r.exit_code == 0, r.output


def test_feature_transition_approved_to_implementing_no_check(tmp_path, monkeypatch):
    """approved → implementing has no extra check (decisions removed)."""
    monkeypatch.chdir(tmp_path)
    _setup_feature_approved(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "transition", "1", "--to", "implementing"])
    assert result.exit_code == 0, result.output
    assert "approved → implementing" in result.output


def test_feature_transition_invalid_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    # draft → done is invalid
    result = runner.invoke(main, ["feature", "transition", "1", "--to", "done"])
    assert result.exit_code == 3  # invalid state path


def test_feature_transition_qa_reviewing_to_cancelled_and_designing(tmp_path, monkeypatch):
    """qa-reviewing 支持 cancel 与回退 designing 重新进行需求开发（PM §3.2）。"""
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)
    idx_file = tmp_path / ".features" / "index.yaml"
    qa_state = (
        "features:\n  - id: 1\n    title: '001-test-feature'\n"
        "    status: qa-reviewing\n    priority: P2\n"
    )

    runner = CliRunner()
    idx_file.write_text(qa_state)
    result = runner.invoke(main, ["feature", "transition", "1", "--to", "cancelled"])
    assert result.exit_code == 0, result.output
    assert "qa-reviewing → cancelled" in result.output

    idx_file.write_text(qa_state)
    result = runner.invoke(main, ["feature", "transition", "1", "--to", "designing"])
    assert result.exit_code == 0, result.output
    assert "qa-reviewing → designing" in result.output
    idx = load_yaml(idx_file)
    assert idx["features"][0]["status"] == "designing"


def test_feature_transition_implementing_to_cancelled(tmp_path, monkeypatch):
    """任意非终态 → cancelled（PM §3.2）：implementing 支持取消。"""
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)
    idx_file = tmp_path / ".features" / "index.yaml"
    idx_file.write_text(
        "features:\n  - id: 1\n    title: '001-test-feature'\n"
        "    status: implementing\n    priority: P2\n"
    )

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "transition", "1", "--to", "cancelled"])
    assert result.exit_code == 0, result.output
    assert "implementing → cancelled" in result.output


def test_feature_delete_requires_force(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "delete", "1"])
    assert result.exit_code == 1  # --force required


def test_feature_delete_with_force(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "delete", "1", "--force"])
    assert result.exit_code == 0
    assert "Deleted feature 1" in result.output

    assert not (tmp_path / ".features" / "001-test-feature").exists()
    idx = load_yaml(tmp_path / ".features" / "index.yaml")
    assert len(idx["features"]) == 0


def test_feature_delete_unknown_feature(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _setup_feature(tmp_path)

    runner = CliRunner()
    result = runner.invoke(main, ["feature", "delete", "999", "--force"])
    assert result.exit_code == 2


# --- Helpers ---

def _setup_minimal_feature(tmp_path, fid, dir_name, user_input):
    """Create a minimal feature with given id, dir_name, user_input."""
    (tmp_path / ".features" / dir_name).mkdir(parents=True)
    (tmp_path / ".features" / dir_name / "FEATURE.yaml").write_text(
        f"id: {fid}\ntitle: '{dir_name}'\ndesc: {user_input}\n"
    )


def _setup_feature_with_background(tmp_path):
    """Create feature with background filled (ready for exploring → designing)."""
    _setup_feature(tmp_path)
    feat_file = tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml"
    data = load_yaml(feat_file)
    data["background"] = {"pain_point": "痛点", "benefit": "收益"}
    feat_file.write_text(yaml.safe_dump(data, allow_unicode=True))


def _setup_feature_approved(tmp_path):
    """Create feature at approved status (skip validations for approved→implementing test)."""
    _setup_feature_with_spec(tmp_path)
    idx_file = tmp_path / ".features" / "index.yaml"
    idx_file.write_text(
        "features:\n  - id: 1\n    title: '001-test-feature'\n    status: approved\n    priority: P2\n"
    )


def _setup_feature_with_full_data(tmp_path):
    """Create feature with background + spec for show test."""
    _setup_feature_with_background(tmp_path)
    feat_file = tmp_path / ".features" / "001-test-feature" / "FEATURE.yaml"
    data = load_yaml(feat_file)
    data["spec"] = [{"id": "spec-001", "name": "录入数据", "module": "example_module"}]
    data["deploy"] = ["上线后执行 python3 script/migrate.py"]
    feat_file.write_text(yaml.safe_dump(data, allow_unicode=True))


# === list：默认过滤、--all、标题回退与截断 ===

def _list_setup(tmp_path, statuses: dict[int, str]):
    """按 {id: status} 写多个 feature 的 FEATURE.yaml 与 index。"""
    rows = []
    for fid, st in statuses.items():
        d = tmp_path / ".features" / f"{fid:03d}-f{fid}"
        d.mkdir(parents=True)
        (d / "FEATURE.yaml").write_text(
            f"id: {fid}\ntitle: '{fid:03d}-f{fid}'\nuser_input: '原话{fid}'\n", encoding="utf-8")
        rows.append(f"  - {{id: {fid}, title: '{fid:03d}-f{fid}', status: {st}, priority: P2}}")
    (tmp_path / ".features").mkdir(exist_ok=True)
    (tmp_path / ".features" / "index.yaml").write_text("features:\n" + "\n".join(rows) + "\n", encoding="utf-8")


def test_feature_list_hides_done_and_cancelled_by_default(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _list_setup(tmp_path, {1: "draft", 2: "done", 3: "cancelled", 4: "implementing"})
    out = CliRunner().invoke(main, ["feature", "list"]).output
    assert "原话1" in out and "原话4" in out
    assert "原话2" not in out and "原话3" not in out
    assert "2 done/cancelled hidden; use --all" in out


def test_feature_list_all_shows_everything_without_hint(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _list_setup(tmp_path, {1: "draft", 2: "done"})
    out = CliRunner().invoke(main, ["feature", "list", "--all"]).output
    assert "原话1" in out and "原话2" in out
    assert "hidden" not in out


def test_feature_list_status_overrides_default_filter(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _list_setup(tmp_path, {1: "draft", 2: "done"})
    out = CliRunner().invoke(main, ["feature", "list", "--status", "done"]).output
    assert "原话2" in out and "原话1" not in out


def test_feature_list_empty_after_filter_explains(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _list_setup(tmp_path, {1: "done"})
    out = CliRunner().invoke(main, ["feature", "list"]).output
    assert out.strip() == "No active features (1 hidden; use --all)."


def test_feature_list_headline_prefers_summary_then_user_input(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _list_setup(tmp_path, {1: "draft", 2: "draft", 3: "draft"})
    f = tmp_path / ".features" / "001-f1" / "FEATURE.yaml"
    f.write_text(f.read_text() + "summary: '一句话总结'\n", encoding="utf-8")
    (tmp_path / ".features" / "002-f2" / "FEATURE.yaml").write_text(
        "id: 2\ntitle: '002-f2'\nuser_input: |\n  \n  第二行才是标题\n", encoding="utf-8")
    (tmp_path / ".features" / "003-f3" / "FEATURE.yaml").write_text(
        "id: 3\ntitle: '003-f3'\nuser_input: ''\n", encoding="utf-8")
    out = CliRunner().invoke(main, ["feature", "list"]).output
    assert "一句话总结" in out
    assert "第二行才是标题" in out
    assert "003-f3" in out  # 都没有时回退目录名


def test_feature_list_truncates_long_headline_by_display_width(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _list_setup(tmp_path, {1: "draft"})
    f = tmp_path / ".features" / "001-f1" / "FEATURE.yaml"
    f.write_text(f.read_text().replace("user_input: '原话1'", "user_input: '" + "长" * 60 + "'"), encoding="utf-8")
    lines = CliRunner().invoke(main, ["feature", "list"]).output.splitlines()
    title = lines[1].split("P2  ", 1)[1]
    assert title.endswith("…") and len(title) == 72 // 2  # 72 列 ÷ 2 列/字


def test_feature_list_json_has_headline_and_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _list_setup(tmp_path, {1: "draft"})
    f = tmp_path / ".features" / "001-f1" / "FEATURE.yaml"
    f.write_text(f.read_text() + "summary: '一句话总结'\n", encoding="utf-8")
    rows = json.loads(CliRunner().invoke(main, ["feature", "list", "--format", "json"]).output)
    assert rows[0]["headline"] == "一句话总结" and rows[0]["summary"] == "一句话总结"


def test_feature_list_newest_first(tmp_path, monkeypatch):
    """index 里按创建顺序写入，输出按 id 倒序（id 递增分配，倒序即最新在前）。"""
    monkeypatch.chdir(tmp_path)
    _list_setup(tmp_path, {1: "draft", 2: "draft", 3: "draft"})
    out = CliRunner().invoke(main, ["feature", "list"]).output
    assert out.index("原话3") < out.index("原话2") < out.index("原话1")
    rows = json.loads(CliRunner().invoke(main, ["feature", "list", "--format", "json"]).output)
    assert [r["id"] for r in rows] == [3, 2, 1]
