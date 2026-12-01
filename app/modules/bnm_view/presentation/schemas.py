"""Response models of the BNM view."""
from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, Field


class Source(BaseModel):
    name: str
    report: str
    url: str
    export: dict[str, Any]
    download_date: str
    file: str
    sha256: str
    h4_run_baseline_commit: str


class RunInfo(BaseModel):
    kind: str                       # h4_record | current
    label: str
    directory: str
    run_date: str | None
    source_sha256: str
    head_commit: str | None = None


class Wrapped(BaseModel):
    run: RunInfo
    source: Source
    notes: list[str]


class LicenceWithdrawal(BaseModel):
    year: int
    date: dt.date | None = Field(None, description="Full ISO date from config/bnm/banks.yaml; null when only the year is recorded")
    note: str = Field(description="Plain-text description of the withdrawal")
    source_url: str = Field(description="URL of the NBM notice that records the withdrawal")


class BankInfo(BaseModel):
    id: str
    name: str
    status: str                     # active | failed | no_longer_reported
    first_quarter: str
    last_quarter: str
    last_reported_quarter: str | None     # set when the series ends before the last quarter
    licence_withdrawal: LicenceWithdrawal | None
    historical_names: list[str]


class Benchmark(BaseModel):
    name: str
    role: str


class BanksResponse(Wrapped):
    banks: list[BankInfo]
    benchmark: Benchmark


class ProfileInfo(BaseModel):
    key: str
    label: str
    regulatory: bool
    name: str | None = None


class StatusBank(BaseModel):
    id: str
    name: str
    status: str
    reason: str
    r0_alert: bool
    r1_alert: bool
    triggered_rules: list[str]


class StatusResponse(Wrapped):
    profile: ProfileInfo
    period: str
    regime: str
    counts: dict[str, int]
    banks: list[StatusBank]


class BankRef(BaseModel):
    id: str
    name: str
    status: str


class Indicators(BaseModel):
    """Every ratio is a FRACTION, not a percent: 0.2364 means 23.64%. Multiply by 100 to show a percent."""
    total_capital_ratio: float | None = Field(description="Fraction of risk-weighted assets (0.2364 = 23.64%)")
    tier1_ratio: float | None = Field(description="Fraction (0.2364 = 23.64%)")
    cet1_ratio: float | None = Field(description="Fraction (0.2364 = 23.64%); in the old regime it equals the Tier 1 ratio")
    npl_ratio: float | None = Field(description="Fraction (0.0872 = 8.72%); BNM classification, not the EBA NPE definition")
    leverage_ratio: float | None = Field(description="Fraction (0.10 = 10%)")
    lcr: float | None = Field(description="Fraction: 2.5 means 250%")
    lcr_definition: str | None


class StatusCell(BaseModel):
    status: str | None
    reason: str | None = None
    r0_alert: bool | None = None
    r1_alert: bool | None = None


class RegulatoryLevel(BaseModel):
    """A regulatory level of the quarter's profile, as the profile file states it (fractions, like `indicators`)."""
    rule_id: str
    indicator: str = Field(description="Key of `indicators` the level applies to, e.g. total_capital_ratio")
    kind: Literal["minimum", "buffer_band"]
    level: float = Field(description="FRACTION like `indicators` (0.055 = 5.5%). minimum: the regulatory minimum; buffer_band: the level above which the conservation buffer is met")
    band_from: float | None = Field(None, description="Fraction. buffer_band: the minimum of the same indicator (the band runs from there to `level`)")
    source: str = Field(description="Regulation and paragraph, or the DRSB1 file label, from the profile file")
    status: str | None = Field(None, description="verified | to_verify, as recorded in the profile file")


class SeriesPoint(BaseModel):
    period: str
    regime: str
    indicators: Indicators
    minima_profile: str = Field(description="Profile of this quarter's regime, e.g. `bnm_basel3 v1`")
    minima: list[RegulatoryLevel]
    status: dict[str, StatusCell | None]


class SeriesResponse(Wrapped):
    bank: BankRef
    profiles: list[ProfileInfo]
    series: list[SeriesPoint]


class PeriodInfo(BaseModel):
    period: str
    regime: str


class PeriodsResponse(Wrapped):
    periods: list[PeriodInfo]      # newest first


class RuleDetail(BaseModel):
    rule_id: str
    family: str | None
    severity: float | None
    value: float | None = Field(description="Input value of the rule, a fraction like `indicators`")
    threshold: Any
    threshold_source: str | None
    threshold_status: str | None


class ProfileQuarter(ProfileInfo):
    status: str | None
    reason: str | None = None
    r0_alert: bool | None = None
    r1_alert: bool | None = None
    rules: list[RuleDetail]


class DescriptiveCheck(BaseModel):
    group: str
    indicator: str
    source_row: int
    value: float | None = Field(description="Fraction (0.35 = 35%; LCR 2.5 = 250%)")
    limit: float | None = Field(description="Fraction, same unit as `value`")
    limit_kind: str
    threshold_text: str | None
    breach: bool | None
    counted: bool
    note: str | None
    limit_source: str


class QuarterResponse(Wrapped):
    bank: BankRef
    period: str
    regime: str
    indicators: Indicators
    profiles: dict[str, ProfileQuarter]
    descriptive_checks: list[DescriptiveCheck]
