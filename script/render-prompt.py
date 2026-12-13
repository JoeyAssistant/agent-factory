#!/usr/bin/env python3
"""按目标宿主渲染 PM system prompt 与角色文件。

宿主特定内容放在仓库根目录 <target>-<片段>.md，文件名自带目标名。
对 agent-pm.md 做两类替换：

1. 占位符: {{<片段名大写>}} -> <target>-<片段名小写>.md 的内容
2. 路径术语: 「agent 资产目录」「项目 Skill 目录」 -> TARGET_PATHS 中该目标的实际路径

用法:
    render-prompt.py <target> -o <file>            # 渲染 agent-pm.md
    render-prompt.py <target> --agents <dir>       # 渲染全部角色文件到 dir（只做路径替换）
    render-prompt.py <target> --agents <dir> --pi-tools <tools>   # 另把 frontmatter tools 行替换

<target> 取值见 TARGET_PATHS 的键，如 pi-agent、claude。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
SOURCE = REPO_ROOT / "agent-pm.md"
PLACEHOLDER = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}(\n)?")
# 各目标的资产目录路径；正文用术语引用，渲染时替换
TARGET_PATHS = {
    "pi-agent": {"agent_dir": ".pi/agents", "skill_dir": ".pi/skills"},
    "claude": {"agent_dir": ".claude/agents", "skill_dir": ".claude/skills"},
}
# 路径术语 -> TARGET_PATHS 的键；正文不再需要任何解释块
PATH_TERMS = {
    "agent 资产目录": "agent_dir",
    "项目 Skill 目录": "skill_dir",
}
AGENT_FILES = ("developer.md", "developer-io.md", "tester.md", "test-writer.md", "test-writer-io.md",
               "qa-diagnosis.md", "patrol.md", "patrol-py-lint.md", "patrol-comments.md")


def _fail(message: str) -> None:
    raise SystemExit(message)


def available_targets() -> list[str]:
    """已配置路径映射的目标。"""
    return sorted(TARGET_PATHS)


def check_target(target: str) -> None:
    if target not in TARGET_PATHS:
        _fail(f"未知目标 '{target}'，可用: {', '.join(available_targets())}")


def load_paths(target: str) -> dict[str, str]:
    return TARGET_PATHS[target]


def replace_paths(text: str, paths: dict[str, str], target: str) -> str:
    """把路径术语替换为实际路径；角色文件与 PM 正文共用。

    路径与相邻中文字符之间补空格（`装到项目 Skill 目录并提交` → `装到 .pi/skills 并提交`），
    与 `*`、`）`、`>` 等标点相邻或已有分隔的不动。
    """
    cjk = r"[\u4e00-\u9fff]"
    for term, key in PATH_TERMS.items():
        if key not in paths:
            _fail(f"目标 '{target}' 缺少 {key}")
        escaped = re.escape(term)
        text = re.sub(f"({cjk}){escaped}(?={cjk})", lambda m, v=paths[key]: f"{m.group(1)} {v} ", text)
        text = re.sub(f"({cjk}){escaped}", lambda m, v=paths[key]: f"{m.group(1)} {v}", text)
        text = re.sub(f"{escaped}(?={cjk})", lambda _m, v=paths[key]: f"{v} ", text)
        text = text.replace(term, paths[key])
    return text


def render(target: str) -> str:
    check_target(target)
    text = SOURCE.read_text(encoding="utf-8")

    def substitute(match: re.Match[str]) -> str:
        name = match.group(1).lower().replace("_", "-")
        fragment = REPO_ROOT / f"{target}-{name}.md"
        if not fragment.is_file():
            _fail(f"目标 '{target}' 缺少片段 {fragment.relative_to(REPO_ROOT)}")
        content = fragment.read_text(encoding="utf-8")
        # 占位符独占一行（后面紧跟换行）时整段原样放入，占位符自身的换行由正则一并消费；行内出现时去首尾空白
        return content.rstrip("\n") + "\n" if match.group(2) else content.strip()

    text = PLACEHOLDER.sub(substitute, text)
    text = replace_paths(text, load_paths(target), target)
    leftover = PLACEHOLDER.findall(text)
    if leftover:
        _fail(f"仍有未替换的占位符: {sorted(set(m[0] for m in leftover))}")
    return text


def render_agents(target: str, dest: Path, pi_tools: str | None = None) -> list[str]:
    """渲染角色文件到 dest：路径术语替换；pi_tools 非空时替换 frontmatter 的 tools 行。返回输出文件名。"""
    check_target(target)
    paths = load_paths(target)
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    for name in AGENT_FILES:
        source = REPO_ROOT / name
        if not source.is_file():
            continue
        text = replace_paths(source.read_text(encoding="utf-8"), paths, target)
        if pi_tools:
            text = re.sub(r"^tools: .*$", f"tools: {pi_tools}", text, count=1, flags=re.MULTILINE)
        (dest / name).write_text(text, encoding="utf-8")
        written.append(name)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", help=f"部署目标，可用: {', '.join(available_targets())}")
    parser.add_argument("-o", "--output", type=Path, help="输出文件；缺省写到 stdout")
    parser.add_argument("--agents", type=Path, metavar="DIR",
                        help="改为渲染全部角色文件到 DIR（只做路径替换）")
    parser.add_argument("--pi-tools", default=None, metavar="TOOLS",
                        help="配合 --agents：把 frontmatter 的 tools 行替换为此值")
    args = parser.parse_args()
    if args.agents:
        written = render_agents(args.target, args.agents, args.pi_tools)
        print(f"==> 已渲染 {len(written)} 个角色文件（{args.target}）→ {args.agents}", file=sys.stderr)
        return
    result = render(args.target)
    if args.output:
        args.output.write_text(result, encoding="utf-8")
        print(f"==> 已渲染 {args.target} → {args.output}", file=sys.stderr)
    else:
        try:
            sys.stdout.write(result)
        except BrokenPipeError:
            # 下游（如 head/awk）提前关闭管道，不足错误
            sys.exit(0)


if __name__ == "__main__":
    main()
