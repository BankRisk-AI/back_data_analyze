"""A tiny BNM-ML run (files with matching hashes) for the ml-explore view tests: one bank with a regime, one without."""
import csv
import hashlib
import json
from pathlib import Path

import yaml

FEATURES = ["total_capital_ratio:rz", "npl_ratio:rank", "npl_ratio:vol", "roe_annualised:raw", "roe_annualised:vol", "sovereign_hhi:raw", "loan_growth_yoy:raw"]
SCORE_FIELDS = ["bank", "period", "n_banks", *FEATURES, "score", "rank", "above_threshold", "under_regime"]
SENS_FIELDS = ["variant", "bank", "period", "score_primary", "score_variant", "score_change", "above_primary", "above_variant"]
CASE_FIELDS = ["case_id", "bank", "regime", "regime_start", "regime_end", "period", "phase", "marker", "n_banks", "score", "rank", "above_threshold",
               "comparison_n", "comparison_median", "score_minus_comparison_median", "comparison_note", "label", "label_reason", "pre_start_rows"]
VARIANTS = ["S1_median", "S1_p10", "S1_p90", "S1_1.0", "S2_no_npl_vol_across_2016", "S3_no_roe"]
SOURCE = "https://www.bnm.md/ro/content/example-regime-page"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, fields: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build_ml_run(root: Path) -> Path:
    """Files below `root`: model, DRSB1 stand-ins, config/bnm/ml_cases.yaml and data/bnm/ml_explore with run.json hashes that match."""
    (root / "data/ml/T7_final").mkdir(parents=True)
    (root / "bnm_data").mkdir()
    (root / "config/bnm").mkdir(parents=True)
    run = root / "data/bnm/ml_explore"
    run.mkdir(parents=True)
    (root / "data/ml/T7_final/model.joblib").write_bytes(b"model-bytes")
    (root / "bnm_data/drsb1.xlsx").write_bytes(b"drsb1-bytes")
    (root / "config/bnm/ml_cases.yaml").write_text(yaml.safe_dump({"cases": [
        {"id": "a_regime", "bank": "bank_a", "regime": "early_intervention", "start": "2016-10-20", "end": "2017-12-31", "source_url": SOURCE}]}), encoding="utf-8")
    (root / "config/bnm/banks.yaml").write_text(yaml.safe_dump({"banks": [{"id": "bank_a"}, {"id": "bank_b"}, {"id": "bank_c"}]}), encoding="utf-8")

    def feats(missing=()):
        return {f: ("" if f in missing else "0.123456789") for f in FEATURES}
    scores = []
    for bank, base in (("bank_a", 0.30), ("bank_b", 0.05)):
        for period, rank in (("2016-06-30", 1 if bank == "bank_a" else 2), ("2016-12-31", 1 if bank == "bank_a" else 2)):
            scores.append({"bank": bank, "period": period, "n_banks": 2, **feats(missing=("sovereign_hhi:raw",) + (("roe_annualised:vol",) if period == "2016-06-30" else ())),
                           "score": base + (0.01 if period == "2016-12-31" else 0), "rank": rank, "above_threshold": str(base > 0.1727),
                           "under_regime": "a_regime" if bank == "bank_a" and period == "2016-12-31" else ""})
    sens = []
    for s in scores:
        for i, v in enumerate(VARIANTS):
            sc = float(s["score"]) + (0.2 if v == "S3_no_roe" and s["bank"] == "bank_a" else -0.01 * (i + 1) if s["bank"] == "bank_b" else 0.0)
            sens.append({"variant": v, "bank": s["bank"], "period": s["period"], "score_primary": s["score"], "score_variant": repr(sc),
                         "score_change": repr(sc - float(s["score"])), "above_primary": s["above_threshold"], "above_variant": str(sc >= 0.1727)})
    cases = [
        {"case_id": "a_regime", "bank": "bank_a", "regime": "early_intervention", "regime_start": "2016-10-20", "regime_end": "2017-12-31",
         "period": "2016-06-30", "phase": "pre_start", "marker": "initial", "n_banks": 2, "score": "0.3", "rank": 1, "above_threshold": "True",
         "comparison_n": 1, "comparison_median": "", "score_minus_comparison_median": "", "comparison_note": "no comparison group",
         "label": "not labelled", "label_reason": "fewer than 2 pre-start rows", "pre_start_rows": 1},
        {"case_id": "a_regime", "bank": "bank_a", "regime": "early_intervention", "regime_start": "2016-10-20", "regime_end": "2017-12-31",
         "period": "2016-12-31", "phase": "in_regime", "marker": "initial", "n_banks": 2, "score": "0.31", "rank": 1, "above_threshold": "True",
         "comparison_n": 3, "comparison_median": "0.05", "score_minus_comparison_median": "0.26", "comparison_note": "",
         "label": "not labelled", "label_reason": "fewer than 2 pre-start rows", "pre_start_rows": 1}]
    _write(run / "scores.csv", SCORE_FIELDS, scores)
    _write(run / "sensitivity.csv", SENS_FIELDS, sens)
    _write(run / "cases.csv", CASE_FIELDS, cases)
    meta = {"model": {"dir": "data/ml/T7_final", "sha256": _sha(root / "data/ml/T7_final/model.joblib"), "name": "thesis-T7-final-xgb", "features": FEATURES},
            "threshold": {"value": 0.17282040417194366, "nominal": 0.17282}, "drsb1": {"file": "bnm_data/drsb1.xlsx", "sha256": _sha(root / "bnm_data/drsb1.xlsx")},
            "cases_sha256": _sha(root / "config/bnm/ml_cases.yaml"), "git_head": "f" * 40, "semiannual_rows": len(scores),
            "sensitivities": {v: {} for v in VARIANTS}}
    (run / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    return root
