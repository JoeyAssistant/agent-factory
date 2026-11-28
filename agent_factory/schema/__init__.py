# agent_factory/schema/__init__.py
"""agent-factory PM 工作流 schema.

提供 5 个核心模型：
- Feature：feature 需求规格
- Issue：issue 报告
- FeatureIndex / FeatureIndexItem：feature 索引
- IssueIndex / IssueIndexItem：issue 索引
"""
from agent_factory.schema.enums import Priority
from agent_factory.schema.feature import FeatureStatus
from agent_factory.schema.issue import IssueStatus
from agent_factory.schema.feature import Background, E2ETestCase, ModuleSpec, Feature, Observation, QaCheckRun, SpecFunction, SubagentRun, WorktreeInfo
from agent_factory.schema.issue import (
    AnalysisItem,
    AnalysisType,
    ClosedResult,
    ConvertedResult,
    FixPlan,
    Issue,
    IssueCloseReason,
    IssueResult,
)
from agent_factory.schema.index import (
    FeatureIndex,
    FeatureIndexItem,
    IssueIndex,
    IssueIndexItem,
)

__all__ = [
    # 枚举
    "FeatureStatus",
    "IssueStatus",
    "Priority",
    # Feature 系列
    "Feature",
    "Background",
    "ModuleSpec",
    "SpecFunction",
    "Observation",
    "E2ETestCase",
    "WorktreeInfo",
    "SubagentRun",
    "QaCheckRun",
    # Issue
    "Issue",
    "IssueCloseReason",
    "AnalysisItem",
    "AnalysisType",
    "FixPlan",
    "ConvertedResult",
    "ClosedResult",
    "IssueResult",
    # Index 系列
    "FeatureIndex",
    "FeatureIndexItem",
    "IssueIndex",
    "IssueIndexItem",
]
