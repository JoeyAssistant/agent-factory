# agent_factory/schema/feature.py
"""Feature 模型（对应 .features/<id>/FEATURE.yaml）."""
from __future__ import annotations
from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from agent_factory.schema.compat import migrate_legacy_desc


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


FeatureSubagent = Literal["developer", "tester"]
# 已下线角色：不能新增调度记录（CLI --agent 不接受），历史记录仍可读取与补全
RetiredSubagent = Literal["poc", "qa", "qa-design-review", "test-writer"]
SubagentResult = Literal["complete", "pass", "fail", "lock_busy", "interrupted"]
QaCheckResult = Literal["pass", "fail", "lock_busy", "interrupted"]
QaMode = Literal["acceptance"]


class TimedRun(BaseModel):
    """执行记录共用的编号、任务与实测时间。"""
    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1, strict=True, description="所属记录列表内的执行编号")
    task: str = Field(..., min_length=1, description="本次任务描述")
    dispatched_at: datetime = Field(..., description="调度时间（UTC）")
    result: Optional[SubagentResult] = None
    duration_s: Optional[int] = Field(None, ge=0, strict=True,
        description="subagent 实测总耗时；未知时为空，不按调度时间估算")

    @field_validator("task")
    @classmethod
    def _task_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("task must not be blank")
        return value

    @field_validator("dispatched_at")
    @classmethod
    def _utc_timestamp(cls, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("dispatched_at must include a timezone")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def _pending_duration_unknown(self):
        if self.result is None and self.duration_s is not None:
            raise ValueError("unfinished run must have duration_s=null")
        return self


class QaCheckRun(TimedRun):
    """已下线验收子任务的历史记录，仅用于兼容读取与补全。"""
    # 下线角色仅兼容已有执行记录；CLI 不接受新增此类子任务。
    agent: Literal["qa-static", "qa-ut", "qa-e2e"]
    task_id: Optional[str] = Field(None, min_length=1,
        description="Agent tool 返回的任务标识；调用未成功时为空")
    result: Optional[QaCheckResult] = None

    @model_validator(mode="after")
    def _legacy_e2e_lock_result(self):
        if self.result == "lock_busy" and self.agent != "qa-e2e":
            raise ValueError("static child checks cannot return lock_busy")
        return self


class SubagentRun(TimedRun):
    """一条归属于 feature 的 subagent 调度记录。"""
    # 已下线角色仅保留历史文件读取兼容，不属于新调度的角色或模式。
    agent: Union[FeatureSubagent, RetiredSubagent]
    qa_mode: Optional[Union[QaMode, Literal["e2e-design-review"]]] = Field(None,
        description="正式 tester 验收标记；兼容已下线设计评审的历史记录")
    basis_digest: Optional[str] = Field(None, pattern=r"^[0-9a-f]{64}$",
        description="已下线设计评审的历史依据摘要，不参与状态流转")
    child_runs: list[QaCheckRun] = Field(default_factory=list,
        description="已下线验收子任务的历史记录；不计入顶层耗时汇总")

    @property
    def is_e2e_design_review(self) -> bool:
        """识别已下线设计评审的历史记录，仅用于读取与展示。"""
        return self.agent == "qa-design-review" or self.qa_mode == "e2e-design-review"

    @model_validator(mode="after")
    def _qa_children(self):
        if self.qa_mode is not None and self.agent not in ("tester", "qa"):
            raise ValueError("qa_mode is only supported for tester or legacy qa")
        if self.is_e2e_design_review:
            if self.basis_digest is None:
                raise ValueError("E2E design review requires basis_digest")
            if self.child_runs:
                raise ValueError("E2E design review cannot dispatch child checks")
            if self.result not in (None, "pass", "fail", "interrupted"):
                raise ValueError("E2E design review result must be pass, fail or interrupted")
        elif self.basis_digest is not None:
            raise ValueError("basis_digest is only supported for E2E design review")
        if self.child_runs and self.agent not in ("tester", "qa"):
            raise ValueError("child_runs are only supported for tester or legacy qa")
        ids = [run.id for run in self.child_runs]
        if len(ids) != len(set(ids)):
            raise ValueError("child run ids must be unique within a tester run")
        task_ids = [run.task_id for run in self.child_runs if run.task_id is not None]
        if len(task_ids) != len(set(task_ids)):
            raise ValueError("child task_ids must be unique within a tester run")
        # 同类检查重试时，以末次执行的验收结果为准；历史失败保留供演进分析。
        latest = {run.agent: run for run in sorted(self.child_runs, key=lambda run: run.id)}
        if self.result == "pass" and any(run.result != "pass" for run in latest.values()):
            raise ValueError("tester pass requires each latest child check to pass")
        return self


class Feature(BaseModel):
    """对应 .features/<NNN>-<slug>/FEATURE.yaml."""
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _accept_legacy_desc(cls, data):
        return migrate_legacy_desc(data)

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
    subagent_runs: list[SubagentRun] = Field(default_factory=list,
        description="每次 subagent 调度一条记录；由 PM 经 CLI 创建和补全")

    @model_validator(mode="after")
    def _unique_subagent_run_ids(self):
        ids = [run.id for run in self.subagent_runs]
        if len(ids) != len(set(ids)):
            raise ValueError("subagent_runs ids must be unique within a feature")
        return self

    @model_validator(mode="after")
    def _unique_spec_ids(self):
        ids = [scene.id for scene in self.spec]
        if len(ids) != len(set(ids)):
            raise ValueError("spec ids must be unique within a feature")
        return self
