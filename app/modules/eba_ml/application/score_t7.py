"""score_panel for a T-7 final champion: the 7 point-in-time features are built from the active panel."""
from __future__ import annotations

import json

import numpy as np

from app.core.panel_reader import load_panel, npl_series_break
from app.modules.eba_ml.domain.t7_features import build_features, feature_matrix

TOP_SHARE = "top_10pct_per_period"


def _shap_top(explainer, x: np.ndarray, names: list[str]) -> list[list[dict]]:
    """Five largest |SHAP| features per row: name, value (None if missing), signed SHAP."""
    values = explainer(x).values
    values = values[:, :, 1] if values.ndim == 3 else values
    out = []
    for row, shap_row in zip(x, values):
        order = np.argsort(-np.abs(shap_row))[:5]
        out.append([{"feature": names[j], "value": float(row[j]) if np.isfinite(row[j]) else None,
                     "shap": float(shap_row[j])} for j in order])
    return out


def score_t7(cur, model_id: int, card: dict, fitted, progress, upsert_sql: str, share: float) -> dict:
    """Replace the model's predictions: every non-specialist June/December row with at least one feature."""
    import math
    from itertools import groupby

    import shap as shap_lib
    names = card["features"]
    rows = [r for r in load_panel(cur).rows if not r["is_specialist"]]
    features = build_features(rows, npl_series_break())
    targets = [r for r in rows if r["period"].month in (6, 12)]
    keys = [(r["bank_id"], r["period"]) for r in targets]
    x = feature_matrix(features, keys, names)
    keep = np.flatnonzero(~np.isnan(x).all(axis=1))
    x = x[keep]
    targets = [targets[i] for i in keep]
    progress("scoring panel", 30)
    probability = fitted.predict_proba(x)[:, 1]
    shap_rows = _shap_top(shap_lib.TreeExplainer(fitted), x, names)
    threshold = float(card["operating_point"])
    operating = card["operating_point_name"]
    progress("storing predictions", 60)
    cur.execute("DELETE FROM ml_prediction WHERE model_id=%s", (model_id,))
    deleted = cur.rowcount
    cur.execute("INSERT INTO audit_log(action,entity,entity_id,detail) VALUES (%s,%s,%s,%s)",
                ("score_panel replace predictions", "ml_model", str(model_id), json.dumps({"deleted": deleted})))
    shap_by_key = {(r["bank_id"], r["period"]): s for r, s in zip(targets, shap_rows)}
    n_alerts = 0
    for r, p, s in zip(targets, probability, shap_rows):
        alert = bool(p >= threshold)
        n_alerts += alert
        cur.execute(upsert_sql, (model_id, r["dataset_version"], r["bank_id"], r["period"], operating,
                                 float(p), alert, json.dumps(s)))
    ordered = sorted(zip(targets, probability), key=lambda t: t[0]["period"])
    n_top = 0
    for _, group in groupby(ordered, key=lambda t: t[0]["period"]):
        members = sorted(group, key=lambda t: (-t[1], t[0]["bank_id"]))
        n_flag = max(1, math.ceil(share * len(members)))
        for i, (r, p) in enumerate(members):
            cur.execute(upsert_sql, (model_id, r["dataset_version"], r["bank_id"], r["period"], TOP_SHARE,
                                     float(p), i < n_flag, json.dumps(shap_by_key[(r["bank_id"], r["period"])])))
            n_top += i < n_flag
    summary = {"scored": len(targets), "operating_mode": operating, "operating_alerts": int(n_alerts), "operating_point": threshold,
               "top_10pct_alerts": int(n_top), "design": card.get("design")}
    cur.execute("INSERT INTO audit_log(action,entity,entity_id,detail) VALUES ('score_panel','ml_model',%s,%s)",
                (str(model_id), json.dumps(summary)))
    progress("panel scored", 99)
    return summary
