"""Shared headed-browser connection; validate identity before exposing any page."""
from __future__ import annotations

import json
import math
import re
from urllib.parse import urlsplit
from urllib.request import urlopen


DEFAULT_CDP_URL = "http://127.0.0.1:9222"
_HEADLESS = re.compile(r'''(?:^|\s)["']?--headless(?:[=\s"']|$)''', re.IGNORECASE)
_DEBUG_PORT = re.compile(
    r'''(?:^|\s)["']?--remote-debugging-port(?:=|\s+)["']?(\d+)(?=[\s"']|$)'''
)
_IDENTITY_SCRIPT = """() => ({
    user_agent: navigator.userAgent,
    profile_path: document.querySelector('#profile_path')?.textContent?.trim() || '',
    command_line: document.querySelector('#command_line')?.textContent?.trim() || ''
})"""


class BrowserError(RuntimeError):
    """The browser channel is unavailable or its identity is not acceptable."""


def _check_user_agent(value):
    if not isinstance(value, str) or not value.strip():
        raise BrowserError("无法核验浏览器：缺少 User-Agent。")
    if "headless" in value.lower():
        raise BrowserError("拒绝无头浏览器：User-Agent 含 Headless 标记。")
    if "chrome/" not in value.lower() and "chromium/" not in value.lower():
        raise BrowserError("无法核验浏览器：User-Agent 不是 Chrome / Chromium。")


def _read_version(cdp_url, timeout_s):
    try:
        with urlopen(cdp_url.rstrip("/") + "/json/version", timeout=timeout_s) as response:
            data = json.load(response)
    except (OSError, ValueError) as exc:
        raise BrowserError("CDP 通道不可用；按 browser-reference.md 建立有界面通道后重试。") from exc
    if not isinstance(data, dict):
        raise BrowserError("无法核验浏览器：/json/version 未返回 JSON 对象。")
    return data


def _start_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise BrowserError("缺少 Playwright；按 README 的浏览器入口说明安装 [browser] 依赖。") from exc
    return sync_playwright().start()


def _validate_identity(identity, *, profile, port):
    _check_user_agent(identity.get("user_agent"))
    command_line = identity.get("command_line")
    profile_path = identity.get("profile_path")
    if not isinstance(command_line, str) or not command_line.strip():
        raise BrowserError("无法核验浏览器：chrome://version 缺少 Command Line。")
    if _HEADLESS.search(command_line):
        raise BrowserError("拒绝无头浏览器：实际启动参数包含 --headless。")
    if not isinstance(profile_path, str) or not profile_path.strip():
        raise BrowserError("无法核验浏览器：chrome://version 缺少 Profile Path。")
    # The browser may run on another OS, so do not use the agent host's pathlib rules.
    segments = profile_path.replace("\\", "/").split("/")
    windows = "\\" in profile_path or re.match(r"^[a-zA-Z]:/", profile_path)
    if windows:
        matches_profile = profile.casefold() in [part.casefold() for part in segments]
    else:
        matches_profile = profile in segments
    if not matches_profile:
        raise BrowserError(f"浏览器身份不符：Profile Path 不含目录段 {profile!r}。")
    ports = [int(value) for value in _DEBUG_PORT.findall(command_line)]
    if ports != [port]:
        raise BrowserError(f"浏览器身份不符：需唯一的 --remote-debugging-port={port} 启动参数。")


class BrowserSession:
    """Connect to an existing headed Chrome via CDP; never launch a browser.

    ``open()`` must complete all checks before ``new_page()`` becomes usable.
    Pages created by this session and their popups are closed on exit.
    """

    def __init__(self, *, profile: str, cdp_url: str = DEFAULT_CDP_URL, timeout_s: float = 10):
        if (not isinstance(profile, str) or not profile.strip()
                or profile != profile.strip() or profile in (".", "..")
                or any(char in profile for char in ("/", "\\", "\x00"))):
            raise ValueError("profile 必须是按 browser-reference.md 确定的目录名。")
        endpoint = urlsplit(cdp_url)
        if (endpoint.scheme not in ("http", "https") or not endpoint.hostname
                or not endpoint.port or endpoint.query or endpoint.fragment
                or endpoint.username or endpoint.password or endpoint.path not in ("", "/")):
            raise ValueError("cdp_url 必须是含明确端口的 HTTP(S) 地址，如 http://127.0.0.1:9222。")
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout_s 必须是有限正数。")
        self.cdp_url = cdp_url
        self.profile = profile
        self.timeout_s = timeout_s
        self._port = endpoint.port
        self._pw = None
        self._context = None
        self._identity = None
        self._pages = []

    def open(self):
        if self._identity is not None:
            return self
        try:
            version = _read_version(self.cdp_url, self.timeout_s)
            _check_user_agent(version.get("User-Agent"))
            browser_name = version.get("Browser")
            if not isinstance(browser_name, str) or not browser_name.strip():
                raise BrowserError("无法核验浏览器：/json/version 缺少 Browser。")
            if "headless" in browser_name.lower():
                raise BrowserError("拒绝无头浏览器：Browser 含 Headless 标记。")
            websocket = version.get("webSocketDebuggerUrl")
            if not isinstance(websocket, str) or urlsplit(websocket).scheme not in ("ws", "wss"):
                raise BrowserError("无法核验浏览器：缺少有效的 webSocketDebuggerUrl。")
            self._pw = _start_playwright()
            # Bind to the exact discovered browser, rather than fetching a different endpoint again.
            browser = self._pw.chromium.connect_over_cdp(websocket, timeout=self.timeout_s * 1000)
            if not browser.contexts:
                raise BrowserError("无法核验浏览器：没有现有 profile 对应的浏览器上下文。")
            self._context = browser.contexts[0]
            check_page = self._context.new_page()
            self._pages.append(check_page)
            try:
                check_page.goto("chrome://version", wait_until="domcontentloaded",
                                timeout=self.timeout_s * 1000)
                # An absent identity field fails within the configured timeout.
                check_page.locator("#command_line").wait_for(timeout=self.timeout_s * 1000)
                identity = check_page.evaluate(_IDENTITY_SCRIPT)
                if not isinstance(identity, dict):
                    raise BrowserError("无法核验浏览器：chrome://version 未返回身份字段。")
                _validate_identity(identity, profile=self.profile, port=self._port)
            finally:
                check_page.close()
                self._pages.remove(check_page)
            self._identity = dict(identity, cdp_url=self.cdp_url, browser=version.get("Browser"))
            return self
        except Exception as exc:
            self.close()
            if isinstance(exc, BrowserError):
                raise
            raise BrowserError(f"浏览器连接或身份核验失败：{exc}") from exc

    @property
    def identity(self):
        if self._identity is None:
            raise BrowserError("浏览器尚未通过身份核验。")
        return dict(self._identity)

    def new_page(self):
        if self._identity is None:
            raise BrowserError("浏览器尚未通过身份核验，不能创建业务页面。")
        page = self._context.new_page()
        self._track_page(page)
        page.set_default_timeout(self.timeout_s * 1000)
        page.set_default_navigation_timeout(self.timeout_s * 1000)
        return page

    def _track_page(self, page):
        # A popup belongs to its opener, even when the browser context is shared.
        self._pages.append(page)
        page.on("popup", self._track_page)

    def close(self):
        self._identity = None
        while self._pages:
            page = self._pages.pop()
            try:
                page.remove_listener("popup", self._track_page)
                page.close()
            except Exception:
                pass
        self._context = None
        if self._pw is not None:
            try:
                self._pw.stop()  # Disconnect only. Do not call browser.close().
            except Exception:
                pass  # A disconnect error must not replace the original rejection or test failure.
            finally:
                self._pw = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *exc):
        self.close()
