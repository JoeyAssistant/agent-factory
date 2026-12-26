# agent_factory/schema/tests/test_feature.py
import pytest
from pydantic import ValidationError

from agent_factory.schema.feature import Background, Feature, SceneSpec


# === Background 测试 ===

def test_background_valid():
    bg = Background(pain_point="痛点", benefit="收益")
    assert bg.pain_point == "痛点"
    assert bg.benefit == "收益"


def test_background_fields_optional():
    """Background fields are optional (completeness checked at transition time)."""
    bg = Background()
    assert bg.pain_point is None
    assert bg.benefit is None
    bg2 = Background(pain_point="痛点")
    assert bg2.benefit is None


def test_background_extra_forbidden():
    with pytest.raises(ValidationError):
        Background(pain_point="痛点", benefit="收益", extra="x")


# === SceneSpec 测试 ===

def test_scene_spec_valid():
    scene = SceneSpec(id="spec-001", name="创建任务", module="tasks")
    assert scene.id == "spec-001"
    assert scene.name == "创建任务"
    assert scene.module == "tasks"


@pytest.mark.parametrize("bad_id", ["SPEC-001", "spec-1", "spec-0001", "1", ""])
def test_scene_spec_id_pattern(bad_id):
    with pytest.raises(ValidationError):
        SceneSpec(id=bad_id, name="x", module="y")


@pytest.mark.parametrize("field", ["name", "module"])
def test_scene_spec_blank_field_fails(field):
    with pytest.raises(ValidationError):
        SceneSpec(id="spec-001", **{"name": "x", "module": "y", field: ""})


def test_scene_spec_extra_forbidden():
    with pytest.raises(ValidationError):
        SceneSpec(id="spec-001", name="x", module="y", path="specs/spec-001/spec.md")


# === Feature 测试 ===

def _valid_feature_kwargs():
    return dict(
        id=1,
        title="001-example-feature",
        user_input="用户原话：示例功能",
    )


def test_feature_minimal_valid():
    feature = Feature(**_valid_feature_kwargs())
    assert feature.id == 1
    assert feature.title == "001-example-feature"
    assert feature.user_input == "用户原话：示例功能"
    assert feature.background is None
    assert feature.spec == []


def test_feature_summary_optional():
    """summary 可选：存量 FEATURE.yaml 无 summary 仍合法。"""
    feature = Feature(**_valid_feature_kwargs())
    assert feature.summary is None


def test_feature_summary_roundtrip():
    feature = Feature(**_valid_feature_kwargs(),
                      summary="解决 X，通过 Y 优化，方案是 Z")
    assert feature.summary == "解决 X，通过 Y 优化，方案是 Z"


def test_feature_summary_too_long_fails():
    with pytest.raises(ValidationError):
        Feature(**_valid_feature_kwargs(), summary="一" * 51)


def test_feature_legacy_desc_key():
    """历史 FEATURE.yaml 使用 desc，读取时映射到 user_input。"""
    feature = Feature.model_validate({"id": 1, "title": "001-x", "desc": "旧格式原话"})
    assert feature.user_input == "旧格式原话"


def test_feature_missing_user_input_fails():
    kw = _valid_feature_kwargs()
    del kw["user_input"]
    with pytest.raises(ValidationError) as exc:
        Feature(**kw)
    errors = exc.value.errors()
    missing = [e["loc"][0] for e in errors if e["type"] == "missing"]
    assert "user_input" in missing


def test_feature_with_full_structure():
    kw = _valid_feature_kwargs()
    kw["background"] = Background(pain_point="痛点描述", benefit="收益描述")
    kw["spec"] = [
        SceneSpec(id="spec-001", name="创建任务", module="tasks"),
        SceneSpec(id="spec-002", name="删除任务", module="tasks"),
    ]
    feature = Feature(**kw)
    assert feature.background is not None
    assert feature.background.pain_point == "痛点描述"
    assert [scene.id for scene in feature.spec] == ["spec-001", "spec-002"]


def test_feature_duplicate_spec_ids_fail():
    kw = _valid_feature_kwargs()
    kw["spec"] = [SceneSpec(id="spec-001", name="a", module="m"), SceneSpec(id="spec-001", name="b", module="m")]
    with pytest.raises(ValidationError, match="unique"):
        Feature(**kw)


def test_feature_extra_field_forbidden():
    kw = _valid_feature_kwargs()
    kw["unknown_field"] = "value"
    with pytest.raises(ValidationError) as exc:
        Feature(**kw)
    errors = exc.value.errors()
    assert any(e["type"] == "extra_forbidden" for e in errors)


def test_feature_id_range():
    kw = _valid_feature_kwargs()
    kw["id"] = 0
    with pytest.raises(ValidationError):
        Feature(**kw)
    kw["id"] = 1000
    with pytest.raises(ValidationError):
        Feature(**kw)


def test_feature_parent_children_defaults():
    """拆分字段默认空：存量 FEATURE.yaml 不受影响。"""
    feature = Feature(**_valid_feature_kwargs())
    assert feature.parent is None
    assert feature.children == []


def test_feature_parent_children_roundtrip():
    """子记 parent（权威），父记 children（派生视图）。"""
    child = Feature(**_valid_feature_kwargs(), parent=1)
    assert child.parent == 1
    parent = Feature(**_valid_feature_kwargs(), children=[2, 3])
    assert parent.children == [2, 3]


def test_feature_parent_out_of_range():
    for bad in (0, 1000):
        kw = _valid_feature_kwargs()
        kw["parent"] = bad
        with pytest.raises(ValidationError):
            Feature(**kw)


def test_feature_status_enum_values():
    """8 states: draft/exploring/designing/approved/implementing/qa-reviewing/done/cancelled."""
    from agent_factory.schema.feature import FeatureStatus
    assert len(FeatureStatus) == 8
    assert FeatureStatus.DRAFT.value == "draft"
    assert FeatureStatus.EXPLORING.value == "exploring"
    assert FeatureStatus.DESIGNING.value == "designing"
    assert FeatureStatus.APPROVED.value == "approved"
    assert FeatureStatus.IMPLEMENTING.value == "implementing"
    assert FeatureStatus.QA_REVIEWING.value == "qa-reviewing"
    assert FeatureStatus.DONE.value == "done"
    assert FeatureStatus.CANCELLED.value == "cancelled"


def test_feature_legacy_subagent_runs_dropped():
    """调度记录功能已下线：历史 FEATURE.yaml 带 subagent_runs 仍可读，写回不再带该键。"""
    legacy = dict(_valid_feature_kwargs(), subagent_runs=[
        {"id": 1, "agent": "tester", "task": "旧版验收", "dispatched_at": "2026-11-13T06:00:00Z",
         "result": "pass", "duration_s": 30},
    ])
    feature = Feature(**legacy)
    assert "subagent_runs" not in feature.model_dump(mode="json")
