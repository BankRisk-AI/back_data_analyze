"""Response models of the BNM view."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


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
    note: str
    source: str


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
    total_capital_ratio: float | None
    tier1_ratio: float | None
    cet1_ratio: float | None
    npl_ratio: float | None
    leverage_ratio: float | None
    lcr: float | None
    lcr_definition: str | None


class StatusCell(BaseModel):
    status: str | None
    reason: str | None = None
    r0_alert: bool | None = None
    r1_alert: bool | None = None


class SeriesPoint(BaseModel):
    period: str
    regime: str
    indicators: Indicators
    status: dict[str, StatusCell | None]


class SeriesResponse(Wrapped):
    bank: BankRef
    profiles: list[ProfileInfo]
    series: list[SeriesPoint]


class RuleDetail(BaseModel):
    rule_id: str
    family: str | None
    severity: float | None
    value: float | None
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
    value: float | None
    limit: float | None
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
