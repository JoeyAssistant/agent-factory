"""Shared utilities for CLI commands."""
from __future__ import annotations

import unicodedata
from pathlib import Path
from enum import Enum
from typing import Any, Optional

import yaml
from pydantic import BaseModel

from agent_factory.schema import FeatureIndex, IssueIndex


def _convert_enums_to_strings(obj: Any) -> Any:
    """Recursively convert Enum objects to their string values."""
    if isinstance(obj, Enum):
        return obj.value
    elif isinstance(obj, dict):
        return {k: _convert_enums_to_strings(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_convert_enums_to_strings(item) for item in obj]
    return obj


def load_yaml(path: Path) -> dict:
    """Load YAML file as dict."""
    with path.open() as f:
        return yaml.safe_load(f) or {}


def dump_yaml(path: Path, data: Any) -> None:
    """Dump data to YAML file (Unicode preserved, sort_keys=False)."""
    if isinstance(data, BaseModel):
        data = data.model_dump(mode="json", by_alias=True, exclude_none=False)
    else:
        # Handle nested enums in dicts/lists
        data = _convert_enums_to_strings(data)
    with path.open("w") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False, default_flow_style=False)


def find_feature_dir(feature_id: int) -> Path:
    """Find feature directory by looking up title in index.yaml.

    title field = directory name (e.g., '057-cli-only-data-access').
    """
    idx_path = Path(".features") / "index.yaml"
    if not idx_path.exists():
        raise FileNotFoundError(f"Index file missing: {idx_path}")
    idx = FeatureIndex.model_validate(load_yaml(idx_path))
    item = next((i for i in idx.features if i.id == feature_id), None)
    if not item:
        raise FileNotFoundError(f"Feature {feature_id} not in index")
    p = Path(".features") / item.title
    if not p.exists():
        raise FileNotFoundError(f"Feature {feature_id} directory missing: {p}")
    return p


def find_issue_dir(issue_id: int) -> Path:
    """Find issue directory by looking up title in index.yaml."""
    idx_path = Path(".issues") / "index.yaml"
    if not idx_path.exists():
        raise FileNotFoundError(f"Index file missing: {idx_path}")
    idx = IssueIndex.model_validate(load_yaml(idx_path))
    item = next((i for i in idx.issues if i.id == issue_id), None)
    if not item:
        raise FileNotFoundError(f"Issue {issue_id} not in index")
    p = Path(".issues") / item.title
    if not p.exists():
        raise FileNotFoundError(f"Issue {issue_id} directory missing: {p}")
    return p


def format_error(error_type: str, detail: str, context: Optional[str] = None) -> str:
    """Format error message for stderr output."""
    lines = [f"Error: {error_type}", f"  {detail}"]
    if context:
        lines.append(f"  Context: {context}")
    return "\n".join(lines)


def next_feature_id() -> int:
    """Get next feature id from .features/index.yaml (max + 1)."""
    idx_path = Path(".features") / "index.yaml"
    if not idx_path.exists():
        return 1
    idx = FeatureIndex.model_validate(load_yaml(idx_path))
    if not idx.features:
        return 1
    return max(item.id for item in idx.features) + 1


def next_issue_id() -> int:
    """Get next issue id from .issues/index.yaml (max + 1)."""
    idx_path = Path(".issues") / "index.yaml"
    if not idx_path.exists():
        return 1
    idx = IssueIndex.model_validate(load_yaml(idx_path))
    if not idx.issues:
        return 1
    return max(item.id for item in idx.issues) + 1


# ---------- 终端表格显示（中文等宽对齐，零依赖） ----------

def display_width(text: str) -> int:
    """终端显示宽度：东亚全角/宽字符算 2 列，其余算 1。"""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def pad(text: str, width: int) -> str:
    """按显示宽度右侧补空格到 width 列。"""
    return text + " " * max(0, width - display_width(text))


def truncate_display(text: str, width: int) -> str:
    """按显示宽度截断；超宽时截到 width-1 列并补省略号。"""
    if display_width(text) <= width:
        return text
    out, used = [], 0
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        if used + w > width - 1:
            break
        out.append(ch)
        used += w
    return "".join(out) + "…"


def headline(summary: str | None, user_input: str | None, fallback: str) -> str:
    """列表标题：summary 优先；否则取 user_input 首行；都没有用 fallback（目录名）。"""
    if summary and summary.strip():
        return summary.strip()
    if user_input:
        first = next((line.strip() for line in user_input.splitlines() if line.strip()), "")
        if first:
            return first
    return fallback
