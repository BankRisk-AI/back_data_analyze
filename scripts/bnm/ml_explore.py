"""BNM-ML-1: score the Moldovan banks with the frozen T-7 XGB model (exploratory, no performance metric).

    python -m scripts.bnm.ml_explore --scratch /scratch/bnm_storage [--out data/bnm/ml_explore]

Design and pre-specified reading: docs/design/bnm_ml.md (sections 1-5, amendments 4a and 5a). Read-only on the BNM database
(`eba_bnm`, a read-only session, guard `scripts/bnm/guard.py`) and on the DRSB1 export; the model `data/ml/T7_final/model.joblib` is
loaded after its sha256 check. Nothing is written to any database. The output folder is written once: an existing folder is refused.
`app/modules/eba_ml/domain/t7_features.py` is reused unchanged.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from app.modules.eba_ml.domain.t7_features import INDICATORS, build_features, feature_matrix, month_end  # noqa: E402

from scripts.bnm.drsb1 import read_primary, sha256_of  # noqa: E402

FEATURES = ["total_capital_ratio:rz", "npl_ratio:rank", "npl_ratio:vol", "roe_annualised:raw", "roe_annualised:vol",
            "sovereign_hhi:raw", "loan_growth_yoy:raw"]
SOVEREIGN_COL = FEATURES.index("sovereign_hhi:raw")
ROE_COLS = [FEATURES.index("roe_annualised:raw"), FEATURES.index("roe_annualised:vol")]
THRESHOLD_NOMINAL = 0.172820
THRESHOLD_FILE = "data/ml/current/T7/validation_threshold.json"
THRESHOLD_SOURCE = ("F2-optimal threshold (beta=2) on the pooled out-of-fold validation predictions 2016-2020 of the T-7 model "
                    "(card operating_point_validation_f2); the test rows play no part in it")
MODEL_DIR = "data/ml/T7_final"
DRSB1_FILE = "bnm_data/drsb1_all_banks_2015Q1_2025Q4.xlsx"
OUT_DEFAULT = "data/bnm/ml_explore"
NPL_BREAK_S2 = date(2016, 6, 30)       # S2: the 2016Q1 -> 2016Q2 level change treated as a definition break
TOP_N = 3                              # "top 3 of the period" (27% at 11 banks)
MIN_COMPARISON = 3                     # fewer other banks than this: "no comparison group"
VARIANTS = ["primary", "S1_median", "S1_p10", "S1_p90", "S1_1.0", "S2_no_npl_vol_across_2016", "S3_no_roe"]


class RunError(RuntimeError):
    """The run cannot start or its inputs do not match what the design fixed."""


# ---------------------------------------------------------------- pure functions (unit-tested)
def quarter_end(label: str) -> date:
    """'2015Q2' -> 2015-06-30."""
    year, quarter = int(label[:4]), int(label[5])
    return {1: date(year, 3, 31), 2: date(year, 6, 30), 3: date(year, 9, 30), 4: date(year, 12, 31)}[quarter]


def loan_growth_yoy(loans: dict, bank: str, period: date) -> float | None:
    """Loan balance over the same quarter of the previous year minus 1; no series break (BNM has no documented loans break)."""
    now, before = loans.get((bank, period)), loans.get((bank, month_end(period, -12)))
    if now is not None and before is not None and now > 0 and before > 0:
        return now / before - 1
    return None


def build_rows(panel_rows: list[dict], bank_ids: dict[int, str], roe: dict, loans: dict) -> list[dict]:
    """Adapter (docs/design/bnm_ml.md section 2): standard rows of the BNM panel with every key of INDICATORS.

    total_capital_ratio and npl_ratio come from the panel; roe_annualised is the DRSB1 ROE (proxy, row 3.2 / 100);
    loan_growth_yoy is computed from the loan balance without the EU 2020 series break; sovereign_hhi has no BNM source (None).
    """
    rows = []
    for source in panel_rows:
        bank = bank_ids[source["bank_id"]]
        period = source["period"]
        row: dict[str, Any] = {k: None for k in INDICATORS}
        row.update(bank_id=bank, period=period, is_specialist=False,
                   total_capital_ratio=source["total_capital_ratio"], npl_ratio=source["npl_ratio"],
                   roe_annualised=roe.get((bank, period)), loan_growth_yoy=loan_growth_yoy(loans, bank, period),
                   sovereign_hhi=None)
        rows.append(row)
    return rows


def semiannual_keys(rows: list[dict]) -> list[tuple[str, date]]:
    """(bank, period) of the June/December rows, in period then bank order."""
    return sorted(((r["bank_id"], r["period"]) for r in rows if r["period"].month in (6, 12)), key=lambda k: (k[1], k[0]))


def feature_table(rows: list[dict], npl_break: date = date.max):
    """(keys, X) with the unchanged EU feature builder; npl_break = date.max means no NPL break (BNM)."""
    features = build_features(rows, npl_break)
    keys = semiannual_keys(rows)
    return keys, feature_matrix(features, keys, FEATURES)


def ranks_in_period(keys: list, scores: np.ndarray) -> np.ndarray:
    """Rank of every row inside its period, 1 = highest score; ties share the best rank."""
    from scipy.stats import rankdata
    out = np.zeros(len(keys), dtype=int)
    for period in {k[1] for k in keys}:
        index = [i for i, k in enumerate(keys) if k[1] == period]
        out[index] = rankdata(-scores[index], method="min").astype(int)
    return out


def under_regime(cases: list[dict], bank: str, period: date) -> list[str]:
    """Ids of the cases whose regime covers the period end (start <= period <= end; end None = open)."""
    return [c["id"] for c in cases if c["bank"] == bank and c["start"] <= period and (c["end"] is None or period <= c["end"])]


def comparison_group(cases: list[dict], banks_in_period: list[str], period: date, bank: str) -> list[str]:
    """A2: the banks of the period not under any listed regime in that period, without the bank itself."""
    return [b for b in banks_in_period if b != bank and not any(under_regime(cases, b, period))]


def label_case(pre_rows: list[dict], threshold: float) -> tuple[str, str]:
    """Pre-specified label (docs/design/bnm_ml.md section 5 and 5a); descriptive, never a test.

    consistent: in at least one pre-start row the score is >= threshold or the rank is in the top 3 of the period;
    inconsistent: in every pre-start row the rank is in the lower half (rank > n/2) and the score is below the threshold;
    inconclusive: anything else. Fewer than 2 pre-start rows: never labelled.
    """
    if not pre_rows:
        return "descriptive only", "no pre-start row (the regime starts before the first semiannual row)"
    if len(pre_rows) < 2:
        return "not labelled", "fewer than 2 pre-start rows"
    if any(r["score"] >= threshold or r["rank"] <= TOP_N for r in pre_rows):
        return "consistent", "a pre-start row at or above the threshold or in the top 3 of its period"
    if all(r["rank"] > r["n_banks"] / 2 and r["score"] < threshold for r in pre_rows):
        return "inconsistent", "every pre-start row in the lower half of its period and below the threshold"
    return "inconclusive", "neither rule met"


def case_rows(cases: list[dict], scored: list[dict], threshold: float) -> list[dict]:
    """Per case: the rows before the start (labelled where allowed) and the rows while under the regime (descriptive)."""
    by_period: dict[date, list[dict]] = {}
    for row in scored:
        by_period.setdefault(row["period"], []).append(row)
    out = []
    for case in cases:
        own = sorted((r for r in scored if r["bank"] == case["bank"]), key=lambda r: r["period"])
        pre = [r for r in own if r["period"] < case["start"]]
        label, reason = label_case(pre, threshold)
        markers = sorted((v, k) for k, v in (case.get("markers") or {}).items())
        for r in own:
            if r["period"] < case["start"]:
                phase = "pre_start"
            elif case["end"] is None or r["period"] <= case["end"]:
                phase = "in_regime"
            else:
                continue
            group = comparison_group(cases, [x["bank"] for x in by_period[r["period"]]], r["period"], case["bank"])
            scores = [x["score"] for x in by_period[r["period"]] if x["bank"] in group]
            median = float(np.median(scores)) if len(group) >= MIN_COMPARISON else None
            marker = "initial"
            for when, name in markers:
                if when <= r["period"]:
                    marker = name
            out.append({"case_id": case["id"], "bank": case["bank"], "regime": case["regime"], "regime_start": case["start"].isoformat(),
                        "regime_end": case["end"].isoformat() if case["end"] else "", "period": r["period"].isoformat(), "phase": phase,
                        "marker": marker, "n_banks": r["n_banks"], "score": r["score"], "rank": r["rank"],
                        "above_threshold": r["score"] >= threshold, "comparison_n": len(group),
                        "comparison_median": median if median is not None else "",
                        "score_minus_comparison_median": (r["score"] - median) if median is not None else "",
                        "comparison_note": "" if median is not None else "no comparison group",
                        "label": label, "label_reason": reason, "pre_start_rows": len(pre)})
    return out


def sensitivity_summary(primary: np.ndarray, variant: np.ndarray, threshold: float) -> dict:
    """Rows whose alert status changes against the primary run and the largest absolute score change."""
    changed = (primary >= threshold) != (variant >= threshold)
    return {"rows_status_changed": int(changed.sum()), "rows_to_alert": int((~(primary >= threshold) & (variant >= threshold)).sum()),
            "rows_from_alert": int(((primary >= threshold) & ~(variant >= threshold)).sum()),
            "max_abs_score_change": float(np.max(np.abs(variant - primary)))}


def check_output_dir(out: str | Path) -> Path:
    """Write once: refuse an existing run folder, and any other protected path (frozen artefacts)."""
    from app.core import protected
    real = Path(out).expanduser().resolve()
    own = (protected.PROJECT_ROOT / "data" / "bnm" / "ml_explore").resolve()
    for p in protected.PROTECTED:
        p = p.resolve()
        if p != own and (real == p or p in real.parents):
            raise protected.ProtectedPathError(f"{out} is a protected, frozen thesis artefact and cannot be written")
    if real.exists():
        raise RunError(f"{out} already exists: the BNM-ML run is written once and never overwritten")
    return real


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (repr(v) if isinstance(v, float) else v) for k, v in r.items()})


# ---------------------------------------------------------------- inputs
def load_cases(path: Path = REPO / "config" / "bnm" / "ml_cases.yaml") -> list[dict]:
    cases = yaml.safe_load(path.read_text(encoding="utf-8"))["cases"]
    for c in cases:
        c["markers"] = c.get("markers") or {}
        for key in ("start", "end"):
            if c.get(key) is not None and not isinstance(c[key], date):
                c[key] = date.fromisoformat(str(c[key]))
        c["markers"] = {k: (v if isinstance(v, date) else date.fromisoformat(str(v))) for k, v in c["markers"].items()}
    return cases


def drsb1_series(path: Path, banks_by_name: dict[str, str]) -> tuple[dict, dict, str]:
    """({(bank, period): ROE fraction}, {(bank, period): loan balance mil. lei}, sha256) from the primary export; labels from config."""
    indicators = yaml.safe_load((REPO / "config/bnm/indicators.yaml").read_text(encoding="utf-8"))["panel"]
    wanted = {i["id"]: (i["label"], i["threshold"]) for i in indicators if i["id"] in ("roe_bnm", "loans_amount")}
    primary = read_primary(path)
    index = primary.key_index()
    roe_row, loan_row = index[wanted["roe_bnm"]], index[wanted["loans_amount"]]
    roe, loans = {}, {}
    for j, (quarter, bank_name) in enumerate(zip(primary.periods, primary.banks)):
        bank = banks_by_name.get(bank_name)
        if bank is None:                       # the sector total is a benchmark, never a bank
            continue
        period = quarter_end(quarter)
        roe_cell, loan_cell = roe_row.values[j], loan_row.values[j]
        roe[(bank, period)] = float(roe_cell) / 100 if isinstance(roe_cell, (int, float)) else None
        loans[(bank, period)] = float(loan_cell) if isinstance(loan_cell, (int, float)) else None
    return roe, loans, sha256_of(path)


def load_threshold(path: Path) -> tuple[float, str]:
    value = float(json.loads(path.read_text(encoding="utf-8"))["threshold"])
    if abs(value - THRESHOLD_NOMINAL) > 5e-7:
        raise RunError(f"threshold {value} in {path} is not {THRESHOLD_NOMINAL}")
    return value, sha256_of(path)


def git_state() -> dict:
    def run(*args):
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True).stdout.strip()
    return {"git_head": run("rev-parse", "HEAD"), "git_dirty_files": run("status", "--short").splitlines(),
            "script_sha256": sha256_of(Path(__file__)), "cases_sha256": sha256_of(REPO / "config/bnm/ml_cases.yaml")}


# ---------------------------------------------------------------- run
def run(scratch: str, out: str) -> int:
    from scripts.bnm.guard import select_bnm_database, verify_connection
    out_dir = check_output_dir(out)
    banks_cfg = yaml.safe_load((REPO / "config/bnm/banks.yaml").read_text(encoding="utf-8"))["banks"]
    banks_by_name = {b["name_in_file"]: b["id"] for b in banks_cfg}
    cases = load_cases()
    model_dir = REPO / MODEL_DIR
    card = json.loads((model_dir / "model_card.json").read_text(encoding="utf-8"))
    model_sha = sha256_of(model_dir / "model.joblib")
    if model_sha != card["model_sha256"] or card["features"] != FEATURES:
        raise RunError("model.joblib does not match its card (sha256 or feature list)")
    threshold, threshold_sha = load_threshold(REPO / THRESHOLD_FILE)
    primary_sha = yaml.safe_load((REPO / "config/bnm/sources.yaml").read_text(encoding="utf-8"))["files"][0]["sha256"]
    roe, loans, drsb1_sha = drsb1_series(REPO / DRSB1_FILE, banks_by_name)
    if drsb1_sha != primary_sha:
        raise RunError("the DRSB1 export differs from config/bnm/sources.yaml")

    select_bnm_database(scratch)
    from app.core.config import get_schema
    from app.core.database import connect
    from app.core.panel_reader import load_panel
    conn = connect(get_schema())
    conn.commit()
    conn.set_session(readonly=True)               # SELECT only; nothing is written in any database
    try:
        cur = conn.cursor()
        verify_connection(cur)
        panel = load_panel(cur)
        cur.execute("SELECT bank_id, name FROM bank")
        bank_ids = {bank_id: banks_by_name[name] for bank_id, name in cur.fetchall()}
    finally:
        conn.rollback()
        conn.close()

    rows = build_rows(panel.rows, bank_ids, roe, loans)
    # the computed loan growth must equal the one of eba_bnm wherever that exists (2020 is NULL there: EU break date)
    diffs = [abs(r["loan_growth_yoy"] - p["loan_growth_yoy"]) for r, p in zip(rows, panel.rows)
             if p["loan_growth_yoy"] is not None and r["loan_growth_yoy"] is not None]
    unmatched = sum(1 for r, p in zip(rows, panel.rows) if p["loan_growth_yoy"] is not None and r["loan_growth_yoy"] is None)
    if unmatched or (diffs and max(diffs) > 1e-12):
        raise RunError("loan growth of the adapter differs from eba_bnm")
    keys, X = feature_table(rows)
    _, X_s2 = feature_table(rows, NPL_BREAK_S2)

    import joblib
    model = joblib.load(model_dir / "model.joblib")
    import csv as _csv
    train = [r for r in _csv.DictReader(open(model_dir / "dataset.csv", encoding="utf-8")) if r["split"] == "train"]
    sov = np.array([float(r["sovereign_hhi:raw"]) for r in train if r["sovereign_hhi:raw"] != ""])
    sov_values = {"S1_median": float(np.median(sov)), "S1_p10": float(np.percentile(sov, 10)),
                  "S1_p90": float(np.percentile(sov, 90)), "S1_1.0": 1.0}
    matrices = {"primary": X, "S2_no_npl_vol_across_2016": X_s2}
    for name, value in sov_values.items():
        matrices[name] = X.copy()
        matrices[name][:, SOVEREIGN_COL] = value
    matrices["S3_no_roe"] = X.copy()
    matrices["S3_no_roe"][:, ROE_COLS] = np.nan
    scores = {name: model.predict_proba(matrices[name])[:, 1] for name in VARIANTS}

    primary = scores["primary"]
    rank = ranks_in_period(keys, primary)
    n_in_period = {p: sum(1 for k in keys if k[1] == p) for p in {k[1] for k in keys}}
    scored = []
    score_rows = []
    for i, (bank, period) in enumerate(keys):
        regimes = under_regime(cases, bank, period)
        scored.append({"bank": bank, "period": period, "score": float(primary[i]), "rank": int(rank[i]), "n_banks": n_in_period[period]})
        record = {"bank": bank, "period": period.isoformat(), "n_banks": n_in_period[period]}
        record.update({f: (None if math.isnan(X[i, j]) else float(X[i, j])) for j, f in enumerate(FEATURES)})
        record.update(score=float(primary[i]), rank=int(rank[i]), above_threshold=bool(primary[i] >= threshold),
                      under_regime=";".join(regimes))
        score_rows.append({k: ("" if v is None else v) for k, v in record.items()})
    case_table = case_rows(cases, scored, threshold)

    sens_rows, sens_summary = [], {}
    for name in VARIANTS[1:]:
        sens_summary[name] = sensitivity_summary(primary, scores[name], threshold)
        for i, (bank, period) in enumerate(keys):
            sens_rows.append({"variant": name, "bank": bank, "period": period.isoformat(), "score_primary": float(primary[i]),
                              "score_variant": float(scores[name][i]), "score_change": float(scores[name][i] - primary[i]),
                              "above_primary": bool(primary[i] >= threshold), "above_variant": bool(scores[name][i] >= threshold)})

    meta = {"design": "docs/design/bnm_ml.md (BNM-ML-0, amended before scoring: sections 4a and 5a)",
            "status": "experimental: EU model, not validated on Moldova; descriptive, no performance metric",
            "model": {"dir": MODEL_DIR, "sha256": model_sha, "name": card.get("model"), "features": FEATURES},
            "threshold": {"value": threshold, "nominal": THRESHOLD_NOMINAL, "source": THRESHOLD_SOURCE, "file": THRESHOLD_FILE, "file_sha256": threshold_sha},
            "drsb1": {"file": DRSB1_FILE, "sha256": drsb1_sha},
            "eba_bnm_panel_hash": panel.panel_hash, "panel_rows": len(panel.rows), "semiannual_rows": len(keys),
            "banks_per_period": {p.isoformat(): n for p, n in sorted(n_in_period.items())},
            "npl_break": None, "sovereign_hhi": "missing for every row (no BNM source)",
            "sovereign_sensitivity_values": sov_values,
            "sovereign_1.0_note": "assumption, not data: Moldovan banks assumed to hold almost only Moldovan government securities",
            "loan_growth_check_vs_eba_bnm": {"cells_compared": len(diffs), "max_abs_diff": max(diffs) if diffs else None},
            "sensitivities": sens_summary, **git_state(), "python": sys.version.split()[0]}

    tmp = Path(tempfile.mkdtemp(prefix="ml_explore_", dir=out_dir.parent if out_dir.parent.exists() else None))
    try:
        write_csv(tmp / "scores.csv", score_rows, ["bank", "period", "n_banks", *FEATURES, "score", "rank", "above_threshold", "under_regime"])
        write_csv(tmp / "sensitivity.csv", sens_rows, ["variant", "bank", "period", "score_primary", "score_variant", "score_change", "above_primary", "above_variant"])
        write_csv(tmp / "cases.csv", case_table, list(case_table[0]))
        (tmp / "run.json").write_text(json.dumps(meta, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
        os.rename(tmp, out_dir)                    # atomic, and fails if the folder appeared meanwhile
    except BaseException:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    print(f"BNM-ML-1 written once to {out}: {len(keys)} rows, {len(cases)} cases, variants {VARIANTS[1:]}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Score the BNM banks with the frozen T-7 model (exploratory)")
    p.add_argument("--scratch", required=True, help="scratch folder for the guard (no storage is written)")
    p.add_argument("--out", default=OUT_DEFAULT, help=f"run folder, written once (default {OUT_DEFAULT})")
    a = p.parse_args(argv)
    return run(a.scratch, a.out)


if __name__ == "__main__":
    raise SystemExit(main())
