"""Response model of GET /api/bnm/banks/{bank_id}/ml-explore (BNM-ML-2a): the exploratory scores of the frozen EU T-7 model.

Strict: no extra field is accepted or produced. Raw feature values are never exposed (only `features_present`)."""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.bnm_view.domain.model import ML_EXPLORE_LABEL

LABEL = ML_EXPLORE_LABEL


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MlRegime(Strict):
    """A listed regime (BNM page) the bank is under in that period: start <= period end <= end."""
    case_id: str
    regime: str = Field(description="licence_withdrawal | special_then_intensive_supervision | special_supervision_then_early_intervention | early_intervention")
    start: dt.date
    end: dt.date | None = Field(description="null = open (licence withdrawal)")


class MlRow(Strict):
    period: str = Field(description="Quarter YYYYQn of the June/December quarter end (same format as /series)")
    score: float = Field(description="Score of the frozen EU model, 0-1. NOT a probability for Moldova")
    rank: int = Field(description="Rank inside the period, 1 = highest score; ties share the best rank")
    banks_in_period: int = Field(description="Banks scored in the period (10-14): the rank is out of this number")
    above_threshold: bool = Field(description="score >= `threshold` of the response (the EU operating point)")
    band_min: float = Field(description="Lowest score over the primary run and all sensitivity variants (S1 x4, S2, S3)")
    band_max: float = Field(description="Highest score over the primary run and all sensitivity variants")
    features_present: int = Field(ge=0, le=7, description="Number of the 7 model features available for this row (the others were missing)")
    regime: MlRegime | None = Field(description="Listed regime in this period, else null")


class MlCaseRow(Strict):
    period: str
    phase: Literal["pre_start", "in_regime"]
    marker: str = Field(description="initial | intensive_supervision_from | early_intervention_from (escalation reached in this period)")
    banks_in_period: int
    score: float
    rank: int
    above_threshold: bool
    comparison_n: int = Field(description="Banks of the period under no listed regime, without this bank")
    comparison_median: float | None
    score_minus_comparison_median: float | None
    comparison_note: str | None = Field(description="`no comparison group` when fewer than 3 comparison banks")


class MlCase(Strict):
    case_id: str
    regime: str
    regime_start: dt.date
    regime_end: dt.date | None
    source_url: str = Field(description="BNM page that records the regime (config/bnm/ml_cases.yaml)")
    label: Literal["consistent", "inconsistent", "inconclusive", "not labelled", "descriptive only"] = Field(
        description="Pre-specified descriptive label (docs/design/bnm_ml.md section 5); never a test")
    label_reason: str
    pre_start_rows: int
    rows: list[MlCaseRow]


class MlRun(Strict):
    model_sha256: str
    git_head: str


class MlExploreResponse(Strict):
    label: Literal["experimental, EU model, not validated on Moldova"] = Field(description="Show next to every number of this response")
    threshold: float = Field(description="EU operating point 0.172820 (F2-optimal on the T-7 out-of-fold validation predictions); not calibrated for Moldova")
    model: str
    bank_id: str
    rows: list[MlRow] = Field(description="June and December rows, oldest first")
    cases: list[MlCase] = Field(description="Reference cases of this bank (BNM regimes); empty when it has none")
    run: MlRun
