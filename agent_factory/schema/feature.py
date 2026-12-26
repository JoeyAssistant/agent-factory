# agent_factory/schema/feature.py
"""Feature 模型（对应 .features/<id>/FEATURE.yaml）."""
from __future__ import annotations
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent_factory.schema.compat import migrate_legacy_feature


class FeatureStatus(str, Enum):
    """Feature 生命周期状态."""
    DRAFT = "draft"
    EXPLORING = "exploring"
    DESIGNING = "designing"
    APPROVED = "approved"
    IMPLEMENTING = "implementing"
    QA_REVIEWING = "qa-reviewing"
    DONE = "done"
    CANCELLED = "cancelled"


class Background(BaseModel):
    """需求背景（嵌套）."""
    model_config = ConfigDict(extra="forbid")
    pain_point: Optional[str] = Field(None, description="解决什么痛点")
    benefit: Optional[str] = Field(None, description="带来什么收益")


class SceneSpec(BaseModel):
    """场景登记；正文在 specs/<id>/spec.md，由 PM 按 spec-template.md 编写。"""
    model_config = ConfigDict(extra="forbid")
    id: str = Field(..., pattern=r"^spec-(?:[0-9]{3}|[1-9][0-9]{3,})$", description="场景编号（spec-001 起，无前导零），与 specs/<id>/ 目录名一致")
    name: str = Field(..., min_length=1, description="场景名称")
    module: str = Field(..., min_length=1, description="涉及模块")


class WorktreeInfo(BaseModel):
    """feature 绑定的 git worktree（agent-factory worktree new 时由 CLI 写入）."""
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., description="worktree 目录名（.worktrees/ 下）")
    branch: str = Field(..., description="绑定的分支名")
    path: str = Field(..., description="相对主仓根的路径")
    base: Optional[str] = Field(None,
        description="基线分支（创建时的 --base 值）；历史记录可能缺失")


class Feature(BaseModel):
    """对应 .features/<NNN>-<slug>/FEATURE.yaml."""
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _accept_legacy_fields(cls, data):
        return migrate_legacy_feature(data)

    id: int = Field(..., ge=1, le=999, description="feature 编号")
    title: str = Field(..., description="目录名（不可改，创建时通过 --slug 决定）")
    user_input: str = Field(..., description="用户原始需求描述（create 时必填）")
    summary: Optional[str] = Field(None, max_length=50,
        description="一句话总结（≤50 字）：以「支持 xxx 功能 / 解决 xxx 问题」开头，一眼明确做什么；需求收集阶段 PM 提炼，经用户确认后写入")

    background: Optional[Background] = Field(None, description="需求背景（draft 阶段填）")
    source_issue: Optional[int] = Field(None, ge=1, le=999,
        description="来源 issue 编号（由 issue 转换而来时写入）")
    spec: list[SceneSpec] = Field(default_factory=list,
        description="场景登记表：每个可验收场景一条，id 与 specs/<id>/spec.md 目录对应；通过 `feature set spec --file` 整列表写入")
    deploy: list[str] = Field(default_factory=list,
        description="上线变更清单：代码合入后需人工完成的操作，一条一行，写清「做什么 + 怎么算完成」；无则为空列表")
    # 父子关联（拆分产生）：由 CLI 在 `feature new --parent` 时一次写入，之后不变
    parent: Optional[int] = Field(None, ge=1, le=999,
        description="父 feature 编号（拆分出的子 feature 才有；权威字段）")
    children: list[int] = Field(default_factory=list,
        description="子 feature 编号列表（拆分出的父 feature 才有；派生视图，权威是子的 parent）")
    worktree: Optional[WorktreeInfo] = Field(None,
        description="绑定的 worktree（worktree new 时写入，worktree remove 时清除）")
    @model_validator(mode="after")
    def _unique_spec_ids(self):
        ids = [scene.id for scene in self.spec]
        if len(ids) != len(set(ids)):
            raise ValueError("spec ids must be unique within a feature")
        return self
