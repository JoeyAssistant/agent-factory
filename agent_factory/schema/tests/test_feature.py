# agent_factory/schema/tests/test_feature.py
import pytest
from pydantic import ValidationError

from agent_factory.schema.feature import Background, E2ETestCase, ModuleSpec, Feature, Observation, QaCheckRun, SubagentRun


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


# === ModuleSpec 测试 ===

def test_module_spec_functions():
    ms = ModuleSpec(functions=["fn1", "fn2"])
    assert ms.functions == ["fn1", "fn2"]


def test_module_spec_extra_forbidden():
    with pytest.raises(ValidationError):
        ModuleSpec(functions=[], extra="x")


# === E2ETestCase 测试 ===

def test_e2e_test_case_valid():
    tc = E2ETestCase(
        name="t1", precondition="p",
        inputs={"device_name": "XYANGS-RT-AS5PR-008"},
        steps=["step1", "step2"],
        observations=[Observation(check="日志行", expect="含 xxx")],
        cleanup=["rm -f /tmp/qa-case1.json", "stop backend service"],
    )
    assert tc.name == "t1"
    assert isinstance(tc.steps, list) and len(tc.steps) == 2
    assert len(tc.observations) == 1
    assert len(tc.cleanup) == 2


def test_e2e_test_case_cleanup_defaults_empty():
    """历史 FEATURE.yaml 无 cleanup 字段仍可解析；非空约束在写入/审批时校验。"""
    tc = E2ETestCase(name="t1", precondition="p")
    assert tc.cleanup == []


def test_e2e_test_case_cleanup_na_valid():
    """不需要/不涉及清理时，显式写 "N/A"。"""
    tc = E2ETestCase(name="t1", precondition="p", cleanup="N/A")
    assert tc.cleanup == "N/A"


def test_e2e_test_case_cleanup_invalid_sentinel_fails():
    with pytest.raises(ValidationError):
        E2ETestCase(name="t1", precondition="p", cleanup="n/a")


def test_observation_missing_expect_fails():
    with pytest.raises(ValidationError):
        Observation(check="x")  # missing expect


def test_e2e_test_case_extra_forbidden():
    with pytest.raises(ValidationError):
        E2ETestCase(name="t1", precondition="p", steps=["s"], observations=[], extra="x")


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
    assert feature.spec == {}
    assert feature.e2e_test_cases == []
    assert feature.subagent_runs == []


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
    kw["spec"] = {
        "example_module": ModuleSpec(functions=["录入"]),
        "report": ModuleSpec(functions=["汇总"]),
    }
    kw["e2e_test_cases"] = [
        E2ETestCase(name="用例1", precondition="空数据", steps=["执行add"], observations=[Observation(check="add 结果", expect="有记录")]),
        E2ETestCase(name="用例2", precondition="有数据", steps=["执行list"], observations=[Observation(check="list 结果", expect="返回列表")]),
    ]
    feature = Feature(**kw)
    assert feature.background is not None
    assert feature.background.pain_point == "痛点描述"
    assert len(feature.spec) == 2
    assert "example_module" in feature.spec
    assert "report" in feature.spec
    assert len(feature.e2e_test_cases) == 2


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


def _valid_subagent_run():
    return dict(id=1, agent="tester", task="验收全部用例", dispatched_at="2026-11-13T14:00:00+08:00")


def test_subagent_run_normalizes_timestamp_to_utc_and_roundtrips():
    run = SubagentRun(**_valid_subagent_run(), result="pass", duration_s=0)
    assert run.model_dump(mode="json")["dispatched_at"] == "2026-11-13T06:00:00Z"
    feature = Feature(**_valid_feature_kwargs(), subagent_runs=[run])
    restored = Feature.model_validate(feature.model_dump(mode="json"))
    assert restored.subagent_runs == [run]


@pytest.mark.parametrize("field,value", [
    ("id", 0), ("id", True), ("agent", "unknown"), ("task", "  "),
    ("dispatched_at", "2026-11-13T06:00:00"),
    ("duration_s", -1), ("duration_s", 1.5), ("duration_s", True),
    ("result", "running"), ("extra", "unexpected"),
])
def test_invalid_subagent_run_rejected(field, value):
    data = dict(_valid_subagent_run(), result="pass", duration_s=10)
    data[field] = value
    with pytest.raises(ValidationError):
        SubagentRun(**data)


def test_pending_run_cannot_claim_measured_duration():
    with pytest.raises(ValidationError):
        SubagentRun(**_valid_subagent_run(), duration_s=10)


def test_duplicate_subagent_run_ids_rejected():
    run = _valid_subagent_run()
    with pytest.raises(ValidationError):
        Feature(**_valid_feature_kwargs(), subagent_runs=[run, run])


def _valid_qa_child(**updates):
    data = dict(id=1, agent="qa-static", task="设计合规检查",
                dispatched_at="2026-11-13T14:01:00+08:00",
                task_id="static-task", result="pass", duration_s=12)
    return dict(data, **updates)


def test_qa_child_roundtrip_and_legacy_default():
    assert SubagentRun(**_valid_subagent_run()).child_runs == []
    child = QaCheckRun(**_valid_qa_child())
    assert child.model_dump(mode="json")["dispatched_at"] == "2026-11-13T06:01:00Z"
    run = SubagentRun(**_valid_subagent_run(), result="pass", duration_s=20,
                      child_runs=[child])
    feature = Feature(**_valid_feature_kwargs(), subagent_runs=[run])
    restored = Feature.model_validate(feature.model_dump(mode="json"))
    assert restored.subagent_runs == [run]


@pytest.mark.parametrize("field,value", [
    ("id", 0), ("id", True), ("agent", "developer"), ("task", "  "),
    ("task_id", ""), ("dispatched_at", "2026-11-13T06:01:00"),
    ("duration_s", -1), ("duration_s", 1.5), ("duration_s", True),
    ("result", "complete"), ("result", "lock_busy"), ("extra", "unexpected"),
])
def test_invalid_qa_child_rejected(field, value):
    data = _valid_qa_child()
    data[field] = value
    with pytest.raises(ValidationError):
        QaCheckRun(**data)


def test_pending_qa_child_cannot_claim_duration():
    with pytest.raises(ValidationError):
        QaCheckRun(**_valid_qa_child(result=None))


def test_legacy_e2e_child_lock_result_remains_readable():
    child = QaCheckRun(**_valid_qa_child(agent="qa-e2e", result="lock_busy"))
    run = SubagentRun(**_valid_subagent_run(), result="lock_busy", child_runs=[child])
    assert run.child_runs[0].result == "lock_busy"


@pytest.mark.parametrize("agent", ["developer", "poc"])
def test_children_only_allowed_for_qa(agent):
    data = dict(_valid_subagent_run(), agent=agent)
    with pytest.raises(ValidationError):
        SubagentRun(**data, child_runs=[_valid_qa_child()])


def test_historical_poc_run_remains_readable_but_is_not_dispatchable():
    from agent_factory.schema.feature import FeatureSubagent
    historical = SubagentRun(**{**_valid_subagent_run(), "agent": "poc", "result": "complete"})
    assert historical.agent == "poc"
    assert "poc" not in FeatureSubagent.__args__


@pytest.mark.parametrize("second", [
    _valid_qa_child(task_id="another-task"),
    _valid_qa_child(id=2),
])
def test_duplicate_child_ids_or_task_ids_rejected(second):
    with pytest.raises(ValidationError):
        SubagentRun(**_valid_subagent_run(), child_runs=[_valid_qa_child(), second])


@pytest.mark.parametrize("result", [None, "fail", "interrupted", "lock_busy"])
def test_parent_pass_rejects_nonpassing_latest_child(result):
    child = _valid_qa_child(agent="qa-e2e", result=result,
                            duration_s=None if result is None else 12)
    with pytest.raises(ValidationError):
        SubagentRun(**_valid_subagent_run(), result="pass", child_runs=[child])


def test_parent_pass_uses_latest_attempt_and_preserves_failure_history():
    failed = _valid_qa_child(result="fail")
    retry = _valid_qa_child(id=2, task_id="retry-task", duration_s=18)
    # 列表顺序不决定最新一次执行，执行编号决定。
    run = SubagentRun(**_valid_subagent_run(), result="pass", duration_s=25,
                      child_runs=[retry, failed])
    assert len(run.child_runs) == 2
    assert run.child_runs[1].result == "fail"
    assert run.duration_s == 25


def test_child_ids_are_local_to_parent_run_and_unknown_task_ids_allowed():
    children = [_valid_qa_child(task_id=None), _valid_qa_child(id=2, task_id=None)]
    first = SubagentRun(**_valid_subagent_run(), child_runs=children)
    second = SubagentRun(**dict(_valid_subagent_run(), id=2), child_runs=children)
    feature = Feature(**_valid_feature_kwargs(), subagent_runs=[first, second])
    assert len(feature.subagent_runs) == 2


def test_qa_mode_legacy_default_and_design_review_roundtrip():
    legacy = SubagentRun(**_valid_subagent_run())
    assert legacy.qa_mode is None and legacy.basis_digest is None
    review = SubagentRun(**_valid_subagent_run(), qa_mode="e2e-design-review",
                         basis_digest="a" * 64, result="pass", duration_s=60)
    restored = SubagentRun.model_validate(review.model_dump(mode="json"))
    assert restored == review and restored.child_runs == []
    assert restored.is_e2e_design_review
    assert not legacy.is_e2e_design_review


@pytest.mark.parametrize("result", [None, "pass", "fail", "interrupted"])
def test_dedicated_design_review_roundtrip(result):
    data = dict(_valid_subagent_run(), agent="qa-design-review", basis_digest="a" * 64, result=result)
    review = SubagentRun(**data)
    assert review.is_e2e_design_review and review.qa_mode is None
    restored = SubagentRun.model_validate(review.model_dump(mode="json"))
    assert restored == review
    assert "is_e2e_design_review" not in review.model_dump(mode="json")


@pytest.mark.parametrize("updates", [
    {"agent": "developer", "qa_mode": "acceptance"},
    {"agent": "poc", "qa_mode": "e2e-design-review", "basis_digest": "a" * 64},
    {"qa_mode": "e2e-design-review"},
    {"qa_mode": "e2e-design-review", "basis_digest": "bad"},
    {"qa_mode": "e2e-design-review", "basis_digest": "A" * 64},
    {"qa_mode": "e2e-design-review", "basis_digest": "a" * 64, "child_runs": [_valid_qa_child()]},
    {"qa_mode": "e2e-design-review", "basis_digest": "a" * 64, "result": "complete"},
    {"qa_mode": "e2e-design-review", "basis_digest": "a" * 64, "result": "lock_busy"},
    {"qa_mode": "acceptance", "basis_digest": "a" * 64},
    {"basis_digest": "a" * 64},
    {"qa_mode": "unknown"},
    {"agent": "qa-design-review"},
    {"agent": "qa-design-review", "basis_digest": "bad"},
    {"agent": "qa-design-review", "basis_digest": "a" * 64, "qa_mode": "acceptance"},
    {"agent": "qa-design-review", "basis_digest": "a" * 64, "qa_mode": "e2e-design-review"},
    {"agent": "qa-design-review", "basis_digest": "a" * 64, "child_runs": [_valid_qa_child()]},
    {"agent": "qa-design-review", "basis_digest": "a" * 64, "result": "complete"},
    {"agent": "qa-design-review", "basis_digest": "a" * 64, "result": "lock_busy"},
])
def test_invalid_qa_work_mode_rejected(updates):
    with pytest.raises(ValidationError):
        SubagentRun(**dict(_valid_subagent_run(), **updates))
