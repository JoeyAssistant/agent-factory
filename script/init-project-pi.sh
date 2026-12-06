#!/usr/bin/env bash
# agent-factory Pi 一键部署：把 PM 工作流资产安装到目标 agent 项目（Pi 宿主）
#
# 用法:
#   init-project-pi.sh <target-project-dir>                        # 一体项目（unified，默认）
#   init-project-pi.sh <target-project-dir> --prod <path>          # dev 与 prod 分离（split）
#   init-project-pi.sh <target-project-dir> --base-branch <ref>    # 指定默认基线分支
#
# 做的事:
#   1. git init（如目标还不是 git 仓）
#   2. 创建 .features/ .issues/ .lints/ .pi/agents/
#   3. 部署 6 个角色文件到 .pi/agents/，写入时按 script/agent-models.pi.env 替换 model 行，
#      tools 行（如有）替换为 Pi 工具集
#   4. .pi/APPEND_SYSTEM.md 软链到本仓 agent-pm.md（单一真源，跟随主仓更新）
#   5. 复制 design-reference.md + agent-architecture.drawio + browser-reference.md 到 .pi/agents/
#   6. agent-factory.yaml 仅在缺失时生成；已存在则不覆盖
#   7. 检查 agent-factory CLI 可用性
#
# 可重复执行（幂等）：重跑 = 更新资产到最新版；软链与手写 yaml 不动。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$SCRIPT_DIR/script/agent-models.pi.env"
PI_TOOLS="read, grep, find, ls, bash, edit, write"
ROLES="developer tester qa-diagnosis patrol patrol-py-lint patrol-comments"

TARGET=""
PROD_ROOT=""
BASE_BRANCH=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prod) PROD_ROOT="${2:?--prod 需要路径参数}"; shift 2 ;;
    --base-branch) BASE_BRANCH="${2:?--base-branch 需要分支名}"; shift 2 ;;
    -*) echo "未知参数: $1" >&2; exit 1 ;;
    *) TARGET="$1"; shift ;;
  esac
done

[[ -n "$TARGET" ]] || { echo "用法: $0 <target-project-dir> [--prod <prod-root>] [--base-branch <ref>]" >&2; exit 1; }
[[ -f "$ENV_FILE" ]] || { echo "缺少 $ENV_FILE" >&2; exit 1; }

TARGET="$(cd "$(dirname "$TARGET")" && pwd)/$(basename "$TARGET")"
mkdir -p "$TARGET"
cd "$TARGET"

echo "==> 目标项目: $TARGET"

# 1. git init
if [[ ! -d .git ]]; then
  git init -q
  echo "==> git init 完成"
fi

# 2. 目录结构 + .gitignore 追加
mkdir -p .features .issues .lints .pi/agents .worktrees
for entry in .worktrees/ .patrol/; do
  mkdir -p "${entry%/}"
  grep -qx "$entry" .gitignore 2>/dev/null || { echo "$entry" >> .gitignore; echo "==> .gitignore 已追加 $entry"; }
done

# 3. 角色文件（model 按 env 替换；tools 行如有则替换为 Pi 工具集）
for role in $ROLES; do
  src="$SCRIPT_DIR/$role.md"
  [[ -f "$src" ]] || { echo "!! 缺少角色文件 $role.md，跳过"; continue; }
  model=$(grep -E "^${role}=" "$ENV_FILE" | head -1 | cut -d= -f2-)
  [[ -n "$model" ]] || { echo "!! $role 在 agent-models.pi.env 无条目，跳过"; continue; }
  sed -e "s/^model: .*/model: $model/" -e "s/^tools: .*/tools: $PI_TOOLS/" "$src" > ".pi/agents/$role.md"
  echo "==> .pi/agents/$role.md (model: $model)"
done

# 4. PM 提示词软链（单一真源，跟随 agent-factory 主仓更新）
ln -sfn "$SCRIPT_DIR/agent-pm.md" .pi/APPEND_SYSTEM.md
echo "==> .pi/APPEND_SYSTEM.md -> $(readlink .pi/APPEND_SYSTEM.md)"

# 5. 设计参考资产
cp "$SCRIPT_DIR/design-reference.md" "$SCRIPT_DIR/agent-architecture.drawio" "$SCRIPT_DIR/browser-reference.md" .pi/agents/

# 6. 拓扑配置（仅在缺失时生成；已有配置归用户所有，不覆盖）
YAML_FILE=.pi/agents/agent-factory.yaml
if [[ -e "$YAML_FILE" ]]; then
  echo "==> $YAML_FILE 已存在，跳过写入（保留手写配置）"
  if [[ -n "$PROD_ROOT" ]]; then
    grep -qE '^topology:[[:space:]]*split' "$YAML_FILE" || echo "!! 现有 topology 非 split；如需切换请手工编辑 $YAML_FILE"
    grep -qF "root: $PROD_ROOT" "$YAML_FILE" || echo "!! 现有 prod.root 与 --prod $PROD_ROOT 不一致；如需修改请手工编辑 $YAML_FILE"
  fi
elif [[ -n "$PROD_ROOT" || -n "$BASE_BRANCH" ]]; then
  {
    if [[ -n "$PROD_ROOT" ]]; then
      echo "topology: split                  # dev 与 prod 分离：同机两个部署目录"
      echo "prod:"
      echo "  root: $PROD_ROOT"
    fi
    if [[ -n "$BASE_BRANCH" ]]; then
      echo "base_branch: $BASE_BRANCH          # 顶层 feature 的默认基线分支"
    fi
  } > "$YAML_FILE"
  echo "==> 已生成 $YAML_FILE"
fi

# 7. CLI 检查
if command -v agent-factory >/dev/null 2>&1; then
  echo "==> agent-factory CLI: $(command -v agent-factory)"
elif [[ -x "$SCRIPT_DIR/.venv/bin/agent-factory" ]]; then
  echo "==> agent-factory CLI（venv）: $SCRIPT_DIR/.venv/bin/agent-factory"
else
  echo "!! agent-factory CLI 未安装。安装：cd $SCRIPT_DIR && python3 -m venv .venv && .venv/bin/pip install -U pip setuptools && .venv/bin/pip install -e ."
fi

echo ""
echo "部署完成："
echo "  .pi/agents/{developer,tester,qa-diagnosis,patrol,patrol-py-lint,patrol-comments}.md   subagents（model 按 agent-models.pi.env）"
echo "  .pi/APPEND_SYSTEM.md -> agent-pm.md   PM system prompt（软链单一真源）"
echo "  .pi/agents/{design-reference.md,agent-architecture.drawio,browser-reference.md}   PM 设计参考与浏览器手册"
echo "  .features/ .issues/ .lints/   状态目录"
echo "  .worktrees/   feature worktree 落点（已入 .gitignore）"
echo ""
echo "启动 PM："
echo "  cd $TARGET && pi    # 首次启动会请求项目信任，批准即可自动加载 APPEND_SYSTEM"
