"""Subagent 调度记录的持久化、重复回包及汇总口径。"""
from datetime import datetime, timezone
import json

from click.testing import CliRunner
import pytest

from agent_factory.cli import main
from agent_factory.cli.common import dump_yaml, load_yaml


@pytest.fixture
def run_feature(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / ".features" / "001-example"
    directory.mkdir(parents=True)
    path = directory / "FEATURE.yaml"
    # 存量文件：没有 subagent_runs，保留一条既有规格。
    dump_yaml(path, {
        "id": 1, "title": "001-example", "user_input": "既有需求",
        "spec": [{"id": "spec-001", "name": "既有功能", "module": "example"}],
    })
    index = directory.parent / "index.yaml"
    dump_yaml(index, {"features": [{
        "id": 1, "title": "001-example", "status": "implementing", "priority": "P2",
    }]})
    return CliRunner(), path, index


def start(runner, agent="tester", task="验收全部用例"):
    result = runner.invoke(main, ["feature", "run", "start", "1", "--agent", agent, "--task", task])
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def finish(runner, run_id, result="pass", duration=None, child_runs_file=None):
    args = ["feature", "run", "finish", "1", str(run_id), "--result", result]
    if duration is not None:
        args += ["--duration-s", str(duration)]
    if child_runs_file is not None:
        args += ["--child-runs-file", str(child_runs_file)]
    return runner.invoke(main, args)


def test_start_on_legacy_feature_preserves_spec_and_index(run_feature):
    runner, path, index = run_feature
    index_before = index.read_bytes()
    before = datetime.now(timezone.utc)
    record = start(runner)
    after = datetime.now(timezone.utc)
    assert record["id"] == 1
    assert record["result"] is None
    assert record["duration_s"] is None
    stamp = datetime.fromisoformat(record["dispatched_at"].replace("Z", "+00:00"))
    assert before <= stamp <= after
    data = load_yaml(path)
    assert len(data["subagent_runs"]) == 1
    assert data["spec"] == [{"id": "spec-001", "name": "既有功能", "module": "example"}]
    assert index.read_bytes() == index_before


def test_retry_creates_new_record_with_next_id(run_feature):
    runner, path, _ = run_feature
    first = start(runner)
    assert finish(runner, first["id"], "fail", 120).exit_code == 0
    second = start(runner, task="验收本轮修复及受影响场景")
    assert second["id"] == 2
    records = load_yaml(path)["subagent_runs"]
    assert records[0]["result"] == "fail"
    assert records[0]["duration_s"] == 120
    assert records[1]["result"] is None


def test_duplicate_finish_is_idempotent_and_preserves_known_time(run_feature):
    runner, path, _ = run_feature
    record = start(runner)
    first = finish(runner, record["id"], duration=0)
    assert first.exit_code == 0, first.output
    saved = path.read_bytes()
    second = finish(runner, record["id"], duration=0)
    assert second.exit_code == 0, second.output
    assert first.output == second.output
    assert path.read_bytes() == saved
    # 回包未携带耗时时，也不能清空已记录的 0 秒。
    assert finish(runner, record["id"]).exit_code == 0
    assert path.read_bytes() == saved
    assert len(load_yaml(path)["subagent_runs"]) == 1


@pytest.mark.parametrize("result", ["complete", "pass", "fail", "lock_busy", "interrupted"])
def test_missing_duration_stays_unknown(run_feature, result):
    runner, path, _ = run_feature
    record = start(runner, agent="developer" if result == "complete" else "tester")
    response = finish(runner, record["id"], result)
    assert response.exit_code == 0, response.output
    data = load_yaml(path)["subagent_runs"][0]
    assert data["result"] == result
    assert data["duration_s"] is None


def test_can_fill_unknown_duration_for_same_result(run_feature):
    runner, path, _ = run_feature
    record = start(runner)
    assert finish(runner, record["id"], "fail").exit_code == 0
    response = finish(runner, record["id"], "fail", 125)
    assert response.exit_code == 0, response.output
    assert load_yaml(path)["subagent_runs"][0]["duration_s"] == 125


@pytest.mark.parametrize("result,duration", [("fail", 30), ("pass", 31)])
def test_conflicting_reply_cannot_overwrite_existing_result(run_feature, result, duration):
    runner, path, _ = run_feature
    record = start(runner)
    assert finish(runner, record["id"], duration=30).exit_code == 0
    saved = path.read_bytes()
    response = finish(runner, record["id"], result, duration)
    assert response.exit_code == 3
    assert path.read_bytes() == saved


def test_other_feature_updates_preserve_run_history(run_feature):
    runner, path, _ = run_feature
    record = start(runner)
    assert finish(runner, record["id"], "fail", 17).exit_code == 0
    saved = load_yaml(path)["subagent_runs"]
    response = runner.invoke(main, ["feature", "set", "1", "user_input", "更新的需求"])
    assert response.exit_code == 0, response.output
    assert load_yaml(path)["subagent_runs"] == saved
    for field in ["subagent_runs", "subagent_runs.1.duration_s"]:
        response = runner.invoke(main, ["feature", "set", "1", field, "[]"])
        assert response.exit_code == 4
    assert load_yaml(path)["subagent_runs"] == saved


@pytest.mark.parametrize("args", [
    ["start", "1", "--agent", "unknown", "--task", "验收"],
    ["finish", "1", "1", "--result", "unknown"],
    ["finish", "1", "1", "--result", "pass", "--duration-s", "-1"],
    ["finish", "1", "1", "--result", "pass", "--duration-s", "1.5"],
    ["finish", "1", "0", "--result", "pass"],
])
def test_invalid_arguments_leave_feature_unchanged(run_feature, args):
    runner, path, _ = run_feature
    saved = path.read_bytes()
    response = runner.invoke(main, ["feature", "run"] + args)
    assert response.exit_code == 4
    assert path.read_bytes() == saved


def test_blank_task_leaves_feature_unchanged(run_feature):
    runner, path, _ = run_feature
    saved = path.read_bytes()
    response = runner.invoke(main, ["feature", "run", "start", "1", "--agent", "tester", "--task", "  "])
    assert response.exit_code == 1
    assert path.read_bytes() == saved


def test_missing_feature_and_run_return_not_found(run_feature):
    runner, path, _ = run_feature
    saved = path.read_bytes()
    args = ["feature", "run", "start", "999", "--agent", "tester", "--task", "验收"]
    assert runner.invoke(main, args).exit_code == 2
    assert runner.invoke(main, ["feature", "run", "finish", "999", "1", "--result", "pass"]).exit_code == 2
    assert finish(runner, 1).exit_code == 2
    assert path.read_bytes() == saved


def test_summary_excludes_unknown_times_and_keeps_retries(run_feature):
    runner, path, _ = run_feature
    first = start(runner, "developer", "首次实现")
    assert finish(runner, first["id"], "complete", 30).exit_code == 0
    second = start(runner, "developer", "修复 tester 问题")
    assert finish(runner, second["id"], "fail", 0).exit_code == 0
    third = start(runner, "developer", "重试实现")
    assert finish(runner, third["id"], "interrupted").exit_code == 0
    start(runner, "tester", "验收全部用例")
    response = runner.invoke(main, ["feature", "show", "1"])
    assert response.exit_code == 0, response.output
    assert "| developer | 3 | 2 | 1 | 30 | 15.0 | 1 |" in response.output
    assert "| tester | 1 | 0 | 1 | 0 | 未知 | 0 |" in response.output
    assert "进行中 / 待核实" in response.output
    assert "累计耗时不等于用户等待时间" in response.output
    response = runner.invoke(main, ["feature", "show", "1", "--format", "json"])
    assert response.exit_code == 0
    assert len(json.loads(response.output)["subagent_runs"]) == 4
    assert "subagent_summary" not in load_yaml(path)


@pytest.mark.parametrize("cmd", [[], ["start"], ["finish"]])
def test_run_commands_have_help(run_feature, cmd):
    runner, _, _ = run_feature
    response = runner.invoke(main, ["feature", "run"] + cmd + ["--help"])
    assert response.exit_code == 0


def child_run(run_id=1, agent="qa-static", **updates):
    record = dict(id=run_id, agent=agent, task="本轮分项检查",
                  dispatched_at="2026-11-24T11:00:00Z",
                  task_id=f"task-{run_id}", result="pass", duration_s=12)
    return dict(record, **updates)


def child_file(path, records):
    target = path.parent / "evidence" / "round-1" / "child-runs.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    return target


def seed_legacy_children(path, run_id, records):
    """模拟下线前已持久化的子任务，不通过新调度入口创建。"""
    data = load_yaml(path)
    parent = next(run for run in data["subagent_runs"] if run["id"] == run_id)
    parent["child_runs"] = records
    dump_yaml(path, data)


def test_child_runs_persist_idempotently_without_changing_spec(run_feature):
    runner, path, index = run_feature
    index_before = index.read_bytes()
    spec_before = load_yaml(path)["spec"]
    record = start(runner)
    seed_legacy_children(path, record["id"], [child_run(3), child_run(), child_run(2)])
    source = child_file(path, [child_run(3), child_run(), child_run(2)])
    reply = finish(runner, record["id"], duration=30, child_runs_file=source)
    assert reply.exit_code == 0, reply.output
    children = json.loads(reply.output)["child_runs"]
    assert [child["id"] for child in children] == [1, 2, 3]
    data = load_yaml(path)
    assert data["subagent_runs"][0]["child_runs"] == children
    assert data["spec"] == spec_before
    assert index.read_bytes() == index_before
    saved = path.read_bytes()
    assert finish(runner, record["id"], duration=30, child_runs_file=source).output == reply.output
    assert path.read_bytes() == saved
    assert finish(runner, record["id"]).exit_code == 0
    assert path.read_bytes() == saved


@pytest.mark.parametrize("incoming", [
    {}, [42], [child_run(), child_run()],
    [child_run(), child_run(2, task_id="task-1")],
    [child_run(agent="developer")], [child_run(duration_s=-1)],
    [child_run(result="lock_busy")], [child_run(result="fail")],
    [child_run(result=None, duration_s=None)],
])
def test_invalid_child_file_leaves_parent_and_index_unchanged(run_feature, incoming):
    runner, path, index = run_feature
    record = start(runner)
    source = child_file(path, incoming)
    before = path.read_bytes(), index.read_bytes()
    reply = finish(runner, record["id"], duration=30, child_runs_file=source)
    assert reply.exit_code == 1, reply.output
    assert (path.read_bytes(), index.read_bytes()) == before


def test_malformed_child_json_leaves_parent_unchanged(run_feature):
    runner, path, _ = run_feature
    record = start(runner)
    source = child_file(path, [])
    source.write_text("[{", encoding="utf-8")
    saved = path.read_bytes()
    reply = finish(runner, record["id"], child_runs_file=source)
    assert reply.exit_code == 1
    assert path.read_bytes() == saved


@pytest.mark.parametrize("agent", ["developer"])
def test_cli_rejects_children_on_nonqa_parent(run_feature, agent):
    runner, path, _ = run_feature
    record = start(runner, agent)
    source = child_file(path, [child_run()])
    saved = path.read_bytes()
    reply = finish(runner, record["id"], "complete", child_runs_file=source)
    assert reply.exit_code == 1, reply.output
    assert path.read_bytes() == saved


def test_unknown_child_fields_can_be_filled_and_known_values_cannot_be_cleared(run_feature):
    runner, path, _ = run_feature
    record = start(runner)
    seed_legacy_children(path, record["id"], [child_run(task_id=None, result=None, duration_s=None)])
    source = child_file(path, [child_run(task_id=None, result=None, duration_s=None)])
    assert finish(runner, record["id"], "fail", child_runs_file=source).exit_code == 0
    child_file(path, [child_run(duration_s=0)])
    reply = finish(runner, record["id"], "fail", child_runs_file=source)
    assert reply.exit_code == 0, reply.output
    saved = path.read_bytes()
    child_file(path, [child_run(task_id=None, result=None, duration_s=None)])
    assert finish(runner, record["id"], "fail", child_runs_file=source).exit_code == 0
    assert path.read_bytes() == saved
    child = load_yaml(path)["subagent_runs"][0]["child_runs"][0]
    assert child["task_id"] == "task-1"
    assert child["result"] == "pass"
    assert child["duration_s"] == 0


def test_same_child_result_can_fill_unknown_duration(run_feature):
    runner, path, _ = run_feature
    record = start(runner)
    seed_legacy_children(path, record["id"], [child_run(duration_s=None)])
    source = child_file(path, [child_run(duration_s=None)])
    assert finish(runner, record["id"], child_runs_file=source).exit_code == 0
    child_file(path, [child_run(duration_s=15)])
    reply = finish(runner, record["id"], child_runs_file=source)
    assert reply.exit_code == 0, reply.output
    assert load_yaml(path)["subagent_runs"][0]["child_runs"][0]["duration_s"] == 15


@pytest.mark.parametrize("updates", [
    {"agent": "qa-ut"}, {"task": "不同任务"},
    {"dispatched_at": "2026-11-24T11:00:01Z"}, {"task_id": "different-task"},
    {"result": "fail"}, {"duration_s": 13},
])
def test_conflicting_child_reply_cannot_overwrite_history(run_feature, updates):
    runner, path, _ = run_feature
    record = start(runner)
    seed_legacy_children(path, record["id"], [child_run()])
    source = child_file(path, [child_run()])
    assert finish(runner, record["id"], "fail", child_runs_file=source).exit_code == 0
    saved = path.read_bytes()
    child_file(path, [child_run(**updates)])
    reply = finish(runner, record["id"], "fail", child_runs_file=source)
    assert reply.exit_code == 3, reply.output
    assert path.read_bytes() == saved


def test_new_child_retry_is_rejected_without_losing_legacy_attempts(run_feature):
    runner, path, _ = run_feature
    record = start(runner)
    seed_legacy_children(path, record["id"], [child_run(result="fail"), child_run(2)])
    source = child_file(path, [child_run(result="fail"), child_run(2)])
    assert finish(runner, record["id"], "fail", child_runs_file=source).exit_code == 0
    child_file(path, [child_run(3, "qa-static")])
    before = path.read_bytes()
    reply = finish(runner, record["id"], "fail", child_runs_file=source)
    assert reply.exit_code == 1, reply.output
    assert "已下线" in reply.output
    assert path.read_bytes() == before
    children = load_yaml(path)["subagent_runs"][0]["child_runs"]
    assert [child["id"] for child in children] == [1, 2]
    assert [child["result"] for child in children] == ["fail", "pass"]


def test_pass_with_retried_child_has_separate_parent_and_child_statistics(run_feature):
    runner, path, _ = run_feature
    record = start(runner)
    children = [
        child_run(duration_s=10, result="fail", task="首次静态 | 检查"),
        child_run(2, duration_s=None), child_run(3, duration_s=20),
        child_run(4, "qa-static", duration_s=12),
    ]
    seed_legacy_children(path, record["id"], children)
    source = child_file(path, children)
    reply = finish(runner, record["id"], duration=60, child_runs_file=source)
    assert reply.exit_code == 0, reply.output
    shown = runner.invoke(main, ["feature", "show", "1"])
    assert shown.exit_code == 0, shown.output
    assert "| tester | 1 | 1 | 0 | 60 | 60.0 | 0 |" in shown.output
    assert "| qa-static | 4 | 3 | 1 | 42 | 14.0 | 1 |" in shown.output
    assert "首次静态 \\| 检查" in shown.output
    assert "子任务单独统计，不加到父 tester 耗时" in shown.output
    shown = runner.invoke(main, ["feature", "show", "1", "--format", "json"])
    assert len(json.loads(shown.output)["subagent_runs"][0]["child_runs"]) == 4
    assert len(load_yaml(path)["subagent_runs"]) == 1


def test_lock_busy_preserves_completed_static_check(run_feature):
    runner, path, _ = run_feature
    record = start(runner)
    seed_legacy_children(path, record["id"], [child_run()])
    source = child_file(path, [child_run()])
    reply = finish(runner, record["id"], "lock_busy", duration=20, child_runs_file=source)
    assert reply.exit_code == 0, reply.output
    saved = load_yaml(path)["subagent_runs"][0]
    assert saved["result"] == "lock_busy"
    assert [child["result"] for child in saved["child_runs"]] == ["pass"]


@pytest.mark.parametrize("agent", ["qa-static", "qa-ut", "qa-e2e"])
def test_retired_child_cannot_be_added_to_new_run(run_feature, agent):
    runner, path, index = run_feature
    record = start(runner)
    source = child_file(path, [child_run(agent=agent)])
    before = path.read_bytes(), index.read_bytes()
    reply = finish(runner, record["id"], "pass", child_runs_file=source)
    assert reply.exit_code == 1, reply.output
    assert "已下线" in reply.output
    assert (path.read_bytes(), index.read_bytes()) == before


def test_retired_children_remain_readable_and_idempotent(run_feature):
    runner, path, index = run_feature
    record = start(runner)
    # 已有执行记录保留原角色、结果与耗时，常规写回不能丢掉历史。
    data = load_yaml(path)
    children = [child_run(), child_run(2, "qa-ut"), child_run(3, "qa-e2e")]
    data["subagent_runs"][0].update(result="pass", duration_s=30, child_runs=children)
    dump_yaml(path, data)
    index_before = index.read_bytes()
    shown = runner.invoke(main, ["feature", "show", "1", "--format", "json"])
    assert shown.exit_code == 0, shown.output
    restored = json.loads(shown.output)["subagent_runs"][0]["child_runs"]
    assert [child["agent"] for child in restored] == ["qa-static", "qa-ut", "qa-e2e"]
    source = child_file(path, restored)
    before = path.read_bytes()
    reply = finish(runner, record["id"], "pass", duration=30, child_runs_file=source)
    assert reply.exit_code == 0, reply.output
    assert path.read_bytes() == before
    assert index.read_bytes() == index_before


@pytest.mark.parametrize("result", [None, "pass"])
def test_legacy_qa_acceptance_record_remains_readable_and_finishable(run_feature, result):
    runner, path, index = run_feature
    data = load_yaml(path)
    data["subagent_runs"] = [{
        "id": 1, "agent": "qa", "task": "旧版验收", "qa_mode": "acceptance",
        "dispatched_at": "2026-11-13T06:00:00Z", "result": result,
        "duration_s": 30 if result else None,
    }]
    dump_yaml(path, data)
    index_before = index.read_bytes()
    for output_format in ("json", "yaml", "markdown"):
        shown = runner.invoke(main, ["feature", "show", "1", "--format", output_format])
        assert shown.exit_code == 0, shown.output
    reply = finish(runner, 1, "pass", duration=30)
    assert reply.exit_code == 0, reply.output
    new = start(runner, task="新版验收")
    assert new["id"] == 2 and new["agent"] == "tester"
    saved = load_yaml(path)["subagent_runs"]
    assert saved[0]["agent"] == "qa" and saved[0]["result"] == "pass"
    assert index.read_bytes() == index_before


def test_new_dispatch_uses_tester_and_rejects_old_qa_name(run_feature):
    runner, path, _ = run_feature
    before = path.read_bytes()
    rejected = runner.invoke(main, ["feature", "run", "start", "1", "--agent", "qa",
                                    "--task", "旧角色不再调度"])
    assert rejected.exit_code == 4
    assert path.read_bytes() == before
    accepted = runner.invoke(main, ["feature", "run", "start", "1", "--agent", "tester",
                                    "--qa-mode", "acceptance", "--task", "验收"])
    assert accepted.exit_code == 0, accepted.output
    record = json.loads(accepted.output)
    assert record["agent"] == "tester" and record["qa_mode"] == "acceptance"


def test_new_dispatch_rejects_poc(run_feature):
    runner, _, _ = run_feature
    rejected = runner.invoke(main, ["feature", "run", "start", "1", "--agent", "poc",
                                    "--task", "技术可行性验证"])
    assert rejected.exit_code != 0
    assert "poc" in rejected.output


@pytest.mark.parametrize("parent_agent", ["qa", "tester"])
@pytest.mark.parametrize("child_agent", ["qa-static", "qa-ut", "qa-e2e"])
def test_retired_pending_child_can_finish_without_new_dispatch(run_feature, parent_agent, child_agent):
    runner, path, index = run_feature
    record = start(runner)
    data = load_yaml(path)
    data["subagent_runs"][0]["agent"] = parent_agent
    dump_yaml(path, data)
    seed_legacy_children(path, record["id"], [
        child_run(agent=child_agent, task_id=None, result=None, duration_s=None),
    ])
    index_before = index.read_bytes()
    source = child_file(path, [child_run(agent=child_agent, duration_s=15)])
    reply = finish(runner, record["id"], "pass", duration=30, child_runs_file=source)
    assert reply.exit_code == 0, reply.output
    saved = load_yaml(path)["subagent_runs"][0]
    assert saved["agent"] == parent_agent
    assert saved["child_runs"][0]["agent"] == child_agent
    assert saved["child_runs"][0]["result"] == "pass"
    assert saved["child_runs"][0]["duration_s"] == 15
    assert index.read_bytes() == index_before


def test_retired_test_writer_dispatch_is_rejected_without_writing(run_feature):
    """test-writer 已下线：--agent 不接受，不写记录；历史记录仍可读。"""
    runner, path, index = run_feature
    before = path.read_bytes(), index.read_bytes()
    reply = runner.invoke(main, ["feature", "run", "start", "1", "--agent", "test-writer", "--task", "编写用例"])
    assert reply.exit_code == 4, reply.output
    assert (path.read_bytes(), index.read_bytes()) == before
    # 历史 test-writer 记录仍能读取与展示
    data = load_yaml(path)
    data["subagent_runs"] = [{"id": 1, "agent": "test-writer", "task": "历史用例编写",
                              "dispatched_at": "2026-11-01T00:00:00Z", "result": "pass", "duration_s": 60}]
    dump_yaml(path, data)
    shown = runner.invoke(main, ["feature", "show", "1", "--format", "json"])
    assert shown.exit_code == 0 and "test-writer" in shown.output
