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

from agent_factory.cases import case_design_issues, find_summary
from agent_factory.cli.common import (
    dump_yaml, find_feature_dir, format_error, load_yaml, next_feature_id,
)
from agent_factory.cli.report import report_group
from agent_factory.cli.worktree import WORKTREE_SUBDIR
from agent_factory.schema import Feature, FeatureIndex, FeatureIndexItem
from agent_factory.schema.enums import Priority
from agent_factory.schema.feature import (
    FeatureStatus, FeatureSubagent, ModuleSpec, QaCheckRun, QaMode, SpecFunction, SubagentResult,
    acceptance_design_issues, e2e_design_issues,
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


feature_group.add_command(report_group)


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
@click.option("--remove", is_flag=False, flag_value=True, default=False,
              help="Delete spec.<module>（仅对 spec.<module> 路径生效）")
def set_field(feature_id: int, field: str, value: str | None,
              file_path: Path | None, remove: bool) -> None:
    """Update FEATURE.yaml. 支持嵌套路径：background.pain_point / spec.<module>

    传值约定：多行长文本（user_input / background / spec 等）统一 `--file <path>` 传值——
    inline 传参在含引号 / $ / 反引号 / # 时 shell 转义不可靠，内容会静默截断或损坏；
    --file 原样读入零转义。
    """
    # --- parse field path ---
    head, _, sub = field.partition(".")

    # spec.<module> path
    if head == "spec":
        try:
            feature_directory = find_feature_dir(feature_id)
        except FileNotFoundError as exc:
            click.echo(format_error("NotFound", str(exc), None), err=True)
            sys.exit(2)
        summary = find_summary(feature_directory)
        if summary is not None or (feature_directory / "specs").exists():
            click.echo(format_error(
                "InvalidField", f"该 Feature 使用 {summary.name if summary else 'specs/'}；不要在 FEATURE.yaml 重复维护规格", str(feature_directory)),
                err=True)
            sys.exit(4)
        if not sub:
            _invalid_field(field)
        if "." in sub:
            _invalid_field(field)  # field-level spec paths like spec.example_module.functions NOT supported
        module = sub
        if remove:
            _spec_remove(feature_id, module); return
        if not file_path:
            click.echo(format_error("InvalidArgs",
                f"spec.{module} 需要 --file <path>（ModuleSpec yaml）或 --remove", None), err=True)
            sys.exit(4)
        _spec_upsert(feature_id, module, file_path); return

    # --remove only valid for spec.<module>
    if remove:
        click.echo(format_error("InvalidArgs", "--remove 仅对 spec.<module> 生效", None), err=True)
        sys.exit(4)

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

    # e2e_test_cases whole list
    if field == "e2e_test_cases":
        try:
            feature_directory = find_feature_dir(feature_id)
        except FileNotFoundError as exc:
            click.echo(format_error("NotFound", str(exc), None), err=True)
            sys.exit(2)
        summary = find_summary(feature_directory)
        if summary is not None or (feature_directory / "specs").exists():
            click.echo(format_error(
                "InvalidField", f"该 Feature 使用 {summary.name if summary else 'specs/'}；不要在 FEATURE.yaml 重复维护验收设计",
                str(feature_directory)), err=True)
            sys.exit(4)
        if not file_path:
            click.echo(format_error("InvalidArgs",
                "e2e_test_cases 整列表替换需 --file（yaml: list of {id, spec_refs, name, precondition, inputs, steps, observations[{check, expect}], cleanup}；cleanup 为非空步骤列表或 \"N/A\"）",
                None), err=True)
            sys.exit(4)
        _set_e2e_test_cases(feature_id, file_path); return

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
        f"/ background.pain_point / background.benefit / spec.<module> / e2e_test_cases / deploy",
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


def _spec_upsert(feature_id: int, module: str, file_path: Path) -> None:
    path, data = _load_feature(feature_id)
    value = yaml.safe_load(file_path.read_text())
    try:
        module_spec = ModuleSpec.model_validate(value)
    except ValidationError as exc:
        click.echo(format_error("ValidationError", str(exc), str(file_path)), err=True)
        sys.exit(1)
    if not module_spec.functions or any(not isinstance(fn, SpecFunction) for fn in module_spec.functions):
        click.echo(format_error("ValidationError",
            f"spec.{module}.functions 必须是非空的 {{id, description}} 列表", str(file_path)), err=True)
        sys.exit(1)
    spec = data.get("spec") or {}
    spec[module] = value
    data["spec"] = spec
    _save(feature_id, path, data)


def _spec_remove(feature_id: int, module: str) -> None:
    path, data = _load_feature(feature_id)
    spec = data.get("spec") or {}
    if module not in spec:
        click.echo(format_error("NotFound", f"spec.{module} 不存在", None), err=True)
        sys.exit(2)
    del spec[module]
    data["spec"] = spec
    _save(feature_id, path, data)


def _validate_e2e_cleanup(cases: list) -> list[str]:
    """每条 E2E 用例必须声明非空 cleanup（防测试产物残留）。"""
    if not isinstance(cases, list):
        return ["e2e_test_cases 必须是列表"]
    issues = []
    for i, tc in enumerate(cases, 1):
        if isinstance(tc, dict):
            cleanup, name = tc.get("cleanup"), tc.get("name")
        else:
            cleanup, name = getattr(tc, "cleanup", None), getattr(tc, "name", None)
        if cleanup == "N/A":
            continue
        if not isinstance(cleanup, list) or not any(
            isinstance(item, str) and item.strip() for item in cleanup
        ):
            issues.append(
                f"e2e_test_cases[{i}]（{name or f'#{i}'}）cleanup 为空："
                f"必须声明清理步骤，或写 \"N/A\"（不需要/不涉及）")
    return issues


def _set_e2e_test_cases(feature_id: int, file_path: Path) -> None:
    path, data = _load_feature(feature_id)
    cases = yaml.safe_load(file_path.read_text())
    issues = _validate_e2e_cleanup(cases)
    if issues:
        click.echo(format_error("ValidationError", "; ".join(issues), str(file_path)), err=True)
        sys.exit(1)
    data["e2e_test_cases"] = cases
    try:
        feature = Feature.model_validate(data)
    except ValidationError as exc:
        click.echo(format_error("ValidationError", str(exc), str(path)), err=True)
        sys.exit(1)
    # 仅检查本次写入的用例；既有未迁移的 spec 在 approved 前补齐。
    issues = e2e_design_issues(feature.e2e_test_cases)
    if issues:
        click.echo(format_error("ValidationError", "; ".join(issues), str(path)), err=True)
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
    """Show feature details."""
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
    summary = find_summary(directory) if directory is not None else None
    if summary is not None:
        lines += ["## Acceptance Design", "", f"Source: `{summary.name}`", ""]
        lines.extend(summary.read_text(encoding="utf-8").splitlines())
        lines.append("")
    elif feature.spec:
        for module_name, module_spec in feature.spec.items():
            lines += [f"## Spec — {module_name}", ""]
            if module_spec.functions:
                lines.append("**Functions**:")
                for i, fn in enumerate(module_spec.functions, 1):
                    if isinstance(fn, SpecFunction):
                        lines.append(f"{i}. **{fn.id}**: {fn.description}")
                    else:
                        lines.append(f"{i}. {fn}")
                lines.append("")
    if feature.e2e_test_cases:
        lines.append("## E2E Test Cases")
        lines.append("")
        for tc in feature.e2e_test_cases:
            lines += [
                f"### {tc.id + ': ' if tc.id else ''}{tc.name}",
                f"- **spec_refs**: {', '.join(tc.spec_refs) if tc.spec_refs else '未关联'}",
                f"- **precondition**: {tc.precondition}",
                f"- **inputs**: {json.dumps(tc.inputs, ensure_ascii=False) if tc.inputs else '-'}",
                "",
                "**steps**:",
            ]
            for i, step in enumerate(tc.steps, 1):
                lines.append(f"  {i}. {step}")
            lines.append("")
            lines.append("**observations**:")
            if tc.observations:
                for j, obs in enumerate(tc.observations, 1):
                    lines += [f"  {j}. `{obs.check}` → **expect**: {obs.expect}"]
            else:
                lines.append("  无")
            lines.append("")
            lines.append("**cleanup**:")
            if tc.cleanup == "N/A":
                lines.append("  N/A（不需要/不涉及清理）")
            elif tc.cleanup:
                for k, step in enumerate(tc.cleanup, 1):
                    lines.append(f"  {k}. {step}")
            else:
                lines.append("  无")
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


def _summary_for(title: str) -> str | None:
    """从 FEATURE.yaml 读取 summary（index 不维护 summary，避免双写）。"""
    path = Path(".features") / title / "FEATURE.yaml"
    if not path.exists():
        return None
    try:
        data = load_yaml(path)
    except (OSError, yaml.YAMLError):
        return None
    if not isinstance(data, dict):
        return None
    value = data.get("summary")
    return value if isinstance(value, str) else None


@feature_group.command("list")
@click.option("--status", type=click.Choice([s.value for s in FeatureStatus]), help="Filter by status")
@click.option("--priority", type=click.Choice([p.value for p in Priority]), help="Filter by priority")
@click.option("--format", "fmt", type=click.Choice(["table", "json"]), default="table")
def list_features(status: str | None, priority: str | None, fmt: str) -> None:
    """List features."""
    idx_path = Path(".features") / "index.yaml"
    if not idx_path.exists():
        click.echo("No features found.")
        return

    idx = FeatureIndex.model_validate(load_yaml(idx_path))
    items = idx.features
    if status:
        items = [i for i in items if i.status.value == status]
    if priority:
        items = [i for i in items if i.priority.value == priority]

    summaries = {item.id: _summary_for(item.title) for item in items}

    if fmt == "json":
        rows = []
        for item in items:
            row = item.model_dump(mode="json")
            row["summary"] = summaries[item.id]
            rows.append(row)
        click.echo(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        click.echo(f"{'ID':<5} {'STATUS':<15} {'PRIORITY':<10} {'TITLE':<45} SUMMARY")
        for item in items:
            summary = summaries[item.id] or "-"
            click.echo(f"{item.id:<5} {item.status.value:<15} {item.priority.value:<10} {item.title:<45} {summary}")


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
        if (directory / "specs.md").is_file() or (directory / "specs").is_dir():
            if feature.spec or feature.e2e_test_cases:
                issues.append("specs/ 场景规格已存在时，FEATURE.yaml 不得同时维护 spec 或 e2e_test_cases")
            if not list((directory / "specs").glob("*/spec.md")):
                issues.append("specs/ 下没有 spec.md（至少需要一个可验收场景）")
        elif (directory / "SPEC.md").is_file():
            if feature.spec or feature.e2e_test_cases:
                issues.append("SPEC.md 已存在时，FEATURE.yaml 不得同时维护 spec 或 e2e_test_cases")
        else:
            if not feature.spec:
                issues.append("场景规格缺失：specs/ 下无 spec.md，FEATURE.yaml 也无 spec（至少需要一个可验收场景）")
            issues.extend(acceptance_design_issues(feature))
            if not issues:
                issues.extend(case_design_issues(directory, feature.spec))
    # approved→implementing: no check (decisions removed)
    return issues


@feature_group.command("transition")
@click.argument("feature_id", type=int)
@click.option("--to", "target", required=True, type=click.Choice([s.value for s in FeatureStatus]))
def transition(feature_id: int, target: str) -> None:
    """Transition feature status (with cross-field validation).

    Cross-field checks:
    - exploring → designing: background.pain_point + benefit must be non-empty
    - designing → approved: specs/ 下至少一个 spec.md，FEATURE.yaml 不重复维护；历史 YAML 格式保持兼容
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
