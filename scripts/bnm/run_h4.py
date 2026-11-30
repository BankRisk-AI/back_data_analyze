"""H4 run: evaluate the BNM panel with the BNM profile of each row's regime through the public eba_rules API.

    python -m scripts.bnm.run_h4 --storage /scratch/bnm_storage [--out data/bnm/current]  (data/bnm/H4_run is the frozen record: refused)

Reads the panel of eba_bnm (never another database), evaluates every row with bnm_v1_old (<= 2018Q2) or bnm_v1_basel3
(>= 2018Q3) through eba_rules.public.evaluate_rows, adds R0/R1 (public r0_alert / r1_alert, levels from
config/bnm/regulatory_levels.yaml) and the descriptive checks the engine cannot express (LCR, large exposure, top ten,
affiliated parties). Nothing is written to any database.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from scripts.bnm import checks, drsb1, guard
from scripts.bnm.convert_drsb1 import REPO, bind_indicators, check_banks, clean_cell, in_window, load_yaml

BASELINE_COMMIT = "fd840f2f4ca44edfbd2685ae1584609a08f2b323"
DEFAULT_OUT = "data/bnm/current"      # operational runs; data/bnm/H4_run is the frozen thesis record
RECORD_DIR = "data/bnm/H4_run"      # protected in app/core/protected.py
OLD_LAST = date(2018, 6, 30)
FAILED_BANKS = ("banca_economii", "banca_sociala", "unibank")


def profile_paths(variant: str = "") -> dict[str, str]:
    """Profile files of the H4 run (variant "") or of a sensitivity run (e.g. "_npl_eba")."""
    return {"old": f"config/profiles/bnm_v1_old{variant}.yaml", "basel3": f"config/profiles/bnm_v1_basel3{variant}.yaml"}


PROFILES = profile_paths()
CONFIG_FILES = ["config/bnm/indicators.yaml", "config/bnm/banks.yaml", "config/bnm/sources.yaml",
                "config/bnm/regulatory_levels.yaml", "config/dimensions/BNM.yaml", *PROFILES.values()]
LIMITATIONS = [
    "Closed feature set of the engine: LCR and the concentration limits (large exposure, top ten, affiliated parties) are not rules; they are descriptive checks outside the engine and do not enter the green/amber/red status.",
    "ROE is absent: the BNM ROE (3.2) is on average equity, not RoCET1, and no profit amount exists to feed the engine; ROE rules are not in the profiles.",
    "NPL: no absolute NPL threshold is sourced, so the profiles have no NPL rule. The EBA NPL series break (config/panel.yaml, 2020-06-30) is therefore never triggered, but the panel marks npl_ratio rows before it with the flag series_break.",
    "Trend rules are absent before 2018Q3 (the engine compares a 4-period trend with 2 periods before 2018-09, a semi-annual assumption; BNM data are quarterly); the BNM profiles have no trend or relative rules (decision D4).",
    "Synthetic identifiers: BNM has no LEI; bank.lei holds BNMMD + 15 digits and never identifies a legal entity.",
    "BNM values are stored under EBA item codes (2520140/1/2, 2520905, 2520603); the old regime has no CET1, cet1_ratio = Tier 1 ratio (proxy); under Basel III tier1_ratio = cet1_ratio (AT1 = 0, verified exactly only where Tier 2 is reported, 2020Q3+).",
    "BNM definitions: NPL under regulation 231/2011 (not the EBA NPE definition); ROE on average equity; own LCR (regulation 329/2024 from 2025Q3) and leverage (LRcalc, requirement in force from 2026-01-01) definitions.",
    "Old-regime R0 is total-ratio-only: CET1 and Tier 1 levels are 0.0 (no sourced minimum for the old regime).",
    "R0 BNM has no capital buffer; the EU R0 levels include the 2.5% buffer, so the two are not like-for-like. The conservation buffer enters the BNM profile as an amber band on CET1 (Regulation 110/2018 par. 9).",
    "Source deviation: DRSB1 XLSX export replaces the PDF disclosures under BNM Regulation 158/2020 named in chapter 3.",
]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=False).stdout


def regime_of_date(period: date) -> str:
    return "old" if period <= OLD_LAST else "basel3"


def quarter_label(period: date) -> str:
    return f"{period.year}Q{(period.month - 1) // 3 + 1}"


def load_profiles(variant: str = "") -> dict[str, dict]:
    return {regime: yaml.safe_load((REPO / path).read_text(encoding="utf-8")) for regime, path in profile_paths(variant).items()}


def r0_r1_flags(row: dict, levels: dict, regime: str, margin: float) -> tuple[bool, bool]:
    """(R0, R1) with the public functions. Old regime: R1 is total-ratio-only (levels without a source are -inf)."""
    from app.modules.eba_rules.public import r0_alert, r1_alert
    r1_levels = dict(levels)
    if regime == "old":
        r1_levels["cet1"] = r1_levels["tier1"] = float("-inf")
    return r0_alert(row, levels), r1_alert(row, r1_levels, margin)


def evaluate(rows: list[dict], profiles: dict[str, dict]) -> list[dict]:
    """Result of each row from the profile of its regime. All rows go to both profiles so history is complete."""
    from app.modules.eba_rules.public import evaluate_rows
    by_regime = {regime: evaluate_rows(profile, rows) for regime, profile in profiles.items()}
    chosen = []
    for position, row in enumerate(rows):
        regime = regime_of_date(row["period"])
        result = by_regime[regime][position]
        chosen.append({"row": row, "regime": regime, "level": result["level"], "score": result["score"],
                       "reason": result["rule_results"]["level_reason"], "rules": result["rule_results"]["rules"]})
    return chosen


def descriptive_checks(primary: drsb1.Primary, indicators_cfg: dict, registry: dict) -> list[dict]:
    """Descriptive threshold checks from the source file (bank rows only).

    Raw source values are percent points ("(<= 30)" and "(<= 30%)" both mean 30 percent); values and limits are compared as
    fractions. Where two definitions of one concept overlap (2019Q2) the older row is marked superseded and not counted.
    """
    tokens = set(indicators_cfg["tokens_not_available"])
    items = indicators_cfg["descriptive"]
    bound = bind_indicators(primary, items)
    columns = check_banks(primary, registry)
    out = []
    for bank_id, positions in columns.items():
        for position in positions:
            period = primary.periods[position]
            for item in items:
                row = bound[item["id"]]
                if not in_window(period, item["window"]):
                    continue
                cell = clean_cell(row.values[position], item, period, tokens, 0, row.excel_row)
                if cell.value is None:
                    continue
                limit, kind = item["limit"], item["limit_kind"]
                breach = None if limit is None else (cell.value > limit if kind == "max" else
                                                     cell.value >= limit if kind == "max_strict" else cell.value < limit)
                superseded = False        # set below, once every definition has been read
                note = ("over_100_percent" if cell.value > 1.0 and item["group"] != "lcr" else
                        "negative_value_not_a_breach" if cell.value < 0 else "")
                out.append({"bank": bank_id, "period": period, "group": item["group"], "concept": item["concept"],
                            "indicator": item["id"], "excel_row": row.excel_row, "raw_value": row.values[position],
                            "value": cell.value, "limit": limit, "limit_kind": kind, "threshold_text": item["threshold"],
                            "breach": breach, "counted": not superseded, "flag": cell.flag or "", "note": note,
                            "source": item["source"]})
    present = {(c["bank"], c["period"], c["indicator"]) for c in out}
    for c in out:        # an older definition is superseded only where a newer one of the same concept has a value too
        if any(checks.is_superseded(c["indicator"], c["period"], items) and (c["bank"], c["period"], o["id"]) in present
               for o in items if o["concept"] == c["concept"] and str(o["window"]["first"]) > str(next(
                   i for i in items if i["id"] == c["indicator"])["window"]["first"])):
            c["counted"], c["note"] = False, "superseded_by_newer_definition"
    return out


def unit_check(primary: drsb1.Primary, indicators_cfg: dict, registry: dict) -> list[dict]:
    """Per descriptive row: raw scale, threshold text -> fraction == config limit, old vs new at the overlap quarter."""
    items = indicators_cfg["descriptive"]
    bound = bind_indicators(primary, items)
    columns = check_banks(primary, registry)
    positions = {(bank, primary.periods[p]): p for bank, ps in columns.items() for p in ps}
    out = []
    for item in items:
        row = bound[item["id"]]
        raw = [row.values[p] for (bank, period), p in positions.items()
               if in_window(period, item["window"]) and isinstance(row.values[p], float) and row.values[p] != 0.0]
        parsed = checks.threshold_fraction(item["threshold"]) if item["threshold"] else None
        entry = {"indicator": item["id"], "excel_row": row.excel_row, "unit": row.unit, "threshold_text": item["threshold"],
                 "threshold_as_fraction": parsed, "config_limit": item["limit"],
                 "limit_matches_label": parsed == item["limit"] if item["threshold"] else None,
                 "n_nonzero": len(raw), **checks.scale_summary(raw)}
        newer = [o for o in items if o["concept"] == item["concept"] and str(o["window"]["first"]) > str(item["window"]["first"])]
        if newer:
            other = bound[newer[0]["id"]]
            overlap = [period for (bank, period) in positions if in_window(period, item["window"]) and in_window(period, newer[0]["window"])]
            diffs = [abs(row.values[positions[(b, q)]] - other.values[positions[(b, q)]])
                     for (b, q) in positions if q in set(overlap)
                     if isinstance(row.values[positions[(b, q)]], float) and isinstance(other.values[positions[(b, q)]], float)
                     and row.values[positions[(b, q)]] != 0.0 and other.values[positions[(b, q)]] != 0.0]
            entry["overlap_with"] = newer[0]["id"]
            entry["overlap_quarters"] = sorted(set(overlap))
            entry["overlap_max_abs_diff_pp"] = max(diffs) if diffs else None
        out.append(entry)
    return out


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="H4 run on the BNM panel")
    parser.add_argument("--storage", required=True)
    parser.add_argument("--out", default=DEFAULT_OUT, help=f"run directory (default {DEFAULT_OUT}); data/bnm/H4_run is the frozen thesis record and is refused")
    parser.add_argument("--variant", default="", help='profile suffix of a sensitivity run, e.g. "_npl_eba" (separate output)')
    args = parser.parse_args(argv)
    from app.core.protected import ProtectedPathError, assert_writable
    base = (REPO / args.out).resolve()
    try:
        assert_writable(base)                    # data/bnm/H4_run is the frozen H4 record (symlinks and .. are resolved)
    except ProtectedPathError as exc:
        raise SystemExit(f"refused: {exc}; operational runs go to {DEFAULT_OUT}") from exc
    out_name = str(base if not args.variant else base / f"sensitivity{args.variant}")
    guard.select_bnm_database(str(Path(args.storage).resolve()))
    sources = load_yaml("sources.yaml")
    actual = {f["path"]: drsb1.sha256_of(REPO / f["path"]) for f in sources["files"]}
    mismatch = [p for f in sources["files"] for p in [f["path"]] if actual[p] != f["sha256"]]
    if mismatch:
        raise SystemExit(f"source files changed: {mismatch}")
    from app.core.database import connect
    from app.core.panel_reader import load_panel
    conn = connect("public")
    try:
        with conn.cursor() as cur:
            guard.verify_connection(cur)
            rows = load_panel(cur).rows
            cur.execute("SELECT bank_id, btrim(lei) FROM bank")
            lei_of = dict(cur.fetchall())
    finally:
        conn.close()
    registry, levels_cfg, indicators_cfg = load_yaml("banks.yaml"), load_yaml("regulatory_levels.yaml"), load_yaml("indicators.yaml")
    bank_of = {b["lei"]: b for b in registry["banks"]}
    name = {bank_id: bank_of[lei]["id"] for bank_id, lei in lei_of.items()}
    results = evaluate(rows, load_profiles(args.variant))
    margin, sensitivity = levels_cfg["r1"]["margin"], levels_cfg["r1"]["margin_sensitivity"]

    out = REPO / out_name
    out.mkdir(parents=True, exist_ok=True)
    status_rows, detail_rows = [], []
    counts: dict = defaultdict(Counter)
    r_counts: dict = defaultdict(Counter)
    first_non_green: dict = {}
    failed_by_quarter: dict = defaultdict(dict)
    r0_vs_red = Counter()
    for result in sorted(results, key=lambda r: (name[r["row"]["bank_id"]], r["row"]["period"])):
        row, regime = result["row"], result["regime"]
        bank, quarter = name[row["bank_id"]], quarter_label(row["period"])
        level_cfg = levels_cfg["r0_levels"][regime]
        levels = {k: level_cfg[k] for k in ("cet1", "tier1", "total_capital")}
        r0, r1 = r0_r1_flags(row, levels, regime, margin)
        _, r1_sens = r0_r1_flags(row, levels, regime, sensitivity)
        triggered = [r for r in result["rules"] if r["triggered"] and r["rule_id"] != "composite_alert"]
        status = result["level"]
        counts[("regime", regime)][status] += 1
        counts[("bank", bank)][status] += 1
        r_counts[regime].update({"rows": 1, "R0": int(r0), "R1": int(r1), "R1_sensitivity": int(r1_sens)})
        if row.get("cet1_ratio") is not None and result["level"] != "not_evaluated":
            r0_vs_red[(regime, r0, status == "red")] += 1
        if status in ("amber", "red") and bank not in first_non_green:
            first_non_green[bank] = {"period": quarter, "status": status, "reason": result["reason"],
                                     "rules": [r["rule_id"] for r in triggered]}
        if bank in FAILED_BANKS:
            failed_by_quarter[bank][quarter] = {"status": status, "reason": result["reason"],
                                                "rules": [r["rule_id"] for r in triggered]}
        status_rows.append([bank, quarter, regime, status, result["reason"], result["score"],
                            row.get("cet1_ratio"), row.get("tier1_ratio"), row.get("total_capital_ratio"),
                            row.get("leverage_ratio"), int(r0), int(r1), int(r1_sens), ";".join(r["rule_id"] for r in triggered)])
        if status != "green":
            for rule in triggered or [{"rule_id": "", "input_value": None, "threshold": None, "severity": None, "family": None}]:
                detail_rows.append([bank, quarter, status, result["reason"], rule["rule_id"], rule["input_value"],
                                    json.dumps(rule["threshold"]), rule["severity"], rule["family"]])
    write_csv(out / "status_by_bank_quarter.csv",
              ["bank", "quarter", "regime", "status", "reason", "score", "cet1_ratio", "tier1_ratio", "total_capital_ratio",
               "leverage_ratio", "R0", "R1", "R1_sensitivity_margin", "triggered_rules"], status_rows)
    write_csv(out / "non_green_details.csv",
              ["bank", "quarter", "status", "reason", "rule_id", "input_value", "threshold", "severity", "family"], detail_rows)

    descriptive, unit_rows = {}, []
    if not args.variant:
        primary = drsb1.read_primary(REPO / "bnm_data/drsb1_all_banks_2015Q1_2025Q4.xlsx")
        checks_rows = descriptive_checks(primary, indicators_cfg, registry)
        columns = ["bank", "period", "group", "concept", "indicator", "excel_row", "raw_value", "value", "limit", "limit_kind",
                   "threshold_text", "breach", "counted", "flag", "note", "source"]
        write_csv(out / "descriptive_checks.csv", columns, [[c[k] for k in columns] for c in checks_rows])
        breaches = [c for c in checks_rows if c["breach"] and c["counted"]]
        write_csv(out / "descriptive_breaches.csv", columns, [[c[k] for k in columns] for c in sorted(
            breaches, key=lambda c: (c["group"], c["bank"], c["period"], c["indicator"]))])
        for group in sorted({c["group"] for c in checks_rows}):
            subset = [c for c in checks_rows if c["group"] == group and c["breach"] is not None and c["counted"]]
            raw_subset = [c for c in checks_rows if c["group"] == group and c["breach"] is not None]
            descriptive[group] = {"bank_quarters_checked": len(subset), "breaches": sum(c["breach"] for c in subset),
                                  "breaches_before_overlap_resolution": sum(c["breach"] for c in raw_subset),
                                  "banks_with_a_breach": sorted({c["bank"] for c in subset if c["breach"]}),
                                  "first_breach": min(((c["period"], c["bank"]) for c in subset if c["breach"]), default=None)}
        unit_rows = unit_check(primary, indicators_cfg, registry)
        (out / "unit_check.json").write_text(json.dumps(unit_rows, indent=2, ensure_ascii=False), encoding="utf-8")

    diffs = {"git diff BASE -- app/": git("diff", BASELINE_COMMIT, "--", "app/"),
             "git diff BASE -- app/modules/eba_rules app/core/panel_reader.py": git("diff", BASELINE_COMMIT, "--", "app/modules/eba_rules", "app/core/panel_reader.py"),
             "git status --short -- app/": git("status", "--short", "--", "app/")}
    summary = {
        "run_date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "baseline_commit": BASELINE_COMMIT, "head_commit": git("rev-parse", "HEAD").strip(),
        "database": "eba_bnm", "panel_rows": len(rows),
        "status_counts": {f"{k[0]}:{k[1]}": dict(v) for k, v in counts.items()},
        "r0_r1": {regime: dict(c) for regime, c in r_counts.items()}, "r1_margin": margin, "r1_margin_sensitivity": sensitivity,
        "r0_vs_engine_red": {f"{k[0]}|R0={k[1]}|red={k[2]}": v for k, v in r0_vs_red.items()},
        "variant": args.variant or "h4", "first_non_green": first_non_green, "failed_banks_by_quarter": failed_by_quarter,
        "descriptive": descriptive,
        "diffs_empty": {k: v.strip() == "" for k, v in diffs.items()},
        "sha256": {"sources": actual, "configs": {p: drsb1.sha256_of(REPO / p) for p in [*CONFIG_FILES[:5], *profile_paths(args.variant).values()]}},
        "limitations": LIMITATIONS,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (out / "git_verification.txt").write_text("\n\n".join(f"$ {k}\n{v if v.strip() else '(empty)'}" for k, v in diffs.items()), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("status_counts", "r0_r1", "first_non_green", "diffs_empty")}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
