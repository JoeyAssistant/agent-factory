# agent_factory/schema/tests/test_cli_worktree.py
"""worktree 命令组测试（真实 git 仓库）."""
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from agent_factory.cli import main
from agent_factory.cli.common import load_yaml


def _git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, f"git {' '.join(args)} failed: {r.stderr}"
    return r


def _init_repo(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "-c", "user.email=t@t", "-c", "user.name=t",
         "commit", "-q", "--allow-empty", "-m", "init")
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")


def _new_feature(runner: CliRunner) -> None:
    result = runner.invoke(main, [
        "feature", "new", "--title", "示例功能", "--slug", "example-feature",
        "--user-input", "测试",
    ])
    assert result.exit_code == 0, result.output


def _set_status_done(tmp_path: Path) -> None:
    (tmp_path / ".features" / "index.yaml").write_text(
        "features:\n"
        "- id: 1\n"
        "  title: 001-example-feature\n"
        "  status: done\n"
        "  priority: P2\n")


def test_worktree_new_creates_dir_branch_and_record(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    runner = CliRunner()
    _new_feature(runner)

    result = runner.invoke(main, ["worktree", "new", "1"])
    assert result.exit_code == 0, result.output
    assert "Created worktree: .features/001-example-feature/worktree" in result.output
    assert "feature/001-example-feature" in result.output

    # 目录与分支存在
    assert (tmp_path / ".features" / "001-example-feature" / "worktree").is_dir()
    branches = _git(tmp_path, "branch", "--list").stdout
    assert "feature/001-example-feature" in branches

    # FEATURE.yaml 记录写入（未传 --base 时基线分支为 HEAD）
    data = load_yaml(tmp_path / ".features" / "001-example-feature" / "FEATURE.yaml")
    assert data["worktree"] == {
        "name": "001-example-feature",
        "branch": "feature/001-example-feature",
        "path": ".features/001-example-feature/worktree",
        "base": "HEAD",
    }


def test_worktree_new_records_base_branch(tmp_path, monkeypatch):
    """基线分支随 --base 落库，便于会话中断后回溯 worktree 从何分出。"""
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    _git(tmp_path, "update-ref", "refs/remotes/origin/dev", "HEAD")
    runner = CliRunner()
    _new_feature(runner)

    result = runner.invoke(main, ["worktree", "new", "1", "--base", "origin/dev"])
    assert result.exit_code == 0, result.output

    data = load_yaml(tmp_path / ".features" / "001-example-feature" / "FEATURE.yaml")
    assert data["worktree"]["base"] == "origin/dev"


def test_worktree_new_rejects_duplicate_binding(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    runner = CliRunner()
    _new_feature(runner)

    assert runner.invoke(main, ["worktree", "new", "1"]).exit_code == 0
    result = runner.invoke(main, ["worktree", "new", "1"])
    assert result.exit_code == 1
    assert "AlreadyBound" in result.output


def test_worktree_list_shows_binding(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    runner = CliRunner()
    _new_feature(runner)
    runner.invoke(main, ["worktree", "new", "1"])

    result = runner.invoke(main, ["worktree", "list"])
    assert result.exit_code == 0, result.output
    assert "feature/001-example-feature" in result.output
    assert "-> feature #1" in result.output
    assert "ok" in result.output


def test_worktree_remove_rejects_non_done(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    runner = CliRunner()
    _new_feature(runner)
    runner.invoke(main, ["worktree", "new", "1"])

    result = runner.invoke(main, ["worktree", "remove", "1"])
    assert result.exit_code == 3
    assert "非 done" in result.output
    # worktree 与分支仍在
    assert (tmp_path / ".features" / "001-example-feature" / "worktree").is_dir()


def test_worktree_remove_done_cleans_all(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    runner = CliRunner()
    _new_feature(runner)
    runner.invoke(main, ["worktree", "new", "1"])
    _set_status_done(tmp_path)

    result = runner.invoke(main, ["worktree", "remove", "1"])
    assert result.exit_code  == 0, result.output
    assert "Removed worktree" in result.output

    # 目录删除、分支删除、记录清除
    assert not (tmp_path / ".features" / "001-example-feature" / "worktree").exists()
    branches = _git(tmp_path, "branch", "--list").stdout
    assert "feature/001-example-feature" not in branches
    data = load_yaml(tmp_path / ".features" / "001-example-feature" / "FEATURE.yaml")
    assert data["worktree"] is None


def test_worktree_remove_tolerates_missing_branch(tmp_path, monkeypatch):
    """PR 合入后平台删源分支：本地分支已不存在，remove 仍成功且清记录。"""
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    runner = CliRunner()
    _new_feature(runner)
    runner.invoke(main, ["worktree", "new", "1"])
    _set_status_done(tmp_path)

    # 模拟分支已被删除（平台删源分支 + 本地 prune）
    _git(tmp_path, "worktree", "remove", "--force", ".features/001-example-feature/worktree")
    _git(tmp_path, "branch", "-D", "feature/001-example-feature")

    result = runner.invoke(main, ["worktree", "remove", "1"])
    assert result.exit_code == 0, result.output
    data = load_yaml(tmp_path / ".features" / "001-example-feature" / "FEATURE.yaml")
    assert data["worktree"] is None


def test_worktree_remove_without_record_not_found(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    runner = CliRunner()
    _new_feature(runner)

    result = runner.invoke(main, ["worktree", "remove", "1"])
    assert result.exit_code == 2
    assert "无 worktree 绑定记录" in result.output


def test_worktree_new_rejects_existing_unbound_dir(tmp_path, monkeypatch):
    """feature 目录下已有 worktree/ 但未绑定时拒绝创建，避免 git worktree add 报错难懂。"""
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    runner = CliRunner()
    _new_feature(runner)
    stale = tmp_path / ".features" / "001-example-feature" / "worktree"
    stale.mkdir()
    (stale / "README.md").write_text("手工副本")

    result = runner.invoke(main, ["worktree", "new", "1"])
    assert result.exit_code == 1
    assert "目录已存在但未绑定" in result.output
    assert (stale / "README.md").exists()  # 不动用户文件


def test_feature_delete_removes_nested_worktree_registration(tmp_path, monkeypatch):
    """worktree 在 feature 目录内：delete 须先用 git 移除登记，不留悬空记录。"""
    monkeypatch.chdir(tmp_path)
    _init_repo(tmp_path)
    runner = CliRunner()
    _new_feature(runner)
    runner.invoke(main, ["worktree", "new", "1"])
    wt = tmp_path / ".features" / "001-example-feature" / "worktree"
    assert wt.is_dir()

    result = runner.invoke(main, ["feature", "delete", "1", "--force"])
    assert result.exit_code == 0, result.output
    assert not wt.exists()
    listing = _git(tmp_path, "worktree", "list", "--porcelain").stdout
    assert "001-example-feature" not in listing
    assert "prunable" not in listing


def test_worktree_remove_syncs_base_after_pr_merge(tmp_path, monkeypatch):
    """PR 模式：远端 main 已含 feature 分支、本地 main 落后。remove 自动 ff 本地 main 再删分支。"""
    monkeypatch.chdir(tmp_path)
    _git(tmp_path, "-c", "init.defaultBranch=main", "init", "-q")
    _git(tmp_path, "-c", "user.email=t@t", "-c", "user.name=t",
         "commit", "-q", "--allow-empty", "-m", "init")
    remote = tmp_path.parent / f"{tmp_path.name}-remote.git"
    _git(tmp_path.parent, "init", "-q", "--bare", str(remote))
    _git(tmp_path, "remote", "add", "origin", str(remote))
    _git(tmp_path, "push", "-q", "-u", "origin", "main")
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")
    runner = CliRunner()
    _new_feature(runner)
    result = runner.invoke(main, ["worktree", "new", "1", "--base", "main"])
    assert result.exit_code == 0, result.output
    wt = tmp_path / ".features" / "001-example-feature" / "worktree"
    (wt / "change.txt").write_text("x")
    _git(wt, "add", "change.txt")
    _git(wt, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "feat")
    feature_tip = _git(wt, "rev-parse", "HEAD").stdout.strip()

    # 模拟 PR 合入：远端 main 前进到 feature tip，本地 main 不动
    _git(wt, "push", "-q", "origin", "feature/001-example-feature:main")
    assert _git(tmp_path, "rev-parse", "main").stdout.strip() != feature_tip
    # 未同步前 -d 会被拒
    assert subprocess.run(["git", "branch", "-d", "feature/001-example-feature"],
                          cwd=tmp_path, capture_output=True).returncode != 0

    _set_status_done(tmp_path)
    result = runner.invoke(main, ["worktree", "remove", "1"])
    assert result.exit_code == 0, result.output
    assert _git(tmp_path, "rev-parse", "main").stdout.strip() == feature_tip
    assert "feature/001-example-feature" not in _git(tmp_path, "branch", "--list").stdout


def test_worktree_remove_rejects_unmerged_branch_without_remote_merge(tmp_path, monkeypatch):
    """分支既未合入本地、也未合入远端：remove 不偷删，报错交 --force。"""
    monkeypatch.chdir(tmp_path)
    _git(tmp_path, "-c", "init.defaultBranch=main", "init", "-q")
    _git(tmp_path, "-c", "user.email=t@t", "-c", "user.name=t",
         "commit", "-q", "--allow-empty", "-m", "init")
    remote = tmp_path.parent / f"{tmp_path.name}-remote.git"
    _git(tmp_path.parent, "init", "-q", "--bare", str(remote))
    _git(tmp_path, "remote", "add", "origin", str(remote))
    _git(tmp_path, "push", "-q", "-u", "origin", "main")
    (tmp_path / ".features").mkdir()
    (tmp_path / ".features" / "index.yaml").write_text("features: []\n")
    runner = CliRunner()
    _new_feature(runner)
    runner.invoke(main, ["worktree", "new", "1", "--base", "main"])
    wt = tmp_path / ".features" / "001-example-feature" / "worktree"
    (wt / "change.txt").write_text("x")
    _git(wt, "add", "change.txt")
    _git(wt, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "feat")
    _set_status_done(tmp_path)

    result = runner.invoke(main, ["worktree", "remove", "1"])
    assert result.exit_code == 1, result.output
    assert "feature/001-example-feature" in _git(tmp_path, "branch", "--list").stdout
