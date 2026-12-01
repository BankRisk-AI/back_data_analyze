"""Typed rows of the ML registry routes: models (with their model card) and experiments.

Units: every metric, probability and share is a FRACTION between 0 and 1 (0.19 = 19%), never a percent; `percentile` fields of the
bank routes are the only 0-100 values. Feature values in `features` are stored in the unit of the feature (ratios as fractions,
`:rank` in 0-1, `:rz` a robust z-score, `:vol` a volatility of a fraction)."""
from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.eba_ml.presentation.bank_schemas import CiBank

FRACTION = "fraction between 0 and 1 (0.19 = 19%)"


class LabelSpec(BaseModel):
    name: str
    kind: str | None = None
    horizon: int | None = Field(None, description="Months")
    tail: float | None = Field(None, description="Tail share of the weak-event definition, a fraction (0.05 = 5%)")
    e3: bool | None = None
    e3_kind: str | None = None
    exits: bool | None = None
    drop_scope_changes: bool | None = None


class Seeds(BaseModel):
    model: int
    cv_groups: int | None = None
    bootstrap: int | None = None


class TrainingInfo(BaseModel):
    rows: int
    events: int
    start: dt.date | None = Field(None, description="First training period (ISO date)")
    end: dt.date | None = Field(None, description="Last training period (ISO date)")


class CvScores(BaseModel):
    mean_pr_auc: float | None = Field(None, description=f"Mean over the validation years of the PR-AUC, {FRACTION}")
    pr_auc_by_year: dict[str, float] | None = Field(None, description="Validation year (YYYY) -> PR-AUC")
    all_candidates: dict[str, float] | None = Field(None, description="Algorithm -> mean PR-AUC of its best configuration")


class TestMetricsFull(BaseModel):
    """Test-period metrics of a model. Ratios and rates are fractions (0.38 = 38%); `ci_*` are 95% bootstrap intervals [low, high]."""
    __test__ = False
    roc_auc: float | None = None
    pr_auc: float | None = None
    base_rate: float | None = Field(None, description=f"Share of events in the test rows, {FRACTION}")
    brier: float | None = None
    recall_top10: float | None = Field(None, description=f"Share of events in the top 10% of scores, {FRACTION}")
    precision_top10: float | None = Field(None, description=f"Share of the top 10% that are events, {FRACTION}")
    ci_bank: CiBank | None = Field(None, description="Bank-cluster bootstrap intervals")
    ci_country: CiBank | None = Field(None, description="Country-cluster bootstrap intervals")
    n_rows: int | None = None
    n_events: int | None = None
    n_banks: int | None = None
    n_countries: int | None = None


class OperatingPointValidation(BaseModel):
    f2_oof: float | None = Field(None, description="F2 of the threshold on the out-of-fold validation predictions")
    oof_rows: int | None = None
    oof_events: int | None = None


class OperatingPointTest(BaseModel):
    rows: int | None = None
    events: int | None = None
    alerts: int | None = None
    caught: int | None = None
    precision: float | None = Field(None, description=FRACTION)
    recall: float | None = Field(None, description=FRACTION)


class ModelCard(BaseModel):
    """The model card as stored. T-7 cards (champion and evaluation models) carry every field below; older designs (T3, stage 5c) carry
    a subset (`label`, `tail_quantile`, `dataset_hash`, `operating_point`, `operating_point_f2`, `git_commit`, `space`, `r0_levels`, ...)
    and any extra key they hold is passed through."""
    model_config = ConfigDict(extra="allow")
    design: str | None = Field(None, description="e.g. `T-7 final`; the post-hoc design, T3 is the pre-specified result")
    design_full: str | None = None
    role: Literal["evaluation model"] | None = Field(None, description="Set on evaluation models; the champion has no role (its `status` says champion)")
    default_alert_mode: str | None = Field(None, description="Threshold setting shown by default, e.g. `top_10pct_per_period`")
    top_alert_share: float | None = Field(None, description=f"Share flagged per period in `top_10pct_per_period`, {FRACTION}")
    operating_point: float | None = Field(None, description="Probability threshold of the fixed-threshold mode (0-1); null when the model has none")
    operating_point_name: str | None = Field(None, description="Threshold setting name of the fixed-threshold mode")
    operating_point_source: str | None = None
    operating_point_source_file: str | None = None
    operating_point_source_sha256: str | None = None
    operating_point_validation: OperatingPointValidation | None = None
    operating_point_test: OperatingPointTest | None = None
    operating_point_f2: float | None = Field(None, description="T3 cards: the F2-optimal threshold")
    algorithm: str | None = None
    format: str | None = Field(None, description="Artifact format, `joblib` or `xgboost_json`")
    feature_set: str | None = None
    features: list[str] | None = Field(None, description="`indicator:variant` columns the model reads")
    label: str | None = None
    label_spec: LabelSpec | None = None
    grid: str | None = None
    hyperparameters: dict[str, Any] | None = None
    seeds: Seeds | None = None
    cv_scores: CvScores | None = None
    test_metrics: TestMetricsFull | None = None
    training: TrainingInfo | None = Field(None, description="Training rows, events and the training period (start, end)")
    model_sha256: str | None = None
    dataset_sha256: str | None = None
    dataset_file_sha256: str | None = None
    panel_hash: str | None = None
    git_head: str | None = None
    config_sha256: dict[str, str] | None = None
    tail_quantile: float | None = None
    dataset_hash: str | None = None
    git_commit: str | None = None
    space: str | None = None
    r0_levels: Any = None
    source: str | None = Field(None, description="Where the bundle came from (path)")
    note: str | None = None
    python: str | None = None
    protected: bool | None = None


class ModelRow(BaseModel):
    """A row of `ml_model` (`GET /api/ml/models`, `/models/{id}`)."""
    model_id: int
    experiment_id: int
    name: str
    target: str
    grid: str
    algorithm: str
    hyperparameters: dict[str, Any] | None = None
    artifact_sha256: str | None = None
    model_card: ModelCard | None = None
    status: str = Field(description="champion | validated | archived (and training states)")
    protected: bool
    created_at: dt.datetime


class ExperimentConfig(BaseModel):
    """What the experiment was asked to do (a training request) or, for imported designs, how it was built."""
    model_config = ConfigDict(extra="allow")
    target: str | None = None
    grid: str | None = None
    feature_set: str | None = None
    content_hash: str | None = None
    label: str | None = None
    tail_quantile: float | None = Field(None, description=FRACTION)
    algorithms: list[str] | None = None
    seed: int | None = None
    folds: list[int] | None = None
    budget: int | None = None
    thresholds: list[str] | None = None
    design: str | None = None
    features: list[str] | None = None


class ExperimentMetrics(BaseModel):
    model_config = ConfigDict(extra="allow")
    cv: CvScores | None = None
    test: TestMetricsFull | None = None
    pooled: dict[str, Any] | None = Field(None, description="T3 / training runs: pooled out-of-sample metrics (fractions)")
    final: dict[str, Any] | None = Field(None, description="T3 / training runs: final test metrics (fractions)")


class ArtifactRefs(BaseModel):
    model_config = ConfigDict(extra="allow")
    job_id: int | None = Field(None, description="The queued training job")
    bundle: str | None = None
    model_sha256: str | None = None
    result: str | None = None


class ExperimentRow(BaseModel):
    """A row of `ml_experiment` (`GET /api/ml/experiments`, `/experiments/{id}`)."""
    experiment_id: int
    dataset_id: int
    config: ExperimentConfig
    seed: int
    folds: list[int]
    budget: int
    status: str = Field(description="queued | running | completed | failed | cancelled")
    progress: int = Field(description="Percent, 0-100 (not a fraction)")
    metrics: ExperimentMetrics | None = None
    artifact_refs: ArtifactRefs | None = None
    created_at: dt.datetime
    updated_at: dt.datetime
    protected: bool
    created_by: int | None = None
