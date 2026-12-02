# ruff: noqa: E501  (long prose lines of the generated report)
"""BNM-ML-1 report: tables and one figure from the write-once run folder (read-only on it).

    python -m scripts.bnm.ml_explore_report [--run data/bnm/ml_explore] [--out docs/audit]

Writes docs/audit/BNM_ML_results.md and docs/audit/BNM_ML_files/score_paths.png. Nothing is scored here.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics as st
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

BLUE, ORANGE, GREY, INK, MUTED = "#257de0", "#f47230", "#9c9c9c", "#191919", "#666666"


def read(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def f3(x) -> str:
    return f"{float(x):.3f}"


def figure(scores: list[dict], cases: list[dict], threshold: float, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    import yaml
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    cfg = yaml.safe_load((REPO / "config/bnm/ml_cases.yaml").read_text(encoding="utf-8"))["cases"]
    banks = [b["id"] for b in yaml.safe_load((REPO / "config/bnm/banks.yaml").read_text(encoding="utf-8"))["banks"]]
    by_bank = defaultdict(list)
    by_period = defaultdict(list)
    for r in scores:
        by_bank[r["bank"]].append((date.fromisoformat(r["period"]), float(r["score"])))
        by_period[date.fromisoformat(r["period"])].append(float(r["score"]))
    medians = sorted((p, st.median(v)) for p, v in by_period.items())
    fig, axes = plt.subplots(4, 4, figsize=(14, 10), sharex=True, sharey=True)
    for ax, bank in zip(axes.flat, banks):
        for c in (c for c in cfg if c["bank"] == bank):
            start = c["start"] if isinstance(c["start"], date) else date.fromisoformat(str(c["start"]))
            end = c.get("end")
            if end is None:
                ax.axvline(start, color=ORANGE, lw=1.4)
            else:
                end = end if isinstance(end, date) else date.fromisoformat(str(end))
                ax.axvspan(start, end, color=ORANGE, alpha=.22, lw=0)
            for _, when in (c.get("markers") or {}).items():
                when = when if isinstance(when, date) else date.fromisoformat(str(when))
                ax.axvline(when, color=ORANGE, lw=1, ls=":")
        ax.plot(*zip(*medians), color=GREY, lw=1, label="median of all banks")
        pts = sorted(by_bank[bank])
        ax.plot(*zip(*pts), color=BLUE, lw=1.5, marker="o", ms=3, label="score")
        ax.axhline(threshold, color=INK, lw=.8, ls="--")
        ax.set_title(bank, fontsize=10, loc="left", color=INK)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(labelsize=8, colors=MUTED)
        ax.xaxis.set_major_locator(mdates.YearLocator(2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax = axes.flat[14]
    ax.axis("off")
    ax.legend(handles=[Line2D([], [], color=BLUE, marker="o", ms=4, label="score of the bank (June/December)"),
                       Line2D([], [], color=GREY, label="median score of all banks in the period"),
                       Line2D([], [], color=INK, ls="--", label=f"threshold {threshold:.4f}"),
                       Patch(color=ORANGE, alpha=.3, label="listed regime (BNM page)"),
                       Line2D([], [], color=ORANGE, ls=":", label="escalation marker / licence withdrawal line")],
              loc="center", frameon=False, fontsize=9)
    axes.flat[15].axis("off")
    axes.flat[15].text(0, .5, transform=axes.flat[15].transAxes, s="Experimental: frozen EU T-7 model,\nnot validated on Moldova.\nScores are not probabilities for Moldova.\n"
                              "sovereign_hhi missing in every row.", va="center", fontsize=9, color=MUTED)
    axes[0, 0].set_ylim(0, 1)
    fig.suptitle("BNM banks: score of the frozen T-7 model, semiannual 2015-2025 (primary run)", x=.01, ha="left", fontsize=12, color=INK)
    fig.tight_layout(rect=(0, 0, 1, .96))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=140)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--run", default="data/bnm/ml_explore")
    p.add_argument("--out", default="docs/audit")
    a = p.parse_args(argv)
    run_dir = REPO / a.run
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    scores, cases, sens = read(run_dir / "scores.csv"), read(run_dir / "cases.csv"), read(run_dir / "sensitivity.csv")
    thr = meta["threshold"]["value"]
    out = REPO / a.out
    figure(scores, cases, thr, out / "BNM_ML_files" / "score_paths.png")

    by_period = defaultdict(list)
    for r in scores:
        by_period[r["period"]].append(r)
    L = []
    L.append("# BNM-ML-1 results: the frozen T-7 model applied to Moldovan banks (exploratory)\n")
    L.append(f"Run `data/bnm/ml_explore/` (written once, protected), design `docs/design/bnm_ml.md` (sections 1-5 and the amendments 4a / 5a written before scoring). "
             f"Model `thesis-T7-final-xgb` (`data/ml/T7_final/model.joblib`, sha256 `{meta['model']['sha256'][:16]}…`), threshold **{thr:.6f}** "
             f"({meta['threshold']['source']}). DRSB1 export sha256 `{meta['drsb1']['sha256'][:16]}…`, `eba_bnm` panel hash `{meta['eba_bnm_panel_hash'][:16]}…`, "
             f"git head `{meta['git_head'][:10]}` (the adapter and this run were not yet committed: script sha256 `{meta['script_sha256'][:16]}…`, cases sha256 `{meta['cases_sha256'][:16]}…`).\n")
    L.append("**Experimental: EU model, not validated on Moldova.** No performance metric exists or is claimed (no labels). The scores are not probabilities for Moldova, "
             "`sovereign_hhi` is missing in every row, ROE is a proxy with a different definition (see the limitations at the end).\n")
    L.append(f"Scored: {meta['semiannual_rows']} semiannual rows (22 periods, June and December 2015-2025), 14 banks, nothing written to any database. "
             f"Loan growth check: the adapter's values equal `eba_bnm` on {meta['loan_growth_check_vs_eba_bnm']['cells_compared']} cells (max abs diff {meta['loan_growth_check_vs_eba_bnm']['max_abs_diff']}).\n")

    L.append("## 1. Per period\n")
    L.append("| period | banks | at or above threshold | share | median score | highest score (bank) |\n|---|---|---|---|---|---|")
    total_above = 0
    for period, v in sorted(by_period.items()):
        sc = [float(x["score"]) for x in v]
        above = sum(x["above_threshold"] == "True" for x in v)
        total_above += above
        top = max(v, key=lambda x: float(x["score"]))
        L.append(f"| {period} | {len(v)} | {above} | {above / len(v) * 100:.0f}% | {st.median(sc):.3f} | {float(top['score']):.3f} ({top['bank']}) |")
    L.append(f"\nAll rows: {total_above} of {len(scores)} at or above the threshold ({total_above / len(scores) * 100:.1f}%; the EU test rows had 37 of 529 = 7.0% at this threshold). "
             "The share is a description of where the EU operating point falls on BNM rows, not an alert rate to be trusted.\n")
    count = defaultdict(int)
    for r in scores:
        count[r["bank"]] += r["above_threshold"] == "True"
    L.append("Rows at or above the threshold by bank: " + ", ".join(f"{b} {n}" for b, n in sorted(count.items(), key=lambda t: -t[1]) if n) + ".\n")

    L.append("## 2. Score path of every bank\n")
    L.append("![score paths](BNM_ML_files/score_paths.png)\n")
    L.append("Shaded = listed regime (BNM page, `config/bnm/ml_cases.yaml`); dotted orange line = escalation (Moldindconbank 2016-10-20 early intervention, maib and Victoriabank 2016-10-04 intensive supervision); "
             "solid orange line = licence withdrawal 2015-10-16 (the three failed banks have one row, 2015-06).\n")

    L.append("## 3. Reference cases (rule of docs/design/bnm_ml.md section 5 and 5a)\n")
    L.append("Label rule: *consistent* = at least one pre-start row at or above the threshold or among the 3 highest of its period (the top 27% at 11 banks); "
             "*inconsistent* = every pre-start row in the lower half (rank > n/2) and below the threshold; *inconclusive* = otherwise. Fewer than 2 pre-start rows: *not labelled*. "
             "No pre-start row (regime starts before the first row 2015-06-30): *descriptive only*, never labelled. Descriptive, not a test.\n")
    L.append("| case | bank | regime (BNM page) | pre-start rows | label | in-regime rows | in-regime: rows ≥ threshold | median rank / banks | median score − comparison median |\n|---|---|---|---|---|---|---|---|---|")
    cases_by = defaultdict(list)
    for r in cases:
        cases_by[r["case_id"]].append(r)
    for cid, rs in cases_by.items():
        first = rs[0]
        inreg = [r for r in rs if r["phase"] == "in_regime"]
        diffs = [float(r["score_minus_comparison_median"]) for r in inreg if r["score_minus_comparison_median"] != ""]
        end = first["regime_end"] or "open"
        L.append(f"| {cid} | {first['bank']} | {first['regime']} {first['regime_start']} → {end} | {first['pre_start_rows']} | **{first['label']}** | {len(inreg)} | "
                 f"{sum(r['above_threshold'] == 'True' for r in inreg)} | "
                 + (f"{st.median([int(r['rank']) for r in inreg]):.0f} / {st.median([int(r['n_banks']) for r in inreg]):.0f}" if inreg else "–") + " | "
                 + (f"{st.median(diffs):+.3f}" if diffs else "–") + " |")
    L.append("\nComparison group (A2): the banks of the period not under any listed regime in that period, without the bank itself; fewer than 3 → \"no comparison group\". Size per period:\n")
    sizes = {}
    for r in cases:
        sizes.setdefault(r["period"], set()).add((r["case_id"], r["comparison_n"]))
    L.append("(periods with at least one case row)\n")
    L.append("| period | comparison group size by case (min – max) |\n|---|---|")
    for period in sorted(sizes):
        ns = [n for _, n in sizes[period]]
        L.append(f"| {period} | {min(map(int, ns))} – {max(map(int, ns))}{' (no comparison group for some case)' if min(map(int, ns)) < 3 else ''} |")

    def detail(title: str, cid_list: list[str], phase: str):
        L.append(f"\n### {title}\n")
        L.append("| bank | period | banks | score | rank | ≥ threshold | comparison n | comparison median | score − median |\n|---|---|---|---|---|---|---|---|---|")
        for cid in cid_list:
            for r in cases_by[cid]:
                if r["phase"] == phase:
                    diff = f"{float(r['score_minus_comparison_median']):+.3f}" if r["score_minus_comparison_median"] != "" else "no comparison group"
                    med = f3(r["comparison_median"]) if r["comparison_median"] != "" else "–"
                    L.append(f"| {r['bank']} | {r['period']} | {r['n_banks']} | {f3(r['score'])} | {r['rank']} | {'yes' if r['above_threshold'] == 'True' else 'no'} | {r['comparison_n']} | {med} | {diff} |")

    detail("Energbank: the only labelled case (pre-start rows, regime from 2019-01-11)", ["energbank_early_intervention"], "pre_start")
    detail("Failed banks 2015: the single pre-withdrawal row (not labelled; fraud of 2014 predates the data)", ["banca_economii_licence", "banca_sociala_licence", "unibank_licence"], "pre_start")
    detail("Rows while under a regime, descriptive only (maib, Victoriabank, Moldindconbank, and Energbank in regime)",
           ["maib_special_supervision", "victoriabank_special_supervision", "moldindconbank_supervision_and_early_intervention", "energbank_early_intervention"], "in_regime")

    L.append("\n### Descriptive reading (no test, no performance claim)\n")
    for item in [
        "**Energbank** (8 pre-start rows, 2015-06 … 2018-12): label *inconclusive*. No pre-start row is at or above the threshold (highest 0.080) and the best rank is 4 of 11 (2016-06); "
        "ranks 5 and 4 are in the upper half, the others (6, 11, 7, 7, 7, 10) in the lower half. After the start (regime 2019-01-11), the rows 2019-12, 2020-06 and 2020-12 are at or above the threshold with rank 1 "
        "(0.246, 0.549, 0.519); these rows are not pre-start rows and are not part of the label.",
        "**Failed banks 2015**: in their single pre-withdrawal row (2015-06, 3 of 7 features) Banca de Economii, Banca Sociala and Unibank have the three highest scores of 14 (0.924, 0.920, 0.877). "
        "Not labelled (one row each, the fraud of 2014 predates the data): this is a description of one row, not early warning.",
        "**maib, Victoriabank, Moldindconbank** (under a regime from 2015-06-11, before the first row): described only. Median rank in regime 6, 3 and 6 of 11; Victoriabank is at or above the threshold once (2016-06, 0.185) "
        "and is ranked 3 or 4 in five of its seven regime rows; Moldindconbank has rank 2 in 2016-12 (0.170, just below the threshold 0.1728) and is mid-table otherwise; maib is mid-table.",
        "The rows at or above the threshold are concentrated on banks that are in no listed regime: eximbank 8, comertbank 7, bcr 5 rows (out of 36). They are not reference cases, no BNM source describes a problem there, and they carry the same "
        "unvalidated inputs; they are not claimed as findings.",
    ]:
        L.append(f"- {item}")
    L.append("\n## 4. Sensitivities\n")
    primary_above = sum(r["above_threshold"] == "True" for r in scores)
    L.append(f"Primary: {primary_above} rows at or above the threshold. Every variant is scored on all {len(scores)} rows.\n")
    L.append("| variant | what changes | rows ≥ threshold | rows changing status | to alert | from alert | max abs score change |\n|---|---|---|---|---|---|---|")
    what = {"S1_median": f"sovereign_hhi = {meta['sovereign_sensitivity_values']['S1_median']:.3f} (training median)",
            "S1_p10": f"sovereign_hhi = {meta['sovereign_sensitivity_values']['S1_p10']:.3f} (training p10)",
            "S1_p90": f"sovereign_hhi = {meta['sovereign_sensitivity_values']['S1_p90']:.3f} (training p90)",
            "S1_1.0": "sovereign_hhi = 1.0 (**assumption, not data**: banks hold almost only Moldovan government securities)",
            "S2_no_npl_vol_across_2016": "npl_ratio:vol missing where its window crosses 2016Q1-Q2",
            "S3_no_roe": "roe_annualised:raw and :vol missing"}
    for name, s in meta["sensitivities"].items():
        n_above = sum(r["above_variant"] == "True" for r in sens if r["variant"] == name)
        L.append(f"| {name} | {what[name]} | {n_above} | {s['rows_status_changed']} | {s['rows_to_alert']} | {s['rows_from_alert']} | {s['max_abs_score_change']:.3f} |")
    L.append("\nReading: the alert status of a BNM row depends strongly on the two inputs the data cannot give faithfully. The ROE inputs (S3) change the status of "
             f"{meta['sensitivities']['S3_no_roe']['rows_status_changed']} rows and the score by up to {meta['sensitivities']['S3_no_roe']['max_abs_score_change']:.2f}; the sovereign value (S1) changes it by up to "
             f"{max(meta['sensitivities'][k]['max_abs_score_change'] for k in meta['sensitivities'] if k.startswith('S1')):.2f}. The primary run is therefore one point of a wide band, not an estimate.\n")

    L.append("## 5. Limitations (from docs/design/bnm_ml.md section 5; what is not claimed)\n")
    for item in [
        "No recall, precision, ROC-AUC, PR-AUC or any performance figure, no hypothesis test: BNM has no usable event labels.",
        "No calibrated probability for Moldova: the model and the threshold come from EU banks and the EU base rate; a score at or above 0.172820 means \"above the EU operating point\" only.",
        "No early-warning claim for the three failed banks: one pre-withdrawal row each (2015-06), 3 of 7 features, the 2014 fraud predates the data.",
        "maib, Victoriabank and Moldindconbank were under a regime from 2015-06-11, before the first semiannual row: described, never labelled. Only Energbank (8 pre-start rows) is labelled.",
        "The triggers of the regimes were ownership transparency, irregularities and risky lending, not financial ratios alone; the model uses seven ratio features, so \"inconsistent\" is an expected outcome and \"consistent\" would not show that the model sees the governance problem.",
        "`sovereign_hhi` is missing in every row (no BNM source); the default branch of the stored XGB sends it to the high-concentration side in 82% of its splits. S1 bounds the effect; S1 = 1.0 is an assumption.",
        "ROE is the DRSB1 ROE on average equity, not RoCET1; loan growth is nominal lei growth including FX revaluation; NPL follows Regulation 231/2011, not EBA NPE; capital changes definition at 2018Q3.",
        "10-14 banks per period: `rank` is coarse (steps of 1/n) and `rz` uses a median and IQR of 10-14 values; \"top 3 of the period\" is the top 27% at 11 banks (21% at 14, 30% at 10).",
        "No change to H4 and no reinterpretation of the H4 statuses; the rule engine results (`data/bnm/H4_run`) are untouched.",
        "Results are in `data/bnm/ml_explore/` (file, not `ml_prediction`); any display must carry the label \"experimental, EU model, not validated on Moldova\" (BNM-ML-2).",
    ]:
        L.append(f"- {item}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "BNM_ML_results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"written {out / 'BNM_ML_results.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
