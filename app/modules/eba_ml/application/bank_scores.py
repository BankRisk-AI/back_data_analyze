"""Read-only per-bank view of the stored ML predictions (champion and evaluation models): scores, ranks, alerts, top-5 contributions."""
from __future__ import annotations

import calendar
from datetime import date

from app.core.config import get_schema
from app.core.exceptions import NotFoundError
from app.core.panel_reader import load_panel
from app.core.read_session import read_session

ROLES = ("champion", "evaluation model")
SELECT_MODELS = """SELECT model_id,name,algorithm,status,model_card FROM ml_model
                   WHERE status='champion' OR (model_card->>'role'='evaluation model' AND status<>'archived')
                   ORDER BY (status='champion') DESC, model_id"""
# rank of every prediction of one model/setting within its period (ties share the best rank); the bank filter comes after the window
RANKED = """SELECT bank_id,period_end,probability,alert,shap,
                   rank() OVER (PARTITION BY period_end ORDER BY probability DESC) AS rk,
                   count(*) OVER (PARTITION BY period_end) AS n
            FROM ml_prediction WHERE model_id=%s AND threshold_setting=%s"""


def month_bounds(period: str) -> tuple[date, date]:
    year, month = int(period[:4]), int(period[5:7])
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def _resolve_period(cur, period: str) -> date:
    """The stored period_end that falls in the requested month (any scorable model, any bank), else the month's last day."""
    first, last = month_bounds(period)
    cur.execute("SELECT max(period_end) FROM ml_prediction WHERE period_end BETWEEN %s AND %s", (first, last))
    return cur.fetchone()[0] or last


def role_of(status: str, card: dict) -> str:
    return "champion" if status == "champion" else (card or {}).get("role", "evaluation model")


def default_setting(cur, model_id: int, card: dict) -> str | None:
    """The card's default alert mode, else the first stored setting that is not an R0 breach."""
    mode = (card or {}).get("default_alert_mode")
    if mode:
        return mode
    cur.execute("SELECT DISTINCT threshold_setting FROM ml_prediction WHERE model_id=%s AND threshold_setting<>'r0_breach' ORDER BY 1", (model_id,))
    row = cur.fetchone()
    return row[0] if row else None


def percentile(rank: int, n: int) -> float:
    return 100.0 if n <= 1 else 100.0 * (n - rank) / (n - 1)


def _subset_metrics(card: dict) -> dict:
    m = (card or {}).get("test_metrics") or {}
    keys = ("roc_auc", "pr_auc", "recall_top10", "precision_top10", "base_rate", "ci_bank", "n_events")
    return {k: m.get(k) for k in keys}


def _alert_entry(setting: str, alert: bool, card: dict) -> dict:
    card = card or {}
    entry = {"setting": setting, "alert": bool(alert), "threshold": None, "top_share": None, "note": None}
    if setting == card.get("operating_point_name") and card.get("operating_point") is not None:
        entry["threshold"] = float(card["operating_point"])
        recall = (card.get("operating_point_test") or {}).get("recall")
        entry["note"] = "chosen on validation" + (f"; test recall {recall:.2f}" if recall is not None else "")
    elif setting == "top_10pct_per_period" or setting == card.get("default_alert_mode"):
        share = card.get("top_alert_share", 0.10)
        entry["top_share"] = float(share)
        entry["note"] = f"the top {share:.0%} of the scored banks in the period"
    elif setting == "operating_point_f2" and card.get("operating_point") is not None:
        entry["threshold"] = float(card["operating_point"])
    elif setting == "r0_breach":
        entry["note"] = "the bank breaches a regulatory minimum (rule R0); flagged by the rule engine, not ranked"
    return entry


def contributions(shap) -> list[dict]:
    out = []
    for item in shap or []:
        if not isinstance(item, dict) or "feature" not in item or "shap" not in item:
            continue
        name = item["feature"]
        missing = name.endswith(":missing")
        base = (name[: -len(":missing")] if missing else name).split(":", 1)[0]
        out.append({"feature": name, "base_indicator": base, "is_missing_indicator": missing,
                    "value": item.get("value"), "contribution": float(item["shap"])})
    return out


def _bank_exists(cur, bank_id: int) -> None:
    cur.execute("SELECT 1 FROM bank WHERE bank_id=%s", (bank_id,))
    if not cur.fetchone():
        raise NotFoundError(f"bank {bank_id} does not exist")


def _default_period(cur, bank_id: int) -> date | None:
    """Latest period in which this bank has a score from a champion/evaluation model; else the latest scored period of any bank."""
    scorable = "model_id IN (SELECT model_id FROM ml_model WHERE status='champion' OR model_card->>'role'='evaluation model')"
    cur.execute(f"SELECT max(period_end) FROM ml_prediction WHERE bank_id=%s AND {scorable}", (bank_id,))
    value = cur.fetchone()[0]
    if value is None:
        cur.execute(f"SELECT max(period_end) FROM ml_prediction WHERE {scorable}")
        value = cur.fetchone()[0]
    return value


def _no_score_reason(cur, bank_id: int, period_end: date) -> dict:
    rows = [r for r in load_panel(cur).rows if r["bank_id"] == bank_id]
    if any(r["is_specialist"] for r in rows):
        return {"code": "specialist_institution", "message": "specialist institution: outside the scored population of the T-7 models"}
    if period_end.month not in (6, 12):
        return {"code": "not_a_scoring_period", "message": "the models score June and December reporting dates only"}
    if any((r["period"].year, r["period"].month) == (period_end.year, period_end.month) for r in rows):
        return {"code": "missing_features", "message": "none of the model features is available for this bank and period"}
    return {"code": "no_panel_row", "message": "the bank has no panel row for this period"}


def bank_scores(bank_id: int, period: str | None) -> dict:
    with read_session(get_schema()) as (_, cur):
        _bank_exists(cur, bank_id)
        period_end = _resolve_period(cur, period) if period else _default_period(cur, bank_id)
        if period_end is None:
            raise NotFoundError("no model has stored predictions")
        cur.execute(SELECT_MODELS)
        models = []
        for model_id, name, algorithm, status, card in cur.fetchall():
            card = card or {}
            entry = {"model_id": model_id, "name": name, "algorithm": algorithm, "status": status, "role": role_of(status, card),
                     "design": card.get("design"), "test_metrics": _subset_metrics(card),
                     "score": None, "rank": None, "n_scored": None, "percentile": None, "alerts": [], "contributions": []}
            setting = default_setting(cur, model_id, card)
            if setting:
                cur.execute(f"SELECT * FROM ({RANKED}) s WHERE bank_id=%s AND period_end=%s", (model_id, setting, bank_id, period_end))
                row = cur.fetchone()
                if row:
                    _, _, probability, _, shap, rank, n = row
                    entry.update(score=probability, rank=rank, n_scored=n, percentile=percentile(rank, n), contributions=contributions(shap))
                    cur.execute("SELECT threshold_setting,alert FROM ml_prediction WHERE model_id=%s AND bank_id=%s AND period_end=%s "
                                "ORDER BY (threshold_setting=%s) DESC, threshold_setting", (model_id, bank_id, period_end, setting))
                    entry["alerts"] = [_alert_entry(s, a, card) for s, a in cur.fetchall()]
            models.append(entry)
        reason = None if any(m["score"] is not None for m in models) else _no_score_reason(cur, bank_id, period_end)
        return {"bank_id": bank_id, "period_end": period_end, "models": models, "no_score_reason": reason}


def bank_history(bank_id: int, model_id: int | None) -> dict:
    with read_session(get_schema()) as (_, cur):
        _bank_exists(cur, bank_id)
        if model_id is None:
            cur.execute("SELECT model_id,name,algorithm,status,model_card FROM ml_model WHERE status='champion' ORDER BY model_id LIMIT 1")
        else:
            cur.execute("SELECT model_id,name,algorithm,status,model_card FROM ml_model WHERE model_id=%s", (model_id,))
        found = cur.fetchone()
        if not found:
            raise NotFoundError("model not found" if model_id is not None else "there is no champion model")
        model_id, name, algorithm, status, card = found
        card = card or {}
        periods = []
        setting = default_setting(cur, model_id, card)
        if setting:
            cur.execute(f"SELECT period_end,probability,rk,n FROM ({RANKED}) s WHERE bank_id=%s ORDER BY period_end", (model_id, setting, bank_id))
            ranked = cur.fetchall()
            cur.execute("SELECT period_end,threshold_setting,alert FROM ml_prediction WHERE model_id=%s AND bank_id=%s "
                        "ORDER BY period_end, (threshold_setting=%s) DESC, threshold_setting", (model_id, bank_id, setting))
            alerts: dict = {}
            for period_end, s, a in cur.fetchall():
                alerts.setdefault(period_end, []).append({"setting": s, "alert": bool(a)})
            periods = [{"period_end": p, "score": prob, "rank": rk, "n_scored": n, "percentile": percentile(rk, n), "alerts": alerts.get(p, [])}
                       for p, prob, rk, n in ranked]
        return {"bank_id": bank_id, "model": {"model_id": model_id, "name": name, "algorithm": algorithm, "status": status,
                                              "role": role_of(status, card)}, "periods": periods}
