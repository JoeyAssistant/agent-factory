"""读取场景汇总及独立 spec.md，兼容历史集中规格与 case.md。"""
from __future__ import annotations

from pathlib import Path
import re

from markdown_it import MarkdownIt

from agent_factory.schema.feature import ModuleSpec, SpecFunction


CASE_SECTIONS = ("1 前置条件", "2 操作步骤", "3 预期结果与判定", "4 清理")
SPEC_SECTIONS = (
    "1 场景与目标",
    "2 前置条件",
    "3 操作步骤",
    "4 预期结果与判定",
    "5 清理",
)
SPEC_HEADING = re.compile(r"^(SPEC-[0-9]{3,})\s*[:：]\s*(\S.*)$")
SPEC_INDEX_COLUMNS = ("编号", "场景名称", "涉及模块", "详情")


def read_spec_designs(directory: Path) -> dict[str, str]:
    """按汇总读取各 spec.md；没有 specs/ 的历史集中规格仍可读取。"""
    path = directory / "SPEC.md"
    try:
        body = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"SPEC.md 无法读取：{exc}") from exc
    if not body.strip():
        raise ValueError("SPEC.md 为空")

    parser = MarkdownIt("commonmark").enable("table")
    tokens = parser.parse(body)
    has_legacy_scenarios = any(
        token.type == "heading_open" and token.tag == "h2"
        and SPEC_HEADING.fullmatch(tokens[index + 1].content.strip())
        for index, token in enumerate(tokens))
    if (directory / "specs").exists() or not has_legacy_scenarios:
        return _read_split_spec_designs(directory, tokens)
    return _read_combined_spec_designs(body, tokens)


def _read_split_spec_designs(directory, tokens):
    if any(token.type == "heading_open" and token.tag != "h1" for token in tokens):
        raise ValueError("SPEC.md 只保留场景汇总表；场景正文写入 specs/<SPEC 编号>/spec.md")
    if sum(token.type == "table_open" for token in tokens) != 1:
        raise ValueError("SPEC.md 须有且仅有一个场景汇总表：" + " / ".join(SPEC_INDEX_COLUMNS))
    rows, row = [], None
    for token in tokens:
        if token.type == "tr_open":
            row = []
        elif token.type == "inline" and row is not None:
            row.append(token)
        elif token.type == "tr_close":
            rows.append(row)
            row = None
    if not rows or [cell.content for cell in rows[0]] != list(SPEC_INDEX_COLUMNS):
        raise ValueError("SPEC.md 汇总表列须依次为：" + " / ".join(SPEC_INDEX_COLUMNS))
    if len(rows) < 2:
        raise ValueError("SPEC.md 汇总表至少需要一个场景")

    designs = {}
    parser = MarkdownIt("commonmark").enable("table")
    for cells in rows[1:]:
        values = ["".join(child.content for child in cell.children or []
                          if child.type in ("text", "code_inline")) for cell in cells]
        if len(values) != 4 or not all(_filled(value) for value in values):
            raise ValueError("SPEC.md 汇总表每行须填写编号、场景名称、涉及模块和详情链接")
        spec_id, title, _, _ = values
        if not re.fullmatch(r"SPEC-[0-9]{3,}", spec_id):
            raise ValueError(f"SPEC.md 汇总表编号无效：{spec_id}")
        if spec_id in designs:
            raise ValueError(f"SPEC 编号重复：{spec_id}")
        relative = f"specs/{spec_id}/spec.md"
        links = [child.attrGet("href") for child in cells[3].children or []
                 if child.type == "link_open"]
        if links != [relative]:
            raise ValueError(f"SPEC.md {spec_id} 详情须链接 {relative}")
        path = directory / relative
        try:
            path.resolve().relative_to(directory.resolve())
        except ValueError:
            raise ValueError(f"{relative} 不能位于 Feature Directory 之外") from None
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"{relative} 无法读取：{exc}") from exc
        parsed = parser.parse(content)
        headings = [parsed[index + 1].content.strip()
                    for index, token in enumerate(parsed)
                    if token.type == "heading_open" and token.tag == "h1"]
        if len(headings) != 1 or not (match := SPEC_HEADING.fullmatch(headings[0])):
            raise ValueError(f"{relative} 一级标题须为 {spec_id}：{title}")
        if (match[1], match[2]) != (spec_id, title):
            raise ValueError(f"{relative} 编号及场景名称须与 SPEC.md 汇总行一致")
        designs[spec_id] = content

    root = directory / "specs"
    unlisted = sorted(path.parent.name for path in root.glob("*/spec.md")
                      if path.parent.name not in designs)
    if unlisted:
        raise ValueError("以下场景文件未登记到 SPEC.md 汇总表：" + "、".join(unlisted))
    return designs


def _read_combined_spec_designs(body, tokens):
    """读取历史单文件规格，保持已有 Feature 的验收依据可用。"""
    headings = []
    malformed = []
    for index, token in enumerate(tokens):
        if token.type != "heading_open" or token.tag != "h2":
            continue
        title = tokens[index + 1].content.strip()
        match = SPEC_HEADING.fullmatch(title)
        if match:
            headings.append((index, match[1], title))
        else:
            malformed.append(title)
    if malformed:
        raise ValueError("SPEC.md 二级标题只能使用「SPEC-xxx：<业务场景名称>」：" + "、".join(malformed))
    if not headings:
        raise ValueError("SPEC.md 至少需要一个「## SPEC-001：<业务场景名称>」场景章节")

    ids = [spec_id for _, spec_id, _ in headings]
    duplicates = sorted({spec_id for spec_id in ids if ids.count(spec_id) > 1})
    if duplicates:
        raise ValueError("SPEC 编号重复：" + ", ".join(duplicates))

    designs = {}
    for position, (start, spec_id, _) in enumerate(headings):
        end = headings[position + 1][0] if position + 1 < len(headings) else len(tokens)
        line_start = tokens[start].map[0]
        line_end = tokens[end].map[0] if end < len(tokens) and tokens[end].map else len(body.splitlines())
        designs[spec_id] = "\n".join(body.splitlines()[line_start:line_end]).strip()
    return designs


def spec_design_issues(directory: Path) -> list[str]:
    """检查汇总对应关系和每个场景的五章结构，不判断业务语义正确性。"""
    try:
        designs = read_spec_designs(directory)
    except ValueError as exc:
        return [str(exc)]

    parser = MarkdownIt("commonmark").enable("table")
    issues = []
    split_layout = (directory / "specs").is_dir()
    for spec_id, body in designs.items():
        label = f"specs/{spec_id}/spec.md" if split_layout else f"SPEC.md {spec_id}"
        section_level = "h2" if split_layout else "h3"
        tokens = parser.parse(body)
        headings = [(i, tokens[i + 1].content.strip()) for i, token in enumerate(tokens)
                    if token.type == "heading_open" and token.tag == section_level]
        if [title for _, title in headings] != list(SPEC_SECTIONS):
            level = "二级" if split_layout else "三级"
            issues.append(f"{label} {level}章节须依次为：{' / '.join(SPEC_SECTIONS)}")
            continue

        sections = []
        for position, (index, _) in enumerate(headings):
            end = headings[position + 1][0] if position + 1 < len(headings) else len(tokens)
            sections.append(tokens[index + 3:end])

        goal = [token.content for token in sections[0] if token.type == "inline"]
        if not any(_filled(value) for value in goal):
            issues.append(f"{label}「场景与目标」不能为空")

        conditions = [token.content for token in sections[1] if token.type == "inline"]
        for field in ("环境与入口", "输入与准备"):
            if not any((match := re.match(rf"^{field}\s*[:：]\s*(.*)$", value))
                       and _filled(match[1]) for value in conditions):
                issues.append(f"{label}「前置条件」缺少具体的「{field}」")

        steps = sections[2]
        if not any(token.type == "ordered_list_open" for token in steps) or not any(
                _filled(token.content) for token in steps if token.type == "inline"):
            issues.append(f"{label}「操作步骤」须有非空的编号步骤")

        checks = sections[3]
        headers, rows, row, in_head = [], [], None, False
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
            issues.append(f"{label}「预期结果与判定」须填写「验证点 / 预期结果 / 判定方式」表格")

        cleanup = [token.content.strip() for token in sections[4] if token.type == "inline"]
        has_steps = any(token.type == "ordered_list_open" for token in sections[4]) and any(
            _filled(value) for value in cleanup)
        if not has_steps and not any(value == "无需清理" for value in cleanup):
            issues.append(f"{label}「清理」须有具体编号步骤或明确写「无需清理」")
    return issues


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
