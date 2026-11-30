"""Convert the BNM DRSB1 primary XLSX into the pseudo-EBA files the existing importer accepts (nothing under app/ changes).

    python -m scripts.bnm.convert_drsb1 --out /scratch/bnm_import

Writes tr_oth_BNM.csv (capital ratios), tr_cre_BNM.csv (loans and NPL balance), TR_Metadata_BNM.xlsx (bank names) and
conversion_report.json. The output directory must be outside the repository. Values: zeros outside an indicator's
validity window are omitted, zeros inside are kept and flagged, "X"/"**" are omitted, percent becomes a fraction.
"""
from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from scripts.bnm import drsb1

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / "config" / "bnm"
DEFAULT_SOURCE = REPO / "bnm_data" / "drsb1_all_banks_2015Q1_2025Q4.xlsx"
EDITION = "BNM"
NSA = "MD"
ROUNDING_SLACK_PP = 1e-4     # the source ratio is rounded to 2 decimals (error <= 0.005 pp) and amounts to 6 decimals
OTH_HEADER = ["LEI_Code", "NSA", "Period", "Item", "Label", "ASSETS_FV", "ASSETS_Stages", "Exposure",
              "Financial_instruments", "Amount", "Fin_end_year", "n_quarters", "Footnote", "Row", "Column", "Sheet"]
CRE_HEADER = ["LEI_Code", "NSA", "Period", "Item", "Label", "Portfolio", "Country", "Country_rank", "Exposure",
              "Status", "Perf_Status", "NACE_codes", "Amount", "Footnote", "Row", "Column", "Sheet"]


class ConversionError(ValueError):
    """The source does not match the configuration; nothing is written."""


def load_yaml(name: str, directory: Path = CONFIG) -> dict:
    return yaml.safe_load((directory / name).read_text(encoding="utf-8"))


def verify_source(path: Path, sources: dict) -> str:
    """sha256 of the primary file must equal the tracked manifest (config/bnm/sources.yaml)."""
    digest = drsb1.sha256_of(path)
    expected = next((f["sha256"] for f in sources["files"] if f["role"] == "primary"), None)
    if digest != expected:
        raise ConversionError(f"sha256 of {path} is {digest}, the manifest says {expected}")
    return digest


def in_window(period: str, window: dict) -> bool:
    return str(window["first"]) <= period <= str(window["last"])


@dataclass(frozen=True)
class Cell:
    value: float | None        # converted value (fraction for %), None = omitted
    flag: str | None           # not_available | outside_window_zero | zero_in_window | None
    column: int                # Excel column (1-based) of the source cell
    excel_row: int


def clean_cell(raw, indicator: dict, period: str, tokens: set[str], column: int, excel_row: int) -> Cell:
    """One source cell -> Cell. Raises ConversionError for a non-zero value outside the validity window."""
    if raw is None or (isinstance(raw, str) and raw.strip() in tokens):
        return Cell(None, "not_available", column, excel_row)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ConversionError(f"row {excel_row} {period}: unexpected cell {raw!r}")
    value = float(raw)
    if not in_window(period, indicator["window"]):
        if value != 0.0:
            raise ConversionError(f"{indicator['id']} {period}: non-zero {value} outside the window {indicator['window']}")
        return Cell(None, "outside_window_zero", column, excel_row)
    flag = "zero_in_window" if value == 0.0 else None
    return Cell(value / 100.0 if indicator["unit"] == "%" else value, flag, column, excel_row)


def bind_indicators(primary: drsb1.Primary, indicators: list[dict]) -> dict[str, drsb1.Row]:
    """Row of every configured indicator by (label, threshold); an unmatched key is an error."""
    index = primary.key_index()
    bound = {}
    for ind in indicators:
        row = index.get((ind["label"], ind["threshold"]))
        if row is None:
            raise ConversionError(f"indicator {ind['id']}: no row for ({ind['label']!r}, {ind['threshold']!r})")
        if row.unit != ind["unit"]:
            raise ConversionError(f"indicator {ind['id']}: unit {row.unit!r} in the file, {ind['unit']!r} in the config")
        bound[ind["id"]] = row
    return bound


def check_banks(primary: drsb1.Primary, registry: dict) -> dict[str, list[int]]:
    """{bank id: data column indexes}; the file must contain exactly the registered banks and quarters."""
    by_name = {b["name_in_file"]: b for b in registry["banks"]}
    benchmark = registry["benchmark"]["name_in_file"]
    columns: dict[str, list[int]] = {}
    for position, name in enumerate(primary.banks):
        if name == benchmark:
            continue
        if name not in by_name:
            raise ConversionError(f"bank {name!r} in the file is not in config/bnm/banks.yaml")
        columns.setdefault(by_name[name]["id"], []).append(position)
    for bank in registry["banks"]:
        quarters = sorted(primary.periods[p] for p in columns.get(bank["id"], []))
        if not quarters or quarters[0] != str(bank["first_quarter"]) or quarters[-1] != str(bank["last_quarter"]):
            raise ConversionError(f"bank {bank['id']}: quarters {quarters[:1]}..{quarters[-1:]} differ from the registry")
    return columns


def regime_of(period: str, regimes: dict) -> str:
    for name, window in regimes.items():
        if in_window(period, window):
            return name
    raise ConversionError(f"period {period} is in no regime")


def build_series(primary: drsb1.Primary, indicators: list[dict], bound: dict[str, drsb1.Row],
                 columns: dict[str, list[int]], tokens: set[str]) -> dict[tuple[str, str], dict[str, Cell]]:
    """{(bank id, period): {indicator id: Cell}} for the panel indicators of the banks (sector excluded)."""
    series: dict[tuple[str, str], dict[str, Cell]] = {}
    for bank_id, positions in columns.items():
        for position in positions:
            period = primary.periods[position]
            cells = series.setdefault((bank_id, period), {})
            for ind in indicators:
                row = bound[ind["id"]]
                cells[ind["id"]] = clean_cell(row.values[position], ind, period, tokens,
                                              drsb1.FIRST_DATA_COLUMN + position + 1, row.excel_row)
    return series


def _value(cells: dict[str, Cell], key: str) -> float | None:
    cell = cells.get(key)
    return cell.value if cell else None


def derive_capital(cells: dict[str, Cell], regime: str, tolerance_pp: float, report: dict, where: str) -> dict | None:
    """Capital ratios of one bank-quarter (fractions): total, tier1, cet1 (+ leverage). None when a required one is missing."""
    def check(name: str, computed: float, reported: float) -> None:
        deviation = abs(computed - reported) * 100.0
        report["max_deviation_pp"][name] = max(report["max_deviation_pp"].get(name, 0.0), deviation)
        if deviation > tolerance_pp + ROUNDING_SLACK_PP:
            raise ConversionError(f"{where}: {name} computed {computed:.6f} vs reported {reported:.6f} ({deviation:.4f} pp)")

    if regime == "old":
        total, tier1 = _value(cells, "total_ratio_old"), _value(cells, "tier1_ratio_old")
        cnt, t1, rwa = _value(cells, "cnt_old"), _value(cells, "tier1_amount_old"), _value(cells, "rwa_old")
        if None in (total, tier1):
            return None
        if cnt and rwa:
            check("old_total_ratio_vs_cnt_over_rwa", cnt / rwa, total)
        if t1 and rwa:
            check("old_tier1_ratio_vs_tier1_over_rwa", t1 / rwa, tier1)
        cet1 = tier1                       # proxy: the old regime has no CET1 concept
    else:
        total = _value(cells, "total_ratio_basel3")
        cet1_amount, own, rwea = (_value(cells, k) for k in ("cet1_amount_basel3", "own_funds_basel3", "rwea_basel3"))
        if total is None or not cet1_amount or not rwea:
            return None
        if own:
            check("basel3_total_ratio_vs_own_funds_over_rwea", own / rwea, total)
        tier1 = cet1 = cet1_amount / rwea  # AT1 = 0 (verified where Tier 2 is reported, see conversion_report.json)
    return {"total": total, "tier1": tier1, "cet1": cet1, "leverage": _value(cells, "leverage_ratio")}


def at1_check(series: dict, report: dict, tolerance: float = 1e-6) -> None:
    """own funds = CET1 + Tier 2 where Tier 2 is reported; otherwise record own funds - CET1 (Tier 2 or AT1)."""
    exact, broken, implied = 0, [], []
    for (bank, period), cells in series.items():
        own, cet1, t2 = (_value(cells, k) for k in ("own_funds_basel3", "cet1_amount_basel3", "tier2_amount_basel3"))
        if not own or not cet1:
            continue
        if t2:
            if abs(own - (cet1 + t2)) <= tolerance:
                exact += 1
            else:
                broken.append((bank, period, own - cet1 - t2))
        elif abs(own - cet1) > 1e-3:
            implied.append({"bank": bank, "period": period, "own_funds_minus_cet1": round(own - cet1, 3)})
    report["at1_check"] = {"quarters_with_tier2_identity_exact": exact, "quarters_identity_broken": broken,
                           "quarters_without_tier2_row_but_own_funds_above_cet1": implied}


def convert(primary: drsb1.Primary, indicators_cfg: dict, registry: dict) -> tuple[list[list], list[list], dict]:
    """(tr_oth rows, tr_cre rows, report). Pure: no files."""
    indicators = indicators_cfg["panel"]
    tokens = set(indicators_cfg["tokens_not_available"])
    tolerance = float(indicators_cfg["percent_tolerance_pp"])
    bound = bind_indicators(primary, indicators)
    columns = check_banks(primary, registry)
    series = build_series(primary, indicators, bound, columns, tokens)
    by_id = {b["id"]: b for b in registry["banks"]}
    items = indicators_cfg["eba_items"]
    report = {"max_deviation_pp": {}, "flags": {}, "dropped_bank_quarters": [], "emitted": {}}
    oth, cre = [], []

    def count(key: str) -> None:
        report["emitted"][key] = report["emitted"].get(key, 0) + 1

    for (bank_id, period), cells in sorted(series.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        for cell_id, cell in cells.items():
            if cell.flag == "zero_in_window":      # kept (value 0.0) and counted per indicator
                bucket = report["flags"].setdefault(cell.flag, {})
                bucket[cell_id] = bucket.get(cell_id, 0) + 1
        regime = regime_of(period, indicators_cfg["regimes"])
        capital = derive_capital(cells, regime, tolerance, report, f"{bank_id} {period}")
        lei, yyyymm = by_id[bank_id]["lei"], drsb1.period_yyyymm(period)
        ratio_cell = cells["total_ratio_old" if regime == "old" else "total_ratio_basel3"]
        loans, npl, npl_ratio = (cells[k] for k in ("loans_amount", "npl_amount", "npl_ratio_bnm"))
        if capital is None:
            report["dropped_bank_quarters"].append(f"{bank_id}:{period}")
        else:
            labels = {"cet1": ("cet1_ratio", "CET1 ratio" + (" (proxy: Tier 1 ratio, old regime)" if regime == "old" else "")),
                      "tier1": ("tier1_ratio", "Tier 1 ratio"), "total": ("total_capital_ratio", "Total capital ratio")}
            for key, (item_key, label) in labels.items():
                oth.append([lei, NSA, yyyymm, items[item_key], f"{label} (BNM DRSB1)", "0", "0", "0", "0",
                            repr(capital[key]), "0", "0", "", ratio_cell.excel_row, ratio_cell.column, "DRSB1"])
                count(item_key)
            if capital["leverage"] not in (None, 0.0):
                cell = cells["leverage_ratio"]
                oth.append([lei, NSA, yyyymm, items["leverage_ratio"], "Leverage ratio LRcalc (BNM DRSB1)", "0", "0", "0", "0",
                            repr(capital["leverage"]), "0", "0", "", cell.excel_row, cell.column, "DRSB1"])
                count("leverage_ratio")
        if loans.value is not None and npl.value is not None:
            for perf, cell, label in (("0", loans, "Loans, no breakdown (BNM 2.5)"), ("2", npl, "Non-performing loans (BNM 2.6, regulation 231/2011)")):
                cre.append([lei, NSA, yyyymm, items["loans"], label, "0", "0", "0", "0", "0", perf, "0",
                            repr(cell.value), "", cell.excel_row, cell.column, "DRSB1"])
            count("loans")
            if loans.value > 0 and npl_ratio.value is not None:
                deviation = abs(npl.value / loans.value - npl_ratio.value) * 100.0
                report["max_deviation_pp"]["npl_amounts_vs_row_2_9"] = max(report["max_deviation_pp"].get("npl_amounts_vs_row_2_9", 0.0), deviation)
                if deviation > tolerance + ROUNDING_SLACK_PP:
                    raise ConversionError(f"{bank_id} {period}: NPL from amounts differs from row 2.9 by {deviation:.4f} pp")
    at1_check(series, report)
    report["banks"] = {bank: sum(1 for k in series if k[0] == bank) for bank in columns}
    report["rows"] = {"tr_oth": len(oth), "tr_cre": len(cre)}
    return oth, cre, report


def write_outputs(out: Path, oth: list[list], cre: list[list], registry: dict, report: dict) -> None:
    from openpyxl import Workbook
    out.mkdir(parents=True, exist_ok=True)
    for name, header, rows in (("tr_oth_BNM.csv", OTH_HEADER, oth), ("tr_cre_BNM.csv", CRE_HEADER, cre)):
        with open(out / name, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
            writer.writerow(header)
            writer.writerows(rows)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "List of Institutions"
    sheet.append(["BNM DRSB1 banks (synthetic ids, config/bnm/banks.yaml)"])
    sheet.append(["Country", "Desc_country", "LEI_Code", "Name", "Finrep", "Fin_year_end"])
    for bank in registry["banks"]:
        sheet.append(["MD", "Moldova", bank["lei"], bank["name_in_file"], "No", None])
    workbook.save(out / "TR_Metadata_BNM.xlsx")
    (out / "conversion_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert DRSB1 to pseudo-EBA import files")
    parser.add_argument("--source", default=str(DEFAULT_SOURCE))
    parser.add_argument("--out", required=True, help="scratch directory OUTSIDE the repository")
    args = parser.parse_args(argv)
    out = Path(args.out).resolve()
    from app.core.protected import assert_writable
    assert_writable(out)
    if REPO in out.parents or out == REPO:
        raise SystemExit("the output directory must be outside the repository")
    sources = load_yaml("sources.yaml")
    report_sha = verify_source(Path(args.source), sources)
    primary = drsb1.read_primary(args.source)
    oth, cre, report = convert(primary, load_yaml("indicators.yaml"), load_yaml("banks.yaml"))
    report["source_sha256"] = report_sha
    write_outputs(out, oth, cre, load_yaml("banks.yaml"), report)
    print(json.dumps({"rows": report["rows"], "emitted": report["emitted"], "max_deviation_pp": report["max_deviation_pp"],
                      "dropped": len(report["dropped_bank_quarters"])}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
