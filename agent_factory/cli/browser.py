"""Browser channel commands shared by all coding agents."""
from __future__ import annotations

import json

import click

from agent_factory.browser import BrowserError, BrowserSession, DEFAULT_CDP_URL


@click.group("browser")
def browser_group():
    """浏览器通道：拒绝无头、错误 profile / 端口或身份不可核验的连接。

    只连接已有浏览器；不启动、不重启、不回退。业务脚本使用同源 BrowserSession，
    不能用 check 的成功结果替代业务脚本自身的会话核验。详见 browser-reference.md。
    """


@browser_group.command("check")
@click.option("--profile", required=True, help="预期 profile 目录名，按 browser-reference.md §2.3 确定。")
@click.option("--cdp-url", default=DEFAULT_CDP_URL, show_default=True, help="指定 CDP HTTP 地址。")
@click.option("--timeout", "timeout_s", type=click.FloatRange(min=0, min_open=True),
              default=10, show_default=True, help="单次连接 / 导航的超时秒数。")
def check(profile, cdp_url, timeout_s):
    """核验通道并输出实际身份 JSON；通过 exit 0，拒绝 / 连接失败 exit 1，参数错误 exit 4。

    检查标签页自动关闭，保留用户的浏览器和既有标签。此命令不执行业务验收。
    """
    try:
        session = BrowserSession(profile=profile, cdp_url=cdp_url, timeout_s=timeout_s)
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc
    try:
        with session:
            click.echo(json.dumps(session.identity, ensure_ascii=False, indent=2))
    except BrowserError as exc:
        raise click.ClickException(str(exc)) from exc
