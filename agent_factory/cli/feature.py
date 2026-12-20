# agent_factory/cli/feature.py
"""feature command group."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import get_args

import click
import yaml
from pydantic import ValidationError

from agent_factory.cli.common import (
    dump_yaml, find_feature_dir, format_error, headline, load_yaml, next_feature_id, pad,
    truncate_display,
)
from agent_factory.cli.worktree import WORKTREE_SUBDIR
from agent_factory.schema import Feature, FeatureIndex, FeatureIndexItem
from agent_factory.schema.enums import Priority
from agent_factory.schema.feature import (
    FeatureStatus, FeatureSubagent, QaCheckRun, QaMode, SceneSpec, SubagentResult,
)


def _feature_doc() -> str:
    """读 doc/feature.md 原文作为 group help（设计文档 = help 唯一真值）.

    click 会对 help 文本按段落 rewrap（换行被压扁）；在每个段落前插 \\b
    标记可让该段原样输出，保留 feature.md 的原始换行。
    """
    p = Path(__file__).resolve().parent.parent / "doc" / "feature.md"
    if not p.exists():
        return "Operate feature FEATURE.yaml."
    return "\n\b\n" + p.read_text().replace("\n\n", "\n\n\b\n")


@click.group("feature", help=_feature_doc())
def feature_group() -> None:
    """Operate feature FEATURE.yaml."""


@feature_group.command("new")
@click.option("--title", required=True, help="Human-readable title")
@click.option("--slug", required=True, help="Directory slug (kebab-case)")
@click.option("--user-input", required=True, help="User's original request input (preserved verbatim)")
@click.option(
    "--priority",
    type=click.Choice([p.value for p in Priority]),
    default=Priority.P2.value,
    help="Priority (default: P2)",
)
@click.option("--summary", default=None,
              help="一句话总结（≤50 字）：以「支持 xxx / 解决 xxx」开头（后续可用 feature set 补）")
def new(title: str, slug: str, user_input: str, priority: str,
        summary: str | None) -> None:
    """Create new feature (status=draft).

    Directory name: <NNN>-<slug> (e.g., 001-example-feature).
    Both FEATURE.yaml 'title' field and index 'title' field use the directory name.
    """
    import re
    if not re.match(r"^[a-z][a-z0-9-]*$", slug):
        click.echo(format_error(
            "InvalidSlug",
            f"Slug must be kebab-case (lowercase letters/digits/hyphens): {slug}",
            None,
        ), err=True)
        sys.exit(4)

    feature_id = next_feature_id()
    dir_name = f"{feature_id:03d}-{slug}"
    feature_dir = Path(".features") / dir_name
    if feature_dir.exists():
        click.echo(format_error("FileExists", f"Directory already exists: {feature_dir}", str(feature_dir)), err=True)
        sys.exit(1)

    # Build Feature object (validates immediately)
    try:
        feature = Feature(
            id=feature_id,
            title=dir_name,  # title field = directory name
            user_input=user_input,
            summary=summary,
        )
    except ValidationError as exc:
        click.echo(format_error("ValidationError", str(exc), None), err=True)
        sys.exit(1)

    # Create directory + FEATURE.yaml
    feature_dir.mkdir(parents=True)
    feat_path = feature_dir / "FEATURE.yaml"
    dump_yaml(feat_path, feature)

    # Update index.yaml
    idx_path = Path(".features") / "index.yaml"
    idx = FeatureIndex.model_validate(load_yaml(idx_path)) if idx_path.exists() else FeatureIndex()
    idx.features.append(FeatureIndexItem(
        id=feature_id,
        title=dir_name,  # index title = directory name
        status=FeatureStatus.DRAFT,
        priority=Priority(priority),
    ))
    dump_yaml(idx_path, idx)

    click.echo(f"Created feature {feature_id}: {dir_name}")


# Fields that route to FEATURE.yaml (plain scalars)
SCALAR_FIELDS = {"user_input", "summary", "source_issue"}

# Subfields of background that can be set individually
BACKGROUND_SUBFIELDS = {"pain_point", "benefit"}


@feature_group.command("set")
@click.argument("feature_id", type=int)
@click.argument("field")
@click.argument("value", required=False)
@click.option("--file", "file_path", type=click.Path(exists=True, path_type=Path),
              help="Read value from file")
def set_field(feature_id: int, field: str, value: str | None,
              file_path: Path | None) -> None:
    """Update FEATURE.yaml. 可写字段：user_input / source_issue / summary / background(.pain_point / .benefit) / spec / deploy；title 不可改。

    传值约定：多行长文本（user_input / background / spec 等）统一 `--file <path>` 传值——
    inline 传参在含引号 / $ / 反引号 / # 时 shell 转义不可靠，内容会静默截断或损坏；
    --file 原样读入零转义。
    """
    # --- parse field path ---
    head, _, sub = field.partition(".")

    # Plain scalar fields
    if head in SCALAR_FIELDS and not sub:
        new_value = _read_value(value, file_path)
        _set_plain(feature_id, head, new_value); return

    # Background paths
    if head == "background":
        if sub in BACKGROUND_SUBFIELDS:
            new_value = _read_value(value, file_path)
            _set_background_sub(feature_id, sub, new_value); return
        if not sub:
            if not file_path:
                click.echo(format_error("InvalidArgs",
                    "background 整体写入需 --file（yaml: {pain_point, benefit}）", None), err=True)
                sys.exit(4)
            _set_background_whole(feature_id, file_path); return

    # spec whole list
    if field == "spec":
        if not file_path:
            click.echo(format_error("InvalidArgs",
                "spec 整列表替换需 --file（yaml: list of {id, name, module}；id 形如 spec-001）", None), err=True)
            sys.exit(4)
        _set_spec(feature_id, file_path); return

    # deploy whole list
    if field == "deploy":
        if not file_path:
            click.echo(format_error("InvalidArgs",
                "deploy 整列表替换需 --file（yaml: list of str，一条一行；无上线变更写 []）",
                None), err=True)
            sys.exit(4)
        _set_deploy(feature_id, file_path); return

    _invalid_field(field)


def _read_value(value: str | None, file_path: Path | None) -> str:
    """Read value from --file or inline argument."""
    if file_path:
        return file_path.read_text()
    if value is not None:
        return value
    click.echo(format_error("MissingValue", "Either VALUE or --file required", None), err=True)
    sys.exit(4)


def _invalid_field(field: str) -> None:
    """Exit with invalid field error."""
    click.echo(format_error("InvalidField",
        f"Field '{field}' not supported. 合法形式：user_input / source_issue / background "
        f"/ background.pain_point / background.benefit / spec / deploy",
        None), err=True)
    sys.exit(4)


def _load_feature(feature_id: int) -> tuple[Path, dict]:
    """Load feature FEATURE.yaml, returning (path, data dict)."""
    try:
        feature_dir = find_feature_dir(feature_id)
    except FileNotFoundError as exc:
        click.echo(format_error("NotFound", str(exc), None), err=True)
        sys.exit(2)
    path = feature_dir / "FEATURE.yaml"
    return path, load_yaml(path)


def _save(feature_id: int, path: Path, data: dict, *, quiet: bool = False) -> None:
    """Validate and save feature data."""
    try:
        feature = Feature.model_validate(data)
    except ValidationError as exc:
        click.echo(format_error("ValidationError", str(exc), str(path)), err=True)
        sys.exit(1)
    dump_yaml(path, feature)
    if not quiet:
        click.echo(f"Updated feature {feature_id}")


def _set_plain(feature_id: int, key: str, new_value: str) -> None:
    path, data = _load_feature(feature_id)
    data[key] = new_value
    _save(feature_id, path, data)


def _set_background_sub(feature_id: int, sub: str, new_value: str) -> None:
    path, data = _load_feature(feature_id)
    bg = data.get("background") or {}
    bg[sub] = new_value
    data["background"] = bg
    _save(feature_id, path, data)


def _set_background_whole(feature_id: int, file_path: Path) -> None:
    path, data = _load_feature(feature_id)
    data["background"] = yaml.safe_load(file_path.read_text())
    _save(feature_id, path, data)


def _set_spec(feature_id: int, file_path: Path) -> None:
    path, data = _load_feature(feature_id)
    items = yaml.safe_load(file_path.read_text())
    if items is None:
        items = []
    if not isinstance(items, list):
        click.echo(format_error("ValidationError", "spec 必须是列表（yaml: list of {id, name, module}）", str(file_path)), err=True)
        sys.exit(1)
    try:
        scenes = [SceneSpec.model_validate(item) for item in items]
    except ValidationError as exc:
        click.echo(format_error("ValidationError", str(exc), str(file_path)), err=True)
        sys.exit(1)
    data["spec"] = [scene.model_dump(mode="json") for scene in scenes]
    try:
        Feature.model_validate(data)
    except ValidationError as exc:
        click.echo(format_error("ValidationError", str(exc), str(path)), err=True)
        sys.exit(1)
    _save(feature_id, path, data)


def _validate_deploy(items) -> list[str]:
    """deploy 必须是字符串列表，每条非空（防占位式空条目）。"""
    if not isinstance(items, list):
        return ["deploy 必须是字符串列表（无上线变更写 []）"]
    issues = []
    for i, item in enumerate(items, 1):
        if not isinstance(item, str) or not item.strip():
            issues.append(f"deploy[{i}] 必须是非空字符串")
    return issues


def _set_deploy(feature_id: int, file_path: Path) -> None:
    path, data = _load_feature(feature_id)
    items = yaml.safe_load(file_path.read_text())
    if items is None:
        items = []
    issues = _validate_deploy(items)
    if issues:
        click.echo(format_error("ValidationError", "; ".join(issues), str(file_path)), err=True)
        sys.exit(1)
    data["deploy"] = items
    _save(feature_id, path, data)


@feature_group.group("run")
def run_group() -> None:
    """创建和补全 subagent 调度记录（唯一数据源：FEATURE.yaml）。"""


def _load_run_feature(feature_id: int) -> tuple[Path, Feature]:
    path, data = _load_feature(feature_id)
    try:
        return path, Feature.model_validate(data)
    except ValidationError as exc:
        click.echo(format_error("ValidationError", str(exc), str(path)), err=True)
        sys.exit(1)


@run_group.command("start")
@click.argument("feature_id", type=int)
@click.option("--agent", required=True, type=click.Choice(get_args(FeatureSubagent)))
@click.option("--task", required=True, help="本次任务描述，如首次实现、修复 tester 问题")
@click.option("--qa-mode", type=click.Choice(get_args(QaMode)), default=None,
              help="正式 tester 验收标记 acceptance")
def run_start(feature_id: int, agent: str, task: str, qa_mode: str | None = None) -> None:
    """调度前创建记录，自动分配 id 和 UTC 调度时间，输出该记录 JSON。

    result / duration_s 初始为空。重试调度需新建记录；创建命令结果不明时，
    先 feature show 核对是否已写入，避免重复创建。
    """
    path, feature = _load_run_feature(feature_id)
    data = feature.model_dump(mode="json")
    record = {
        "id": max((run.id for run in feature.subagent_runs), default=0) + 1,
        "agent": agent,
        "task": task,
        "dispatched_at": datetime.now(timezone.utc).isoformat(),
        "result": None,
        "duration_s": None,
    }
    if qa_mode is not None:
        record["qa_mode"] = qa_mode
    data["subagent_runs"].append(record)
    _save(feature_id, path, data, quiet=True)
    click.echo(json.dumps(record, ensure_ascii=False))


@run_group.command("finish")
@click.argument("feature_id", type=int)
@click.argument("run_id", type=click.IntRange(min=1))
@click.option("--result", required=True, type=click.Choice(get_args(SubagentResult)))
@click.option("--duration-s", type=click.IntRange(min=0), default=None,
              help="subagent 返回的实际整数秒耗时；未知时省略，不估算")
@click.option("--child-runs-file", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              default=None, help="兼容补全已有验收子任务记录的 JSON 列表；不接受新增子任务")
def run_finish(feature_id: int, run_id: int, result: str,
               duration_s: int | None, child_runs_file: Path | None = None) -> None:
    """按执行编号补全记录，输出该记录 JSON；重复处理同一结果不会重复计数。

    已记录结果不得改为另一结果，已知耗时不得覆盖或清空；
    同一结果的未知耗时可以补全。冲突 exit 3，执行编号不存在 exit 2。
    """
    path, feature = _load_run_feature(feature_id)
    run = next((run for run in feature.subagent_runs if run.id == run_id), None)
    if run is None:
        click.echo(format_error("NotFound", f"Feature {feature_id} run {run_id} 不存在", str(path)), err=True)
        sys.exit(2)
    if run.result is not None and (
        run.result != result or (
            duration_s is not None and run.duration_s is not None
            and duration_s != run.duration_s
        )
    ):
        click.echo(format_error("StateViolation",
            f"run {run_id} 已记录结果或耗时，与本次输入冲突", str(path)), err=True)
        sys.exit(3)

    data = feature.model_dump(mode="json")
    record = next(record for record in data["subagent_runs"] if record["id"] == run_id)
    record["result"] = result
    if duration_s is not None:
        record["duration_s"] = duration_s
    if child_runs_file is not None:
        try:
            incoming = json.loads(child_runs_file.read_text())
            if not isinstance(incoming, list):
                raise ValueError("child-runs-file must contain a JSON list")
            children = [QaCheckRun.model_validate(item) for item in incoming]
            ids = [child.id for child in children]
            if len(ids) != len(set(ids)):
                raise ValueError("duplicate child run ids in child-runs-file")
        except (OSError, UnicodeError, ValueError) as exc:
            click.echo(format_error("ValidationError", str(exc), str(child_runs_file)), err=True)
            sys.exit(1)
        by_id = {child.id: child.model_dump(mode="json") for child in run.child_runs}
        for child in children:
            new = child.model_dump(mode="json")
            old = by_id.get(child.id)
            if old is None:
                click.echo(format_error("ValidationError",
                    f"子任务角色 {child.agent} 已下线，不能新增执行记录", str(child_runs_file)), err=True)
                sys.exit(1)
            if old is not None:
                conflict = any(old[key] != new[key] for key in ("agent", "task", "dispatched_at"))
                for key in ("task_id", "result", "duration_s"):
                    if old[key] is not None:
                        conflict |= new[key] is not None and new[key] != old[key]
                        new[key] = old[key]
                if conflict:
                    click.echo(format_error("StateViolation",
                        f"child run {child.id} 已记录信息与本次输入冲突", str(path)), err=True)
                    sys.exit(3)
            by_id[child.id] = new
        record["child_runs"] = [by_id[key] for key in sorted(by_id)]
    if record != run.model_dump(mode="json"):
        _save(feature_id, path, data, quiet=True)
    click.echo(json.dumps(record, ensure_ascii=False))


@feature_group.command("show")
@click.argument("feature_id", type=int)
@click.option("--format", "fmt", type=click.Choice(["markdown", "yaml", "json"]), default="markdown")
def show(feature_id: int, fmt: str) -> None:
    """Show one feature: summary, background, scene registry (spec), deploy list, worktree and subagent runs.

    markdown (default) renders the scene table with spec.md links; yaml / json dump the raw record.
    """
    try:
        feature_dir = find_feature_dir(feature_id)
    except FileNotFoundError as exc:
        click.echo(format_error("NotFound", str(exc), None), err=True)
        sys.exit(2)

    reqs_path = feature_dir / "FEATURE.yaml"
    data = load_yaml(reqs_path)
    feature = Feature.model_validate(data)

    if fmt == "json":
        click.echo(json.dumps(feature.model_dump(mode="json"), ensure_ascii=False, indent=2))
    elif fmt == "yaml":
        click.echo(yaml.safe_dump(feature.model_dump(mode="json"), allow_unicode=True, sort_keys=False))
    else:  # markdown
        click.echo(_render_feature_markdown(feature, feature_dir))


def _children_rollup(children: list[int]) -> list[str]:
    """Render children rollup table (status/priority read from index.yaml)."""
    idx_path = Path(".features") / "index.yaml"
    by_id: dict[int, FeatureIndexItem] = {}
    if idx_path.exists():
        idx = FeatureIndex.model_validate(load_yaml(idx_path))
        by_id = {i.id: i for i in idx.features}
    lines = ["## Children", "", "| ID | STATUS | PRIORITY | TITLE |", "|---|---|---|---|"]
    for cid in children:
        item = by_id.get(cid)
        if item is None:
            lines.append(f"| {cid} | (未在 index) | - | - |")
        else:
            lines.append(f"| {cid} | {item.status.value} | {item.priority.value} | {item.title} |")
    lines.append("")
    return lines


def _render_feature_markdown(feature: Feature, directory: Path | None = None) -> str:
    lines = [
        f"# Feature {feature.id}: {feature.title}",
        "",
    ]
    if feature.summary:
        lines += [f"**Summary**: {feature.summary}", ""]
    lines += [
        f"**User Input**: {feature.user_input}",
        "",
    ]
    if feature.parent is not None:
        lines += [f"**Parent**: feature #{feature.parent}", ""]
    if feature.children:
        lines += _children_rollup(feature.children)
    if feature.worktree:
        lines += [
            f"**Worktree**: {feature.worktree.path} (branch: {feature.worktree.branch})",
            "",
        ]
    if feature.background:
        lines += [
            "## Background",
            f"**痛点**: {feature.background.pain_point}",
            f"**收益**: {feature.background.benefit}",
            "",
        ]
    if feature.spec:
        lines += ["## 场景登记", "", "| 编号 | 场景名称 | 涉及模块 | 详情 |", "|---|---|---|---|"]
        for scene in feature.spec:
            lines.append(f"| {scene.id} | {scene.name} | {scene.module} | [spec.md](specs/{scene.id}/spec.md) |")
        lines.append("")
    if feature.deploy:
        lines += ["## Deploy", ""]
        for i, item in enumerate(feature.deploy, 1):
            lines.append(f"{i}. {item}")
        lines.append("")
    if feature.subagent_runs:
        lines += _render_subagent_runs(feature)
    return "\n".join(lines)


def _render_subagent_runs(feature: Feature) -> list[str]:
    lines = [
        "## Subagent Runs", "",
        "| ID | AGENT | 工作类型 | TASK | DISPATCHED (UTC) | RESULT | DURATION (s) |",
        "|---|---|---|---|---|---|---|",
    ]
    by_agent: dict[str, list] = {}
    for run in feature.subagent_runs:
        task = run.task.replace("|", "\\|").replace("\n", " ")
        stamp = run.dispatched_at.strftime("%Y-%m-%d %H:%M:%S")
        result = run.result or "进行中 / 待核实"
        duration = str(run.duration_s) if run.duration_s is not None else "未知"
        mode = ("历史设计评审（已移除）" if run.is_e2e_design_review else
                "Feature 验收" if run.qa_mode == "acceptance" else
                "未标记（存量）" if run.agent in ("tester", "qa") else "N/A")
        lines.append(f"| {run.id} | {run.agent} | {mode} | {task} | {stamp} | {result} | {duration} |")
        by_agent.setdefault(run.agent, []).append(run)
    lines += [
        "", "### 耗时汇总", "",
        "| AGENT | 调用次数 | 已知耗时次数 | 未知耗时次数 | 累计耗时 (s) | 平均耗时 (s) | fail 次数 |",
        "|---|---|---|---|---|---|---|",
    ]
    for agent, runs in by_agent.items():
        known = [run.duration_s for run in runs if run.duration_s is not None]
        total = sum(known)
        average = f"{total / len(known):.1f}" if known else "未知"
        failures = sum(run.result == "fail" for run in runs)
        lines.append(f"| {agent} | {len(runs)} | {len(known)} | {len(runs) - len(known)} | {total} | {average} | {failures} |")
    lines += ["", "累计与平均仅统计已知耗时；并行任务累计耗时不等于用户等待时间。", ""]
    children = [(run.id, child) for run in feature.subagent_runs for child in run.child_runs]
    if children:
        lines += [
            "### tester 子任务", "",
            "| tester RUN | CHILD ID | AGENT | TASK ID | TASK | RESULT | DURATION (s) |",
            "|---|---|---|---|---|---|---|",
        ]
        child_groups: dict[str, list] = {}
        for parent_id, child in children:
            task = child.task.replace("|", "\\|").replace("\n", " ")
            task_id = (child.task_id or "未知").replace("|", "\\|").replace("\n", " ")
            duration = str(child.duration_s) if child.duration_s is not None else "未知"
            lines.append(f"| {parent_id} | {child.id} | {child.agent} | {task_id} | {task} | {child.result or '进行中 / 待核实'} | {duration} |")
            child_groups.setdefault(child.agent, []).append(child)
        lines += [
            "", "### tester 子任务耗时汇总", "",
            "| AGENT | 调用次数 | 已知耗时次数 | 未知耗时次数 | 累计耗时 (s) | 平均耗时 (s) | fail 次数 |",
            "|---|---|---|---|---|---|---|",
        ]
        for agent, runs in child_groups.items():
            known = [run.duration_s for run in runs if run.duration_s is not None]
            total = sum(known)
            average = f"{total / len(known):.1f}" if known else "未知"
            failures = sum(run.result == "fail" for run in runs)
            lines.append(f"| {agent} | {len(runs)} | {len(known)} | {len(runs) - len(known)} | {total} | {average} | {failures} |")
        lines += ["", "子任务单独统计，不加到父 tester 耗时；父 tester 耗时是本轮实际经过时间。", ""]
    return lines


@feature_group.command("list")
@click.option("--status", type=click.Choice([s.value for s in FeatureStatus]), help="Filter by status")
@click.option("--priority", type=click.Choice([p.value for p in Priority]), help="Filter by priority")
@click.option("--all", "show_all", is_flag=True,
              help="包括 done / cancelled；默认隐藏")
@click.option("--format", "fmt", type=click.Choice(["table", "json"]), default="table")
def list_features(status: str | None, priority: str | None, show_all: bool, fmt: str) -> None:
    """List features（默认只列未完成，最新创建的在前）."""
    idx_path = Path(".features") / "index.yaml"
    if not idx_path.exists():
        click.echo("No features found.")
        return

    items = FeatureIndex.model_validate(load_yaml(idx_path)).features
    total = len(items)
    items.sort(key=lambda i: i.id, reverse=True)  # id 递增分配，倒序即最新在前
    if status:
        items = [i for i in items if i.status.value == status]
    elif not show_all:
        items = [i for i in items if i.status not in (FeatureStatus.DONE, FeatureStatus.CANCELLED)]
    if priority:
        items = [i for i in items if i.priority.value == priority]

    headlines = {item.id: _headline_for(item.title) for item in items}
    summaries = {item.id: _summary_for(item.title) for item in items}

    if fmt == "json":
        rows = []
        for item in items:
            row = item.model_dump(mode="json")
            row["headline"] = headlines[item.id]
            if summaries[item.id]:
                row["summary"] = summaries[item.id]
            rows.append(row)
        click.echo(json.dumps(rows, ensure_ascii=False, indent=2))
        return

    if not items:
        if total:
            click.echo(f"No {'active' if not status and not show_all else 'matching'} features ({total} hidden; use --all).")
        else:
            click.echo("No features found.")
        return
    click.echo(f"{pad('ID', 5)}{pad('STATUS', 14)}{pad('PRI', 4)}TITLE")
    for item in items:
        click.echo(f"{pad(str(item.id), 5)}{pad(item.status.value, 14)}{pad(item.priority.value, 4)}{truncate_display(headlines[item.id], 72)}")
    if not status and not show_all and total > len(items):
        click.echo(f"({total - len(items)} done/cancelled hidden; use --all)")


def _feature_data(title: str) -> dict | None:
    path = Path(".features") / title / "FEATURE.yaml"
    if not path.exists():
        return None
    try:
        data = load_yaml(path)
    except (OSError, yaml.YAMLError):
        return None
    return data if isinstance(data, dict) else None


def _headline_for(title: str) -> str:
    """列表标题：FEATURE.yaml 的 summary，否则 user_input 首行，否则目录名。"""
    data = _feature_data(title)
    return headline((data or {}).get("summary"), (data or {}).get("user_input"), title)


def _summary_for(title: str) -> str | None:
    data = _feature_data(title) or {}
    return data.get("summary") if isinstance(data.get("summary"), str) else None


# State machine: allowed transitions. Any non-terminal state may go to cancelled (PM §3.2).
ALLOWED_TRANSITIONS = {
    FeatureStatus.DRAFT: {FeatureStatus.EXPLORING, FeatureStatus.CANCELLED},
    FeatureStatus.EXPLORING: {FeatureStatus.DESIGNING, FeatureStatus.CANCELLED},
    FeatureStatus.DESIGNING: {FeatureStatus.APPROVED, FeatureStatus.CANCELLED},
    FeatureStatus.APPROVED: {FeatureStatus.IMPLEMENTING, FeatureStatus.CANCELLED},
    FeatureStatus.IMPLEMENTING: {FeatureStatus.QA_REVIEWING, FeatureStatus.CANCELLED},
    # qa-reviewing → implementing: tester fail fix; qa-reviewing → designing: reopen requirement design
    FeatureStatus.QA_REVIEWING: {
        FeatureStatus.DONE, FeatureStatus.IMPLEMENTING,
        FeatureStatus.DESIGNING, FeatureStatus.CANCELLED,
    },
    FeatureStatus.DONE: set(),
    FeatureStatus.CANCELLED: set(),
}


def _validate_transition_requirements(current: FeatureStatus, target: FeatureStatus,
                                      feature: Feature, directory: Path) -> list[str]:
    """Return list of missing requirements for transition (empty = OK)."""
    issues = []
    if current == FeatureStatus.EXPLORING and target == FeatureStatus.DESIGNING:
        bg = feature.background
        if not bg or not (bg.pain_point or "").strip():
            issues.append("background.pain_point is empty")
        if not bg or not (bg.benefit or "").strip():
            issues.append("background.benefit is empty")
    elif current == FeatureStatus.DESIGNING and target == FeatureStatus.APPROVED:
        spec_dirs = {p.parent.name for p in (directory / "specs").glob("*/spec.md") if p.is_file()}
        registered = {scene.id for scene in feature.spec}
        if not spec_dirs:
            issues.append("specs/ 下没有 spec.md（至少需要一个可验收场景）")
        if not registered:
            issues.append("FEATURE.yaml spec 为空，先 feature set spec --file 登记场景")
        if missing := sorted(registered - spec_dirs):
            issues.append(f"spec 已登记但 specs/<id>/spec.md 缺失：{', '.join(missing)}")
        if unregistered := sorted(spec_dirs - registered):
            issues.append(f"specs/ 下有 spec.md 但未登记到 FEATURE.yaml spec：{', '.join(unregistered)}")
    # approved→implementing: no check (decisions removed)
    return issues


@feature_group.command("transition")
@click.argument("feature_id", type=int)
@click.option("--to", "target", required=True, type=click.Choice([s.value for s in FeatureStatus]))
def transition(feature_id: int, target: str) -> None:
    """Transition feature status (with cross-field validation).

    Cross-field checks:
    - exploring → designing: background.pain_point + benefit must be non-empty
    - designing → approved: FEATURE.yaml spec 登记与 specs/<id>/spec.md 一一对应（至少一个）
    - approved → implementing: no extra check
    """
    try:
        feature_dir = find_feature_dir(feature_id)
    except FileNotFoundError as exc:
        click.echo(format_error("NotFound", str(exc), None), err=True)
        sys.exit(2)

    target_status = FeatureStatus(target)

    # Load current status from index
    idx_path = Path(".features") / "index.yaml"
    idx = FeatureIndex.model_validate(load_yaml(idx_path))
    current_item = next((i for i in idx.features if i.id == feature_id), None)
    if not current_item:
        click.echo(format_error("NotFound", f"Feature {feature_id} not in index", None), err=True)
        sys.exit(2)

    current_status = current_item.status

    # Validate path
    if target_status not in ALLOWED_TRANSITIONS.get(current_status, set()):
        click.echo(format_error(
            "InvalidTransition",
            f"Path '{current_status.value} → {target_status.value}' is not allowed",
            None,
        ), err=True)
        sys.exit(3)

    # Cross-field validation (load FEATURE.yaml)
    reqs_path = feature_dir / "FEATURE.yaml"
    feature = Feature.model_validate(load_yaml(reqs_path))
    issues = _validate_transition_requirements(current_status, target_status, feature, feature_dir)
    if issues:
        click.echo(format_error(
            "ValidationError",
            f"Cannot transition to {target_status.value}: " + "; ".join(issues),
            str(reqs_path),
        ), err=True)
        sys.exit(1)

    # Update index
    current_item.status = target_status
    dump_yaml(idx_path, idx)

    click.echo(f"Transitioned feature {feature_id}: {current_status.value} → {target_status.value}")


@feature_group.command("delete")
@click.argument("feature_id", type=int)
@click.option("--force", is_flag=True, help="Required to actually delete (no interactive confirm)")
def delete(feature_id: int, force: bool) -> None:
    """Delete feature (directory + index entry)."""
    if not force:
        click.echo(format_error("ForceRequired", "Pass --force to confirm deletion", None), err=True)
        sys.exit(1)

    try:
        feature_dir = find_feature_dir(feature_id)
    except FileNotFoundError as exc:
        click.echo(format_error("NotFound", str(exc), None), err=True)
        sys.exit(2)

    # worktree 位于 feature 目录内：先用 git 移除登记，否则删目录后留下悬空的 worktree 记录
    wt_path = feature_dir / WORKTREE_SUBDIR
    if wt_path.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(wt_path)],
                       capture_output=True, text=True, check=False)
        # 失败时（目录存在但 git 未登记，如手工副本）直接删目录，再清掉可能悬空的记录
        if wt_path.exists():
            shutil.rmtree(wt_path, ignore_errors=True)
        subprocess.run(["git", "worktree", "prune"], capture_output=True, text=True, check=False)

    # Remove directory
    shutil.rmtree(feature_dir)

    # Remove from index
    idx_path = Path(".features") / "index.yaml"
    if idx_path.exists():
        idx = FeatureIndex.model_validate(load_yaml(idx_path))
        idx.features = [i for i in idx.features if i.id != feature_id]
        dump_yaml(idx_path, idx)

    click.echo(f"Deleted feature {feature_id}")
