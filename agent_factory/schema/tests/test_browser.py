"""Enforce the browser policy without launching any real browser."""
import io
import json
from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from agent_factory import browser as module
from agent_factory.browser import BrowserError, BrowserSession
from agent_factory.cli import main


PROFILE = "chrome-agent-example"
UA = "Mozilla/5.0 Chrome/142.0.0.0 Safari/537.36"
COMMAND = "/usr/bin/chrome --remote-debugging-port=9222 --user-data-dir=/tmp/" + PROFILE


@pytest.fixture
def channel(monkeypatch):
    version = {"User-Agent": UA, "Browser": "Chrome/142.0.0.0",
               "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/browser/exact-instance"}
    identity = {"user_agent": UA, "profile_path": f"/tmp/{PROFILE}/Default",
                "command_line": COMMAND}
    check_page = Mock()
    check_page.evaluate.return_value = identity
    business_page, user_page = Mock(), Mock()
    context = Mock(pages=[user_page])
    context.new_page.side_effect = [check_page, business_page]
    browser = Mock(contexts=[context])
    pw = Mock()
    pw.chromium.connect_over_cdp.return_value = browser
    start = Mock(return_value=pw)
    http = Mock(side_effect=lambda *_args, **_kwargs:
                io.BytesIO(json.dumps(version).encode()))
    monkeypatch.setattr(module, "urlopen", http)
    monkeypatch.setattr(module, "_start_playwright", start)
    return dict(version=version, identity=identity, check=check_page, business=business_page,
                user=user_page, context=context, browser=browser, pw=pw, start=start, http=http)


def test_valid_session_checks_exact_browser_before_business_and_keeps_user_tabs(channel):
    session = BrowserSession(profile=PROFILE)
    with session:
        assert channel["check"].close.called
        page = session.new_page()
        assert page is channel["business"]
        identity = session.identity
        assert identity["profile_path"] == channel["identity"]["profile_path"]
        identity["profile_path"] = "changed-copy"
        assert session.identity["profile_path"] != "changed-copy"
        assert session.open() is session
    channel["http"].assert_called_once_with("http://127.0.0.1:9222/json/version", timeout=10)
    channel["pw"].chromium.connect_over_cdp.assert_called_once_with(
        channel["version"]["webSocketDebuggerUrl"], timeout=10000)
    channel["check"].goto.assert_called_once_with(
        "chrome://version", wait_until="domcontentloaded", timeout=10000)
    channel["business"].close.assert_called_once()
    channel["user"].close.assert_not_called()
    channel["browser"].close.assert_not_called()
    channel["pw"].stop.assert_called_once()
    channel["pw"].chromium.launch.assert_not_called()
    with pytest.raises(BrowserError, match="尚未通过"):
        session.new_page()


def test_exception_closes_owned_popups_but_keeps_unrelated_tabs(channel):
    parent = channel["business"]
    popup, nested, unrelated = Mock(), Mock(), Mock()
    closed = []
    for page in (parent, popup, nested):
        page.close.side_effect = lambda page=page: closed.append(page)

    with pytest.raises(RuntimeError, match="scenario failed"):
        with BrowserSession(profile=PROFILE) as session:
            session.new_page()
            parent.on.call_args.args[1](popup)
            popup.on.call_args.args[1](nested)
            channel["context"].pages.extend([parent, popup, nested, unrelated])
            raise RuntimeError("scenario failed")

    assert closed == [nested, popup, parent]
    channel["user"].close.assert_not_called()
    unrelated.close.assert_not_called()
    channel["browser"].close.assert_not_called()
    channel["pw"].stop.assert_called_once()


@pytest.mark.parametrize("changes, message", [
    ({"User-Agent": UA.replace("Chrome/", "HeadlessChrome/")}, "无头浏览器"),
    ({"Browser": "HeadlessChrome/142.0.0.0"}, "无头浏览器"),
    ({"Browser": None}, "缺少 Browser"),
    ({"Browser": ""}, "缺少 Browser"),
    ({"User-Agent": ""}, "User-Agent"),
    ({"User-Agent": None}, "User-Agent"),
    ({"User-Agent": "Mozilla Firefox/142"}, "Chrome / Chromium"),
    ({"webSocketDebuggerUrl": None}, "webSocketDebuggerUrl"),
    ({"webSocketDebuggerUrl": "http://127.0.0.1:9222"}, "webSocketDebuggerUrl"),
])
def test_discovery_rejection_opens_no_tabs(channel, changes, message):
    channel["version"].update(changes)
    with pytest.raises(BrowserError, match=message):
        with BrowserSession(profile=PROFILE):
            pytest.fail("Business code must not run")
    channel["start"].assert_not_called()
    channel["context"].new_page.assert_not_called()


@pytest.mark.parametrize("flag", ["--headless", "--headless=new", "--headless=old",
                                  '"--headless=new"', "'--headless'"])
def test_actual_headless_flag_rejected_even_with_normal_user_agent(channel, flag):
    channel["identity"]["command_line"] += " " + flag
    with pytest.raises(BrowserError, match="无头浏览器"):
        with BrowserSession(profile=PROFILE):
            pytest.fail("Business code must not run")
    assert channel["context"].new_page.call_count == 1  # Only the identity-check tab.
    channel["check"].close.assert_called_once()
    channel["business"].goto.assert_not_called()
    channel["pw"].stop.assert_called_once()
    channel["browser"].close.assert_not_called()
    channel["user"].close.assert_not_called()


@pytest.mark.parametrize("changes, message", [
    ({"user_agent": UA.replace("Chrome/", "HeadlessChrome/")}, "无头浏览器"),
    ({"command_line": ""}, "Command Line"),
    ({"command_line": None}, "Command Line"),
    ({"profile_path": ""}, "Profile Path"),
    ({"profile_path": None}, "Profile Path"),
    ({"profile_path": f"/tmp/{PROFILE}-other/Default"}, "目录段"),
    ({"profile_path": f"/tmp/{PROFILE.upper()}/Default"}, "目录段"),
    ({"command_line": COMMAND.replace("=9222", "=92220")}, "remote-debugging-port"),
    ({"command_line": COMMAND.replace("=9222", "=9222oops")}, "remote-debugging-port"),
    ({"command_line": COMMAND + " --remote-debugging-port=9222"}, "remote-debugging-port"),
    ({"command_line": "/usr/bin/chrome"}, "remote-debugging-port"),
])
def test_incomplete_or_wrong_identity_fails_before_business(channel, changes, message):
    channel["identity"].update(changes)
    with pytest.raises(BrowserError, match=message):
        with BrowserSession(profile=PROFILE):
            pytest.fail("Business code must not run")
    assert channel["context"].new_page.call_count == 1
    channel["check"].close.assert_called_once()
    channel["pw"].stop.assert_called_once()


def test_windows_browser_profile_is_compared_using_windows_rules(channel):
    channel["identity"].update(profile_path=r"C:\Users\User\CHROME-AGENT-EXAMPLE\Default",
                               command_line='"C:\\Chrome\\chrome.exe" "--remote-debugging-port=9222"')
    with BrowserSession(profile=PROFILE) as session:
        assert session.identity["profile_path"].endswith("Default")


def test_identity_page_failure_is_bounded_and_disconnect_does_not_mask_rejection(channel):
    channel["check"].goto.side_effect = TimeoutError("identity timeout")
    channel["pw"].stop.side_effect = RuntimeError("already disconnected")
    with pytest.raises(BrowserError, match="identity timeout"):
        BrowserSession(profile=PROFILE, timeout_s=2).open()
    channel["check"].goto.assert_called_once_with(
        "chrome://version", wait_until="domcontentloaded", timeout=2000)
    channel["check"].close.assert_called_once()
    channel["browser"].close.assert_not_called()


def test_no_existing_context_is_not_replaced_with_new_browser_or_context(channel):
    channel["browser"].contexts = []
    with pytest.raises(BrowserError, match="没有现有 profile"):
        BrowserSession(profile=PROFILE).open()
    channel["browser"].new_context.assert_not_called()
    channel["pw"].chromium.launch.assert_not_called()
    channel["pw"].stop.assert_called_once()


def test_unavailable_endpoint_is_not_replaced_with_headless(channel):
    channel["http"].side_effect = OSError("connection refused")
    with pytest.raises(BrowserError, match="CDP 通道不可用"):
        BrowserSession(profile=PROFILE).open()
    channel["start"].assert_not_called()


def test_non_json_discovery_fails_closed(channel):
    channel["http"].side_effect = lambda *_args, **_kwargs: io.BytesIO(b"not json")
    with pytest.raises(BrowserError, match="CDP 通道不可用"):
        BrowserSession(profile=PROFILE).open()
    channel["start"].assert_not_called()


def test_no_business_page_before_open(channel):
    with pytest.raises(BrowserError, match="尚未通过"):
        BrowserSession(profile=PROFILE).new_page()
    channel["context"].new_page.assert_not_called()


def test_cli_check_returns_actual_identity_on_success(channel):
    result = CliRunner().invoke(main, ["browser", "check", "--profile", PROFILE])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["profile_path"] == channel["identity"]["profile_path"]
    channel["check"].close.assert_called_once()
    channel["pw"].stop.assert_called_once()


def test_cli_check_exits_nonzero_on_actual_headless_flag(channel):
    channel["identity"]["command_line"] += " --headless=new"
    result = CliRunner().invoke(main, ["browser", "check", "--profile", PROFILE])
    assert result.exit_code == 1
    assert "拒绝无头浏览器" in result.output
    assert "profile_path" not in result.output


@pytest.mark.parametrize("options", [[], ["--profile", "/tmp/example"],
    ["--profile", PROFILE, "--cdp-url", "ws://127.0.0.1:9222"],
    ["--profile", PROFILE, "--timeout", "nan"],
    ["--profile", PROFILE, "--timeout", "0"]])
def test_cli_invalid_parameters_do_not_connect(channel, options):
    result = CliRunner().invoke(main, ["browser", "check"] + options)
    assert result.exit_code == 4, result.output
    channel["http"].assert_not_called()
