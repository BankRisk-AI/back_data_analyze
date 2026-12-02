"""Read-only access to the BNM-ML-1 run (`data/bnm/ml_explore`, a protected write-once folder): read once, hashes verified, cached.

Nothing is written. A file that cannot be read gives BnmUnavailable (503); a hash or a count that differs from run.json gives
BnmMlIntegrity (409): the displayed scores must be the ones of the recorded run."""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config.settings import PROJECT_ROOT
from app.core.exceptions import AppError
from app.modules.bnm_view.domain.model import BnmUnavailable

RUN_DIR = Path("data/bnm/ml_explore")
CASES_CONFIG = Path("config/bnm/ml_cases.yaml")
THRESHOLD_NOMINAL = 0.172820
VARIANTS = 6                                  # S1 x4, S2, S3
FEATURES = ("total_capital_ratio:rz", "npl_ratio:rank", "npl_ratio:vol", "roe_annualised:raw", "roe_annualised:vol",
            "sovereign_hhi:raw", "loan_growth_yoy:raw")


class BnmMlIntegrity(AppError):
    """The recorded BNM-ML run does not match its run.json (hash or row count): API 409 problem+json."""

    kind = "bnm-ml-integrity"
    status = 409
    title = "BNM exploratory run integrity check failed"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class MlExploreData:
    run: dict
    scores: dict[str, list[dict]]            # bank id -> rows (period ascending)
    band: dict[tuple[str, str], tuple[float, float]]
    cases: dict[str, list[dict]]             # bank id -> case dicts (rows grouped)
    case_by_id: dict[str, dict]


def _csv(path: Path) -> list[dict]:
    try:
        return list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))
    except OSError as exc:
        raise BnmUnavailable(f"cannot read {path.name} of the BNM exploratory run: {exc.strerror}") from exc


def _verify(root: Path, run: dict, n_scores: int) -> None:
    def check(label: str, path: Path, expected: str) -> None:
        try:
            actual = _sha256(path)
        except OSError as exc:
            raise BnmUnavailable(f"cannot read {path} to verify the BNM exploratory run: {exc.strerror}") from exc
        if actual != expected:
            raise BnmMlIntegrity(f"{label} differs from the recorded run (sha256 {actual[:12]}…, recorded {expected[:12]}…)")
    check("model.joblib", root / run["model"]["dir"] / "model.joblib", run["model"]["sha256"])
    check("DRSB1 export", root / run["drsb1"]["file"], run["drsb1"]["sha256"])
    check("config/bnm/ml_cases.yaml", root / CASES_CONFIG, run["cases_sha256"])
    if abs(float(run["threshold"]["value"]) - THRESHOLD_NOMINAL) > 5e-7:
        raise BnmMlIntegrity("the recorded threshold is not 0.172820")
    if n_scores != run["semiannual_rows"] or len(run["sensitivities"]) != VARIANTS:
        raise BnmMlIntegrity("scores.csv or the sensitivities do not match run.json")


def _quarter(period: str) -> str:
    return f"{period[:4]}Q{(int(period[5:7]) - 1) // 3 + 1}"


def load(root: Path | None = None, run_dir: Path = RUN_DIR) -> MlExploreData:
    root = Path(root) if root else PROJECT_ROOT
    folder = root / run_dir
    try:
        run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    except OSError as exc:
        raise BnmUnavailable(f"the BNM exploratory run is not available ({run_dir}): {exc.strerror}") from exc
    scores_rows, sens_rows, case_rows = _csv(folder / "scores.csv"), _csv(folder / "sensitivity.csv"), _csv(folder / "cases.csv")
    _verify(root, run, len(scores_rows))
    try:
        cfg = yaml.safe_load((root / CASES_CONFIG).read_text(encoding="utf-8"))["cases"]
    except OSError as exc:
        raise BnmUnavailable(f"cannot read {CASES_CONFIG}: {exc.strerror}") from exc
    source = {c["id"]: c["source_url"] for c in cfg}

    band: dict[tuple[str, str], list[float]] = {}
    for r in scores_rows:
        band[(r["bank"], r["period"])] = [float(r["score"])]
    for r in sens_rows:
        band[(r["bank"], r["period"])].append(float(r["score_variant"]))
    bands = {k: (min(v), max(v)) for k, v in band.items()}

    cases_meta: dict[str, dict] = {}
    for r in case_rows:
        c = cases_meta.setdefault(r["case_id"], {
            "case_id": r["case_id"], "bank": r["bank"], "regime": r["regime"], "regime_start": r["regime_start"],
            "regime_end": r["regime_end"] or None, "source_url": source[r["case_id"]], "label": r["label"],
            "label_reason": r["label_reason"], "pre_start_rows": int(r["pre_start_rows"]), "rows": []})
        c["rows"].append({"period": _quarter(r["period"]), "phase": r["phase"], "marker": r["marker"], "banks_in_period": int(r["n_banks"]),
                          "score": float(r["score"]), "rank": int(r["rank"]), "above_threshold": r["above_threshold"] == "True",
                          "comparison_n": int(r["comparison_n"]),
                          "comparison_median": float(r["comparison_median"]) if r["comparison_median"] != "" else None,
                          "score_minus_comparison_median": float(r["score_minus_comparison_median"]) if r["score_minus_comparison_median"] != "" else None,
                          "comparison_note": r["comparison_note"] or None})
    by_bank_cases: dict[str, list[dict]] = {}
    for c in cases_meta.values():
        by_bank_cases.setdefault(c["bank"], []).append(c)

    scores: dict[str, list[dict]] = {}
    for r in sorted(scores_rows, key=lambda x: (x["bank"], x["period"])):
        lo, hi = bands[(r["bank"], r["period"])]
        regime_ids = [x for x in r["under_regime"].split(";") if x]
        case = cases_meta.get(regime_ids[0]) if regime_ids else None
        scores.setdefault(r["bank"], []).append({
            "period": _quarter(r["period"]), "score": float(r["score"]), "rank": int(r["rank"]), "banks_in_period": int(r["n_banks"]),
            "above_threshold": r["above_threshold"] == "True", "band_min": lo, "band_max": hi,
            "features_present": sum(1 for f in FEATURES if r[f] != ""),
            "regime": {"case_id": case["case_id"], "regime": case["regime"], "start": case["regime_start"], "end": case["regime_end"]} if case else None})
    return MlExploreData(run=run, scores=scores, band=bands, cases=by_bank_cases, case_by_id=cases_meta)


@lru_cache(maxsize=1)
def cached() -> MlExploreData:
    """The real run, read and verified once per process."""
    return load()
