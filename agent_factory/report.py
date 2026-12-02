"""将 tester Markdown 报告生成可浏览的 HTML；不推断产品是否正确。"""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

from agent_factory.cases import read_case_designs, read_spec_designs, spec_design_issues
from agent_factory.schema.feature import E2ETestCase, ModuleSpec, SpecFunction


REPORT_SECTIONS = (
    "1 验收结论",
    "2 场景验收结果",
    "3 其他检查",
)
LEGACY_REPORT_SECTIONS = (
    "1 验收结论与范围",
    "2 spec 规格覆盖",
    "3 E2E 执行结果",
    "4 扩展检查与问题",
)
CASE_REPORT_SECTIONS = ("1 验收结论", "2 用例结果汇总", "3 其他检查")
VIDEO_SUFFIXES = {".webm", ".mp4", ".ogg"}


def acceptance_basis_digest(data: dict, directory: Path | None = None) -> str:
    """摘要场景汇总及各 spec.md；历史 Feature 保持原摘要算法。"""
    spec_document = directory / "SPEC.md" if directory is not None else None
    if directory is not None and (spec_document.is_file() or (directory / "specs").exists()):
        issues = spec_design_issues(directory)
        if issues:
            raise ValueError("SPEC.md 尚未达到验收格式：" + "；".join(issues))
        if (directory / "specs").is_dir():
            documents = {"SPEC.md": spec_document.read_text(encoding="utf-8")}
            documents.update({f"specs/{spec_id}/spec.md": content
                              for spec_id, content in read_spec_designs(directory).items()})
            encoded = json.dumps(documents, ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":")).encode("utf-8")
            return hashlib.sha256(encoded).hexdigest()
        return hashlib.sha256(spec_document.read_bytes()).hexdigest()

    # 按模型补齐默认字段，避免 run start 等常规写入规范化既有 YAML 后，
    # 仅因 inputs / id 等默认值显式落盘就使摘要变化。
    spec = {name: ModuleSpec.model_validate(module)
            for name, module in (data.get("spec") or {}).items()}
    basis = {
        "spec": {name: module.model_dump(mode="json") for name, module in spec.items()},
        "e2e_test_cases": [E2ETestCase.model_validate(case).model_dump(mode="json")
                           for case in (data.get("e2e_test_cases") or [])],
    }
    structured_spec = bool(spec) and all(
        module.functions and all(isinstance(fn, SpecFunction) for fn in module.functions)
        for module in spec.values())
    case_root = directory / "e2e-cases" if directory is not None else None
    # 历史需求可能已有 case-01-*.md 等讨论稿，它们不是新格式的 SPEC 目录。
    has_case_directories = case_root is not None and case_root.is_dir() and any(
        re.fullmatch(r"SPEC-[0-9]{3,}", entry.name) for entry in case_root.iterdir())
    if directory is not None and (
            has_case_directories
            or (structured_spec and not basis["e2e_test_cases"])):
        basis = {"spec": basis["spec"], "cases": read_case_designs(directory, spec)}
    encoded = json.dumps(basis, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _local_reference(url: str, directory: Path, *, image: bool = False) -> Path | None:
    parts = urlsplit(url)
    if parts.scheme or parts.netloc:
        if not image and parts.scheme in {"http", "https", "mailto"}:
            return None
        raise ValueError(f"证据必须是 feature 内的文件：{url}")
    if not parts.path:
        return None
    base = directory.resolve()
    target = (base / unquote(parts.path)).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise ValueError(f"引用超出 feature 目录：{url}") from None
    if not target.is_file():
        raise ValueError(f"引用文件不存在：{url}")
    return target


def render_qa_report(markdown: str, data: dict, directory: Path) -> str:
    """检查同源依据与本地引用，输出无需联网加载资源的报告页面。"""
    recorded = re.search(
        r"^- (?:规格与验收设计摘要|规格与用例摘要)：[ \t]*`?([0-9a-f]{64})`?[ \t]*$",
        markdown, re.M)
    if recorded is None:
        raise ValueError("报告缺少规格与验收设计摘要，先执行 feature report basis")
    if recorded.group(1) != acceptance_basis_digest(data, directory):
        raise ValueError("报告的验收依据已变化，须核对影响并验证受影响范围后更新报告")

    parser = MarkdownIt("commonmark", {"html": False}).enable("table")
    # 让所有引用进入 token，再由统一引用策略显式拒绝非法协议；
    # 否则 Markdown 默认会把 file: 等链接当普通文本，无法报告错误。
    parser.validateLink = lambda url: True
    tokens = parser.parse(markdown)
    sections = [tokens[i + 1].content for i, token in enumerate(tokens)
                if token.type == "heading_open" and token.tag == "h2"]
    if sections not in (list(REPORT_SECTIONS), list(CASE_REPORT_SECTIONS), list(LEGACY_REPORT_SECTIONS)):
        raise ValueError("报告二级章节须依次为：" + " / ".join(REPORT_SECTIONS))

    navigation = []
    used_ids: set[str] = set()
    for i, token in enumerate(tokens):
        if token.type == "heading_open":
            title = tokens[i + 1].content
            slug = re.sub(r"[^\w-]+", "-", title).strip("-").lower() or "section"
            anchor = slug
            suffix = 2
            while anchor in used_ids:
                anchor = f"{slug}-{suffix}"
                suffix += 1
            used_ids.add(anchor)
            token.attrSet("id", anchor)
            if token.tag == "h2":
                navigation.append(f'<a href="#{html.escape(anchor, quote=True)}">{html.escape(title)}</a>')
        for child in token.children or []:
            if child.type == "image":
                _local_reference(child.attrGet("src") or "", directory, image=True)
                child.attrSet("loading", "lazy")
            elif child.type == "link_open":
                _local_reference(child.attrGet("href") or "", directory)

    default_link_open = parser.renderer.rules.get("link_open")
    default_image = parser.renderer.rules["image"]

    def link_open(items, index, options, env):
        token = items[index]
        url = token.attrGet("href") or ""
        parts = urlsplit(url)
        video = not parts.scheme and not parts.netloc and Path(unquote(parts.path)).suffix.lower() in VIDEO_SUFFIXES
        anchor = (default_link_open(items, index, options, env) if default_link_open
                  else parser.renderer.renderToken(items, index, options, env))
        if video:
            escaped = html.escape(url, quote=True)
            return f'<video controls preload="metadata" src="{escaped}">请通过录屏链接查看。</video>{anchor}'
        return anchor

    def image(items, index, options, env):
        url = html.escape(items[index].attrGet("src") or "", quote=True)
        rendered = default_image(items, index, options, env)
        return f'<a class="screenshot" href="{url}" target="_blank" rel="noopener">{rendered}</a>'

    parser.renderer.rules["link_open"] = link_open
    parser.renderer.rules["image"] = image
    body = parser.renderer.render(tokens, parser.options, {})
    # 宽表在自己的容器内滚动，避免整页横向溢出。
    body = body.replace("<table>", '<div class="table-scroll"><table>').replace("</table>", "</table></div>")
    source_digest = hashlib.sha256(markdown.encode("utf-8")).hexdigest()
    title = html.escape(str(data.get("title") or "tester 验收报告"))
    return f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="qa-markdown-sha256" content="{source_digest}">
<title>{title} · tester 验收报告</title>
<style>
:root {{ color-scheme: light; font-family: system-ui, sans-serif; color: #172238; background: #f4f6fa; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; line-height: 1.65; overflow-wrap: anywhere; }}
header {{ padding: 18px max(20px, calc((100% - 1120px)/2)); background: #172238; color: white; }}
header strong {{ display: block; font-size: 18px; }}
header small {{ color: #c4d1e8; }}
nav {{ display: flex; flex-wrap: wrap; gap: 8px 20px; padding: 14px 0; }}
nav a {{ color: #cbdcff; font-size: 14px; }}
main {{ max-width: 1120px; margin: 24px auto; padding: 28px 36px; background: white; border: 1px solid #dfe5ee; border-radius: 12px; }}
h1 {{ font-size: 27px; margin-top: 0; }}
h2 {{ font-size: 23px; margin-top: 40px; padding-bottom: 8px; border-bottom: 2px solid #e5ebf4; scroll-margin-top: 20px; }}
h3 {{ font-size: 19px; margin-top: 30px; scroll-margin-top: 20px; }}
a {{ color: #2155a3; text-underline-offset: 3px; }}
.table-scroll {{ max-width: 100%; overflow-x: auto; margin: 16px 0; }}
table {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
th, td {{ border: 1px solid #dfe5ee; padding: 10px 12px; text-align: left; vertical-align: top; min-width: 100px; }}
th {{ background: #edf2fa; }}
tr:nth-child(even) td {{ background: #fafbfd; }}
img, video {{ display: block; max-width: 100%; max-height: 680px; height: auto; margin: 12px 0; border: 1px solid #dfe5ee; border-radius: 6px; }}
video {{ width: 100%; background: #172238; }}
pre {{ overflow-x: auto; padding: 16px; background: #f4f6fa; border-radius: 6px; }}
code {{ font-family: ui-monospace, monospace; background: #f4f6fa; border-radius: 3px; }}
blockquote {{ border-left: 4px solid #7395c9; margin-left: 0; padding-left: 16px; color: #42546e; }}
footer {{ max-width: 1120px; margin: 18px auto; padding: 0 20px; color: #5e6d84; font-size: 13px; }}
@media (max-width: 720px) {{ main {{ margin: 12px; padding: 18px; }} h1 {{ font-size: 23px; }} }}
@media print {{ body {{ background: white; }} main {{ border: 0; margin: 0; }} nav {{ display: none; }} }}
</style>
</head>
<body>
<header><strong>{title}</strong><small>tester 验收报告</small><nav>{''.join(navigation)}</nav></header>
<main>{body}</main>
<footer>内容源：QA-REPORT.md · 点击截图查看原图 · 功能正确性由报告中的实际执行证据支持</footer>
</body>
</html>
'''
