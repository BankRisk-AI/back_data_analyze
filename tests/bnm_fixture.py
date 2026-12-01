"""A tiny recorded H4 run (files) for the BNM view tests: two banks, three quarters, two profiles."""
import csv
import json
import shutil
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
LEI_A, LEI_F = "BNMMD000000000000001", "BNMMD000000000000002"
STATUS_HEADER = ["bank", "quarter", "regime", "status", "reason", "score", "cet1_ratio", "tier1_ratio", "total_capital_ratio",
                 "leverage_ratio", "R0", "R1", "R1_sensitivity_margin", "triggered_rules"]
DETAIL_HEADER = ["bank", "quarter", "status", "reason", "rule_id", "input_value", "threshold", "severity", "family"]
DESC_HEADER = ["bank", "period", "group", "concept", "indicator", "excel_row", "raw_value", "value", "limit", "limit_kind",
               "threshold_text", "breach", "counted", "flag", "note", "source"]


def _write(path: Path, header: list[str], rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def build_run(root: Path, run_dir: str = "data/bnm/H4_run", run_date: str | None = None) -> Path:
    """Write config/bnm, config/profiles and a run directory (default the H4 record) below `root`; returns root."""
    (root / "config/bnm").mkdir(parents=True)
    (root / "config/bnm/banks.yaml").write_text(yaml.safe_dump({"jurisdiction": "bnm", "banks": [
        {"id": "bank_a", "lei": LEI_A, "name_in_file": "Bank A S.A.", "first_quarter": "2018Q2", "last_quarter": "2018Q3", "historical_names": []},
        {"id": "failed", "lei": LEI_F, "name_in_file": "Failed Bank S.A.", "first_quarter": "2015Q1", "last_quarter": "2015Q1",
         "licence_withdrawal": {"year": 2015, "date": "2015-10-16", "note": "licence withdrawn by the NBM Executive Board (2014 fraud)",
                               "source_url": "https://www.bnm.md/en/print/content/withdrawal-licences-banca-de-economii-sa-bc-banca-sociala-sa-and-bc-unibank-sa-and"},
         "historical_names": []},
        {"id": "gone", "lei": "BNMMD000000000000003", "name_in_file": "Gone Bank S.A.", "first_quarter": "2015Q1", "last_quarter": "2016Q4", "historical_names": []}],
        "benchmark": {"name_in_file": "total pe sectorul bancar", "role": "sector_total"}}, allow_unicode=True), encoding="utf-8")
    (root / "config/bnm/sources.yaml").write_text(yaml.safe_dump({
        "source": {"report": "DRSB1", "url": "https://bnm.md/bdi/pages/reports/drsb/DRSB1.xhtml", "download_date": "2026-11-30",
                   "export": {"presentation": "in dinamica", "frequency": "quarterly", "period": "2015-2025", "format": "XLSX"}},
        "files": [{"path": "bnm_data/drsb1.xlsx", "role": "primary", "sha256": "ab" * 32}]}), encoding="utf-8")
    run = root / run_dir
    run.mkdir(parents=True)
    summary = {"baseline_commit": "fd840f2f4ca44edfbd2685ae1584609a08f2b323", "sha256": {"sources": {"bnm_data/drsb1.xlsx": "cd" * 32}}}
    if run_date:
        summary["run_date"] = run_date
    (run / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    legal = [["bank_a", "2018Q2", "old", "green", "no_material_family_trigger", "0.0", "0.2", "0.2", "0.25", "", "0", "0", "0", ""],
             ["bank_a", "2018Q3", "basel3", "amber", "family_score:capital", "2.0", "0.07", "0.07", "0.12", "", "0", "0", "1", "cet1_conservation_buffer_band"],
             ["failed", "2015Q1", "old", "red", "regulatory_breach:total_capital_regulatory_min", "3.0", "0.0177", "0.0177", "0.0266", "", "1", "1", "1",
              "total_capital_regulatory_min"]]
    _write(run / "status_by_bank_quarter.csv", STATUS_HEADER, legal)
    _write(run / "non_green_details.csv", DETAIL_HEADER, [
        ["bank_a", "2018Q3", "amber", "family_score:capital", "cet1_conservation_buffer_band", "0.07", json.dumps({"green": {"above": 0.08}, "red": {"below": 0.08}}), "2", "capital"],
        ["failed", "2015Q1", "red", "regulatory_breach:total_capital_regulatory_min", "total_capital_regulatory_min", "0.0266", "0.16", "3", "capital"]])
    sens = [row[:] for row in legal]
    sens[0][3], sens[0][4] = "amber", "family_score:asset_quality"
    _write(run / "sensitivity_npl_eba/status_by_bank_quarter.csv", STATUS_HEADER, sens)
    _write(run / "sensitivity_npl_eba/non_green_details.csv", DETAIL_HEADER, [
        ["bank_a", "2018Q2", "amber", "family_score:asset_quality", "npl_high", "0.09", "0.05", "1", "asset_quality"]])
    _write(run / "descriptive_checks.csv", DESC_HEADER, [
        ["bank_a", "2018Q3", "top_ten", "top_ten", "top_ten_old", "56", "35.0", "0.35", "0.3", "max", "(≤30)", "True", "True", "", "", "label (<= 30)"],
        ["bank_a", "2018Q3", "large_exposure", "large_exposure", "large_exposure_own_funds", "59", "10.0", "0.1", "0.15", "max", "(≤15%)", "False", "True", "", "", "label (<= 15%)"],
        ["bank_a", "2018Q3", "lcr", "lcr", "lcr_old", "97", "250.0", "2.5", "", "min", "", "", "True", "", "", "label has no threshold"]])
    for suffix in ("", "_npl_eba"):
        for regime in ("old", "basel3"):
            (root / "config/profiles").mkdir(parents=True, exist_ok=True)
            name = f"bnm_v1_{regime}{suffix}.yaml"
            shutil.copy(REPO / "config/profiles" / name, root / "config/profiles" / name)
    return root


class FakePanel:
    """Stands for PanelSource: rows by synthetic LEI."""

    def rows_by_lei(self):
        base = {"leverage_ratio": None}
        return {LEI_A: [{"period": "2018Q2", "cet1_ratio": 0.2, "tier1_ratio": 0.2, "total_capital_ratio": 0.25, "npl_ratio": 0.05, **base},
                        {"period": "2018Q3", "cet1_ratio": 0.07, "tier1_ratio": 0.07, "total_capital_ratio": 0.12, "npl_ratio": 0.09, **base}],
                LEI_F: [{"period": "2015Q1", "cet1_ratio": 0.0177, "tier1_ratio": 0.0177, "total_capital_ratio": 0.0266, "npl_ratio": 0.77, **base}]}
