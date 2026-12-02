"""tester 报告工具；输入与输出均位于主仓 feature 目录。"""
from __future__ import annotations

import sys

import click
import yaml

from agent_factory.cli.common import find_feature_dir, format_error, load_yaml
from agent_factory.report import acceptance_basis_digest, render_qa_report


@click.group("report")
def report_group() -> None:
    """tester 报告：basis 读取验收依据摘要，render 从 Markdown 生成 HTML。

    HTML 是展示格式，不产生独立验收结论。所有文件位于主仓 Feature Directory。
    """


def _load_basis(feature_id):
    try:
        directory = find_feature_dir(feature_id)
        data = load_yaml(directory / "FEATURE.yaml")
    except (FileNotFoundError, OSError) as exc:
        click.echo(format_error("NotFound", str(exc), None), err=True)
        sys.exit(2)
    except (ValueError, yaml.YAMLError) as exc:
        click.echo(format_error("ValidationError", str(exc), None), err=True)
        sys.exit(1)
    if not isinstance(data, dict):
        click.echo(format_error("ValidationError", "FEATURE.yaml 必须是映射", str(directory)), err=True)
        sys.exit(1)
    return directory, data


@report_group.command("basis")
@click.argument("feature_id", type=int)
def basis(feature_id: int) -> None:
    """计算 SPEC.md 汇总及 specs/<编号>/spec.md 的 SHA256，写入报告“规格与验收设计摘要”。

    调度记录、result.md 和运行证据不改变摘要；汇总或场景正文变化后须核对影响并验证受影响范围。
    历史集中规格 / YAML 用例继续按原格式计算摘要。
    """
    directory, data = _load_basis(feature_id)
    try:
        digest = acceptance_basis_digest(data, directory)
    except (ValueError, OSError) as exc:
        click.echo(format_error("ValidationError", str(exc), str(directory)), err=True)
        sys.exit(1)
    click.echo(digest)


@report_group.command("render")
@click.argument("feature_id", type=int)
def render(feature_id: int) -> None:
    """将 QA-REPORT.md 生成同目录 QA-REPORT.html。

    检查章节、规格与验收设计摘要、本地引用文件。缺失或依据已变化 exit 1；
    不修改 Markdown / FEATURE.yaml，不执行产品测试，不等同于 tester 通过。
    图片用 Markdown 图片语法；本地 mp4 / webm / ogg 链接自动显示为可播放录屏。
    """
    directory, data = _load_basis(feature_id)
    source = directory / "QA-REPORT.md"
    if not source.is_file():
        click.echo(format_error("NotFound", "QA-REPORT.md 不存在", str(source)), err=True)
        sys.exit(2)
    try:
        markdown = source.read_text(encoding="utf-8")
        if not markdown.strip():
            raise ValueError("QA-REPORT.md 为空")
        document = render_qa_report(markdown, data, directory)
        output = directory / "QA-REPORT.html"
        temporary = output.with_suffix(".html.tmp")
        temporary.write_text(document, encoding="utf-8")
        temporary.replace(output)
    except (ValueError, OSError) as exc:
        click.echo(format_error("ValidationError", str(exc), str(source)), err=True)
        sys.exit(1)
    click.echo(str(output.resolve()))
