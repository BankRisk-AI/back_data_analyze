"""Response schemas of the per-bank ML score routes (`/api/ml/banks/{bank_id}/scores` and `/history`)."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class CiBank(BaseModel):
    """Bank-cluster bootstrap 95% intervals [low, high] of the test metrics."""
    roc_auc: list[float] | None = None
    pr_auc: list[float] | None = None
    brier: list[float] | None = None
    recall_top10: list[float] | None = None
    precision_top10: list[float] | None = None


class TestMetrics(BaseModel):
    """Subset of the model card's test metrics (post-hoc T-7 design: wide intervals, read with `ci_bank`). All rates are fractions
    between 0 and 1 (0.19 = 19%), not percents."""
    __test__ = False
    roc_auc: float | None = None
    pr_auc: float | None = None
    recall_top10: float | None = Field(None, description="Fraction (0.38 = 38%)")
    precision_top10: float | None = Field(None, description="Fraction (0.15 = 15%)")
    base_rate: float | None = Field(None, description="Share of events in the test rows, a fraction")
    ci_bank: CiBank | None = None
    n_events: int | None = None


class AlertSetting(BaseModel):
    setting: str = Field(description="Threshold setting name, e.g. `top_10pct_per_period`, `operating_point_validation_f2`, `r0_breach`")
    alert: bool
    threshold: float | None = Field(None, description="Probability threshold (0-1) of a fixed-threshold setting, else null")
    top_share: float | None = Field(None, description="Fraction of the scored banks flagged per period for a top-share setting (0.1 = 10%), else null")
    note: str | None = None


class Contribution(BaseModel):
    feature: str = Field(description="Stored feature name, e.g. `npl_ratio:rank` or `sovereign_hhi:raw:missing`")
    base_indicator: str = Field(description="Feature name without its variant suffix (`npl_ratio`)")
    is_missing_indicator: bool = Field(description="True for a `:missing` column (the model saw that the value was missing)")
    value: float | None = Field(None, description="Feature value of the bank in the unit of the feature (ratios as fractions, `:rank` 0-1, `:rz` a z-score); null when missing")
    contribution: float = Field(description="Signed contribution to the score (SHAP value; for the logistic regression coefficient x standardised value)")


class ModelScore(BaseModel):
    model_id: int
    name: str
    algorithm: str
    status: str
    role: Literal["champion", "evaluation model"]
    design: str | None = None
    test_metrics: TestMetrics
    score: float | None = Field(None, description="Probability, a fraction between 0 and 1 (not a percent); null when the model has no score for this bank and period")
    rank: int | None = Field(None, description="1 = highest score among the banks scored by this model in this period; ties share the best rank")
    n_scored: int | None = Field(None, description="Banks scored by this model in this period")
    percentile: float | None = Field(None, description="PERCENT (0-100), unlike the other rates: 100 x (n_scored - rank) / (n_scored - 1); "
                            "100 for the highest score, 0 for the lowest, 100 when n_scored is 1")
    alerts: list[AlertSetting]
    contributions: list[Contribution]


class NoScoreReason(BaseModel):
    code: Literal["specialist_institution", "not_a_scoring_period", "missing_features", "no_panel_row"]
    message: str


class BankScores(BaseModel):
    bank_id: int
    period_end: date
    models: list[ModelScore]
    no_score_reason: NoScoreReason | None = Field(None, description="Set when no model has a score for this bank and period")


class HistoryAlert(BaseModel):
    setting: str
    alert: bool


class HistoryPeriod(BaseModel):
    period_end: date
    score: float = Field(description="Probability, a fraction between 0 and 1")
    rank: int
    n_scored: int
    percentile: float = Field(description="Percent, 0-100 (100 = highest score)")
    alerts: list[HistoryAlert]


class HistoryModel(BaseModel):
    model_id: int
    name: str
    algorithm: str
    status: str
    role: Literal["champion", "evaluation model"]


class BankHistory(BaseModel):
    bank_id: int
    model: HistoryModel
    periods: list[HistoryPeriod] = Field(description="Every scored period of the bank, oldest first")
