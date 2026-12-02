"""Fixed vocabulary of the BNM view: profile keys and labels, regimes, notes. Pure: no I/O."""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.exceptions import AppError, InvalidParameter, NotFoundError

PERIOD_PATTERN = r"^\d{4}Q[1-4]$"
ML_EXPLORE_LABEL = "experimental, EU model, not validated on Moldova"       # shown next to every exploratory score (BNM-ML)
_PERIOD = re.compile(PERIOD_PATTERN)
OLD_REGIME_LAST = "2018Q2"            # up to 2018Q2 the old BNM capital definition, from 2018Q3 Basel III (decision 109/2018)


class BnmUnavailable(AppError):
    """BNM_DATABASE_URL is not set or the BNM database / the H4 run files cannot be read (API: 503 problem+json)."""

    kind = "bnm-unavailable"
    status = 503
    title = "BNM data unavailable"


class BnmNoData(NotFoundError):
    """The run holds no data for the requested quarter (404 problem+json `bnm-no-data`: the UI shows a plain message, not an error page)."""

    kind = "bnm-no-data"
    title = "No BNM data for this quarter"


@dataclass(frozen=True)
class ProfileKind:
    key: str
    label: str
    regulatory: bool
    file_suffix: str            # bnm_v1_<regime><suffix>.yaml
    run_dir: str                # below data/bnm/H4_run ("" = the H4 run itself)


PROFILES = {
    "legal": ProfileKind("legal", "BNM regulatory", True, "", ""),
    "npl_eba": ProfileKind("npl_eba", "sensitivity: EBA NPL thresholds, non-regulatory", False, "_npl_eba", "sensitivity_npl_eba"),
}

NOTES = (
    "NPL ratio follows BNM Regulation 231/2011 (BNM classification), not the EBA NPE definition.",
    "ROE is not available: the BNM ROE (DRSB1 indicator 3.2) is on average equity, not RoCET1, and no profile rule uses it.",
    "Ratios are fractions (0.2364 = 23.64%). Old regime (up to 2018Q2): the CET1 ratio is the Tier 1 ratio (no CET1 concept); "
    "Basel III (from 2018Q3): Tier 1 equals CET1 (AT1 = 0, verified where Tier 2 is reported).",
    "Statuses are the recorded H4 run (docs/audit/H4_results.md), not recomputed. LCR and the concentration limits are descriptive "
    "checks outside the rule engine and do not enter the status.",
    "Bank ids are registry slugs; BNM has no LEI. The sector total is a benchmark, not a bank.",
)


def check_period(value: str) -> str:
    if not _PERIOD.match(value or ""):
        raise InvalidParameter(f"period must look like 2015Q1, got {value!r}")
    return value


def check_profile(key: str) -> ProfileKind:
    if key not in PROFILES:
        raise InvalidParameter(f"profile must be one of {sorted(PROFILES)}, got {key!r}")
    return PROFILES[key]


def regime_of(period: str) -> str:
    return "old" if period <= OLD_REGIME_LAST else "basel3"


def quarter_of(year: int, month: int) -> str:
    return f"{year}Q{(month - 1) // 3 + 1}"


ACTIVE, FAILED, NO_LONGER_REPORTED = "active", "failed", "no_longer_reported"
H4_RECORD = {"kind": "h4_record", "label": "H4 record (thesis result, tag h4-result)", "run_date": "2026-11-30"}   # data/bnm/H4_run is frozen


def bank_status(bank: dict, overall_last_quarter: str) -> str:
    """failed: a licence withdrawal is recorded with a source_url; no_longer_reported: the series ends before the last quarter."""
    withdrawal = bank.get("licence_withdrawal") or {}
    if withdrawal.get("source_url"):
        return FAILED
    return NO_LONGER_REPORTED if str(bank["last_quarter"]) < overall_last_quarter else ACTIVE
