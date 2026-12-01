"""Queries of the BNM view. Everything is read from the recorded H4 run and the eba_bnm panel; nothing is recomputed."""
from __future__ import annotations

import json
from datetime import date
from typing import Any

from app.core.exceptions import NotFoundError
from app.modules.bnm_view.domain.model import (
    H4_RECORD,
    NOTES,
    PROFILES,
    BnmNoData,
    BnmUnavailable,
    bank_status,
    check_period,
    check_profile,
    regime_of,
)
from app.modules.bnm_view.infrastructure.files import H4Files
from app.modules.bnm_view.infrastructure.panel_source import (
    PanelSource,
    bnm_database_url,
)

LCR_INDICATORS = ("lcr_old", "lcr_reg329")


def _number(text: str) -> float | None:
    return float(text) if text not in ("", None) else None


def _withdrawal(bank: dict) -> dict:
    """The recorded licence withdrawal of config/bnm/banks.yaml: year, optional full date (ISO), note, source."""
    record = bank["licence_withdrawal"]
    raw = record.get("date")
    if raw in (None, ""):
        day = None
    else:
        try:
            day = raw if isinstance(raw, date) else date.fromisoformat(str(raw))
        except ValueError as exc:
            raise BnmUnavailable(f"config/bnm/banks.yaml: licence_withdrawal.date of {bank['id']} is not an ISO date: {raw!r}") from exc
        if day.year != record["year"]:
            raise BnmUnavailable(f"config/bnm/banks.yaml: licence_withdrawal of {bank['id']}: date {day} does not match year {record['year']}")
    return {"year": record["year"], "date": day.isoformat() if day else None, "note": record["note"], "source_url": record["source_url"]}


def regulatory_levels(profile: dict) -> list[dict]:
    """Minimum levels (rules `below`) and the conservation-buffer band (rules `band`) of a profile file, as the profile states them."""
    rules = [r for r in profile["rules"] if r.get("type") == "level"]
    minimum_of = {r["feature"]: float(r["threshold"]) for r in rules if r.get("condition") == "below"}
    levels = []
    for rule in rules:
        if rule.get("condition") == "below":
            kind, level, band_from = "minimum", float(rule["threshold"]), None
        elif rule.get("condition") == "band" and "above" in (rule.get("bands") or {}).get("green", {}):
            kind, level, band_from = "buffer_band", float(rule["bands"]["green"]["above"]), minimum_of.get(rule["feature"])
        else:
            continue
        levels.append({"rule_id": rule["id"], "indicator": rule["feature"], "kind": kind, "level": level, "band_from": band_from,
                       "source": rule["source"], "status": rule.get("status")})
    return levels


class BnmView:
    def __init__(self, files: H4Files, panel: PanelSource) -> None:
        self.files, self.panel = files, panel

    # ---- shared -------------------------------------------------------------------------------------------------
    def source(self) -> dict[str, Any]:
        manifest, run = self.files.sources, self.files.run_summary
        primary = next(f for f in manifest["files"] if f["role"] == "primary")
        return {"name": "BNM DRSB1", "report": manifest["source"]["report"], "url": manifest["source"]["url"],
                "export": manifest["source"]["export"], "download_date": manifest["source"]["download_date"],
                "file": primary["path"], "sha256": primary["sha256"], "h4_run_baseline_commit": run.get("baseline_commit", "unknown")}

    def run(self) -> dict[str, Any]:
        """Which run this response shows: the H4 record or a current (operational) run, with its date and source sha256."""
        summary = self.files.run_summary
        primary = next(f["path"] for f in self.files.sources["files"] if f["role"] == "primary")
        sha = (summary.get("sha256") or {}).get("sources", {}).get(primary) or next(
            f["sha256"] for f in self.files.sources["files"] if f["role"] == "primary")
        if self.files.is_record:
            kind, label, run_date = H4_RECORD["kind"], H4_RECORD["label"], H4_RECORD["run_date"]
        else:
            kind, label, run_date = "current", "current run (operational, not the thesis record)", summary.get("run_date")
        return {"kind": kind, "label": label, "directory": str(self.files.run_dir), "run_date": run_date,
                "source_sha256": sha, "head_commit": summary.get("head_commit")}

    def _last_quarter(self) -> str:
        return max(str(b["last_quarter"]) for b in self.files.registry["banks"])

    def _bank_ref(self, bank: dict) -> dict:
        return {"id": bank["id"], "name": bank["name_in_file"], "status": bank_status(bank, self._last_quarter())}

    def _bank(self, bank_id: str) -> dict:
        for bank in self.files.registry["banks"]:
            if bank["id"] == bank_id:
                return bank
        raise NotFoundError(f"unknown BNM bank {bank_id!r}")

    def _names(self) -> dict[str, dict]:
        return {b["id"]: b for b in self.files.registry["banks"]}

    def _profile_info(self, key: str) -> dict[str, str]:
        kind = PROFILES[key]
        return {"key": kind.key, "label": kind.label, "regulatory": kind.regulatory}

    def _rule_index(self, key: str, regime: str) -> tuple[str, dict[str, dict]]:
        profile = self.files.profile_file(key, regime)
        return f"{profile['profile']} v{profile['version']}", {r["id"]: r for r in profile["rules"]}

    def _status_cell(self, key: str, row: dict | None) -> dict | None:
        if row is None:
            return None
        return {"status": row["status"], "reason": row["reason"], "r0_alert": row["R0"] == "1", "r1_alert": row["R1"] == "1"}

    def _wrap(self, body: dict) -> dict:
        return {**body, "run": self.run(), "source": self.source(), "notes": list(NOTES)}

    # ---- /banks -------------------------------------------------------------------------------------------------
    def banks(self) -> dict:
        registry = self.files.registry
        last = self._last_quarter()
        banks = []
        for b in registry["banks"]:
            status = bank_status(b, last)
            withdrawal = b.get("licence_withdrawal") if status == "failed" else None
            banks.append({"id": b["id"], "name": b["name_in_file"], "status": status,
                          "first_quarter": str(b["first_quarter"]), "last_quarter": str(b["last_quarter"]),
                          "last_reported_quarter": str(b["last_quarter"]) if status != "active" else None,
                          "licence_withdrawal": _withdrawal(b) if withdrawal else None,
                          "historical_names": list(b.get("historical_names") or [])})
        benchmark = {"name": registry["benchmark"]["name_in_file"], "role": registry["benchmark"]["role"]}
        return self._wrap({"banks": banks, "benchmark": benchmark})

    # ---- /periods -----------------------------------------------------------------------------------------------
    def periods(self) -> dict:
        """The quarters present in the run (regulatory profile status table), newest first."""
        quarters = sorted({r["quarter"] for r in self.files.status_rows("legal")}, reverse=True)
        return self._wrap({"periods": [{"period": q, "regime": regime_of(q)} for q in quarters]})

    # ---- /status ------------------------------------------------------------------------------------------------
    def status(self, profile: str, period: str | None) -> dict:
        kind = check_profile(profile)
        rows = self.files.status_rows(kind.key)
        period = check_period(period) if period else max(r["quarter"] for r in rows)
        names = self._names()
        selected = [r for r in rows if r["quarter"] == period]
        if not selected:
            raise BnmNoData(f"no BNM status for {period}")
        regime = regime_of(period)
        profile_name, _ = self._rule_index(kind.key, regime)
        banks = [{"id": r["bank"], "name": names[r["bank"]]["name_in_file"], "status": r["status"], "reason": r["reason"],
                  "r0_alert": r["R0"] == "1", "r1_alert": r["R1"] == "1",
                  "triggered_rules": [x for x in r["triggered_rules"].split(";") if x]} for r in selected]
        counts: dict[str, int] = {}
        for b in banks:
            counts[b["status"]] = counts.get(b["status"], 0) + 1
        return self._wrap({"profile": {**self._profile_info(kind.key), "name": profile_name}, "period": period,
                           "regime": regime, "counts": counts, "banks": sorted(banks, key=lambda b: b["id"])})

    # ---- panel values -------------------------------------------------------------------------------------------
    def _panel_rows(self, bank: dict) -> dict[str, dict]:
        return {r["period"]: r for r in self.panel.rows_by_lei().get(bank["lei"], [])}

    def _lcr(self, bank_id: str) -> dict[str, dict]:
        out = {}
        for row in self.files.descriptive_rows:
            if row["bank"] == bank_id and row["indicator"] in LCR_INDICATORS:
                out[row["period"]] = {"value": _number(row["value"]), "limit": _number(row["limit"]), "breach": row["breach"] or None,
                                      "definition": "BNM regulation 329/2024" if row["indicator"] == "lcr_reg329" else "previous definition"}
        return out

    @staticmethod
    def _indicators(panel_row: dict | None, lcr: dict | None) -> dict:
        row = panel_row or {}
        return {"total_capital_ratio": row.get("total_capital_ratio"), "tier1_ratio": row.get("tier1_ratio"),
                "cet1_ratio": row.get("cet1_ratio"), "npl_ratio": row.get("npl_ratio"), "leverage_ratio": row.get("leverage_ratio"),
                "lcr": lcr["value"] if lcr else None, "lcr_definition": lcr["definition"] if lcr else None}

    # ---- /banks/{id}/series -------------------------------------------------------------------------------------
    def series(self, bank_id: str) -> dict:
        bank = self._bank(bank_id)
        panel = self._panel_rows(bank)
        lcr = self._lcr(bank_id)
        by_profile = {key: {r["quarter"]: r for r in self.files.status_rows(key) if r["bank"] == bank_id} for key in PROFILES}
        periods = sorted(set(panel) | set(by_profile["legal"]))
        minima: dict[str, tuple[str, list[dict]]] = {}                         # regime -> (profile name, levels): read once per regime
        for regime in {regime_of(p) for p in periods}:
            profile = self.files.profile_file("legal", regime)
            minima[regime] = (f"{profile['profile']} v{profile['version']}", regulatory_levels(profile))
        points = [{"period": p, "regime": regime_of(p), "indicators": self._indicators(panel.get(p), lcr.get(p)),
                   "minima_profile": minima[regime_of(p)][0], "minima": minima[regime_of(p)][1],
                   "status": {key: self._status_cell(key, by_profile[key].get(p)) for key in PROFILES}} for p in periods]
        return self._wrap({"bank": self._bank_ref(bank),
                           "profiles": [self._profile_info(k) for k in PROFILES], "series": points})

    # ---- /banks/{id}/quarters/{period} --------------------------------------------------------------------------
    def quarter(self, bank_id: str, period: str) -> dict:
        bank = self._bank(bank_id)
        period = check_period(period)
        panel = self._panel_rows(bank).get(period)
        status_rows = {key: next((r for r in self.files.status_rows(key) if r["bank"] == bank_id and r["quarter"] == period), None)
                       for key in PROFILES}
        if panel is None and status_rows["legal"] is None:
            raise BnmNoData(f"{bank_id} has no BNM data for {period}")
        regime = regime_of(period)
        profiles = {}
        for key in PROFILES:
            row = status_rows[key]
            name, rules = self._rule_index(key, regime)
            detail = []
            for d in self.files.detail_rows(key):
                if d["bank"] == bank_id and d["quarter"] == period and d["rule_id"]:
                    rule = rules.get(d["rule_id"], {})
                    detail.append({"rule_id": d["rule_id"], "family": d["family"] or None, "severity": _number(d["severity"]),
                                   "value": _number(d["input_value"]), "threshold": json.loads(d["threshold"]) if d["threshold"] else None,
                                   "threshold_source": rule.get("source"), "threshold_status": rule.get("status")})
            profiles[key] = {**self._profile_info(key), "name": name, **(self._status_cell(key, row) or {"status": None}),
                             "rules": detail}
        checks = [{"group": r["group"], "indicator": r["indicator"], "source_row": int(r["excel_row"]), "value": _number(r["value"]),
                   "limit": _number(r["limit"]), "limit_kind": r["limit_kind"], "threshold_text": r["threshold_text"] or None,
                   "breach": {"True": True, "False": False}.get(r["breach"]), "counted": r["counted"] == "True",
                   "note": r["note"] or None, "limit_source": r["source"]}
                  for r in self.files.descriptive_rows if r["bank"] == bank_id and r["period"] == period]
        return self._wrap({"bank": self._bank_ref(bank),
                           "period": period, "regime": regime,
                           "indicators": self._indicators(panel, self._lcr(bank_id).get(period)),
                           "profiles": profiles, "descriptive_checks": checks})


def build_view() -> BnmView:
    """The view over the real files and BNM_DATABASE_URL; BnmUnavailable (503) when the database is not configured."""
    return BnmView(H4Files(), PanelSource(bnm_database_url()))
