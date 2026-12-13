"""读取场景汇总及独立 spec.md，兼容历史集中规格与 case.md。

本模块只负责读取，不做格式校验；spec.md 的章节结构由 spec-template.md 约定，
由 PM 与用户在设计中保证。
"""
from __future__ import annotations

from pathlib import Path
import re

from markdown_it import MarkdownIt

from agent_factory.schema.feature import ModuleSpec, SpecFunction


SUMMARY_FILENAMES = ("specs.md", "SPEC.md")
CASE_SECTIONS = ("1 前置条件", "2 操作步骤", "3 预期结果与判定", "4 清理")


def find_summary(directory: Path) -> Path | None:
    """返回场景汇总文件路径：优先 specs.md，兼容历史 SPEC.md。"""
    for name in SUMMARY_FILENAMES:
        path = directory / name
        if path.is_file():
            return path
    return None


def read_spec_designs(directory: Path) -> dict[str, str]:
    """读取 specs/<spec 编号>/spec.md，key 为目录名；兼容历史集中规格。

    - specs/ 存在：读取其下每个 */spec.md；目录没有 spec.md 时跳过
    - specs/ 不存在但汇总文件存在：历史集中格式，整个文件作为一个场景
    - 两者都没有：ValueError
    """
    root = directory / "specs"
    designs: dict[str, str] = {}
    if root.is_dir():
        for path in sorted(root.glob("*/spec.md")):
            designs[path.parent.name] = path.read_text(encoding="utf-8")
        if designs:
            return designs
    summary = find_summary(directory)
    if summary is not None:
        body = summary.read_text(encoding="utf-8")
        if body.strip():
            return {summary.stem: body}
        raise ValueError(f"{summary.name} 为空")
    raise ValueError("specs/ 下没有 spec.md，且无场景汇总文件")


def read_case_designs(directory: Path, spec: dict[str, ModuleSpec]) -> dict[str, str]:
    """只读取 case.md，不读取运行结果或证据。缺失时列出具体路径。"""
    ids = []
    for name, module in spec.items():
        if not module.functions or any(not isinstance(fn, SpecFunction) for fn in module.functions):
            raise ValueError(f"spec.{name}.functions 必须是非空的 {{id, description}} 列表")
        ids.extend(fn.id for fn in module.functions)
    if not ids:
        raise ValueError("spec 为空，无法定位 case.md")
    if len(ids) != len(set(ids)):
        raise ValueError("SPEC 编号重复")
    designs, issues = {}, []
    for spec_id in sorted(ids):
        path = directory / "e2e-cases" / spec_id / "case.md"
        try:
            body = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            issues.append(f"{path.relative_to(directory)} 无法读取：{exc}")
            continue
        if not body.strip():
            issues.append(f"{path.relative_to(directory)} 为空")
        else:
            designs[spec_id] = body
    if issues:
        raise ValueError("；".join(issues))
    return designs


def _filled(value: str) -> bool:
    value = value.strip()
    return bool(value) and not re.fullmatch(r"<[^<>]+>", value)


def case_design_issues(directory: Path, spec: dict[str, ModuleSpec]) -> list[str]:
    """检查已确认的四章模板与必要内容，不判断产品预期是否正确。"""
    try:
        designs = read_case_designs(directory, spec)
    except ValueError as exc:
        return [str(exc)]
    parser = MarkdownIt("commonmark").enable("table")
    issues = []
    for spec_id, body in designs.items():
        label = f"e2e-cases/{spec_id}/case.md"
        tokens = parser.parse(body)
        titles = [tokens[i + 1].content for i, token in enumerate(tokens)
                  if token.type == "heading_open" and token.tag == "h1"]
        if len(titles) != 1 or not re.fullmatch(rf"{spec_id}\s*[:：]\s*\S.*", titles[0]):
            issues.append(f"{label} 一级标题须为 {spec_id}：<业务场景名称>")
        headings = [(i, tokens[i + 1].content) for i, token in enumerate(tokens)
                    if token.type == "heading_open" and token.tag == "h2"]
        if [title for _, title in headings] != list(CASE_SECTIONS):
            issues.append(f"{label} 二级章节须依次为：{' / '.join(CASE_SECTIONS)}")
            continue
        sections = []
        for n, (index, _) in enumerate(headings):
            end = headings[n + 1][0] if n + 1 < len(headings) else len(tokens)
            sections.append(tokens[index + 3:end])
        conditions = [t.content for t in sections[0] if t.type == "inline"]
        for field in ("环境与入口", "输入与样本", "数据准备"):
            if not any((match := re.match(rf"^{field}\s*[:：]\s*(.*)$", value))
                       and _filled(match[1]) for value in conditions):
                issues.append(f"{label} 前置条件缺少具体的「{field}」")
        steps = sections[1]
        if not any(t.type == "ordered_list_open" for t in steps) or not any(
                _filled(t.content) for t in steps if t.type == "inline"):
            issues.append(f"{label} 操作步骤须有非空的编号步骤")
        checks = sections[2]
        headers = []
        rows = []
        row = None
        in_head = False
        for token in checks:
            if token.type == "thead_open":
                in_head = True
            elif token.type == "thead_close":
                in_head = False
            elif token.type == "tr_open":
                row = []
            elif token.type == "inline" and row is not None:
                row.append(token.content)
            elif token.type == "tr_close":
                if in_head:
                    headers = row
                else:
                    rows.append(row)
                row = None
        if headers != ["验证点", "预期结果", "判定方式"] or not rows or any(
                len(row) != 3 or not all(_filled(cell) for cell in row) for row in rows):
            issues.append(f"{label} 须填写「验证点 / 预期结果 / 判定方式」表格")
        cleanup = sections[3]
        values = [t.content.strip() for t in cleanup if t.type == "inline"]
        if "不适用" not in values and not (
                any(t.type == "ordered_list_open" for t in cleanup)
                and any(_filled(value) for value in values)):
            issues.append(f"{label} 清理须有具体编号步骤或明确写「不适用」")
    return issues
