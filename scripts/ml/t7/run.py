"""T-7 revised design (post-hoc): one final model on the rebuilt eba. Read-only on the database.

    python -m scripts.ml.t7.run --scratch DIR [--out data/ml/current/T7] [--stage checkpoint|all]

Writes only under --out (model, model card, dataset + manifest, results.json, hypotheses.json, README.md);
caches the CV searches in --scratch (outside the repository).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import subprocess
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import joblib
import numpy as np

from scripts.analyses.dataset import TEST_END, TEST_START, TRAIN_END
from scripts.analyses.draw_graph import _month_end
from scripts.analyses.events import RECOMMENDED, unit_sort_key
from scripts.analyses.validity import (
    KNOWN_CASES,
    _months_between,
    bank_info,
    published,
    recurrence_flags,
    unit_meta,
)
from scripts.ml.t7 import hypotheses as hyp
from scripts.ml.t7 import models as mdl
from scripts.ml.t7.dataset import (
    CHECKPOINT,
    DESIGN,
    FEATURES,
    RAW_LEVELS,
    Data,
    bank_overlap,
    build_data,
    checkpoint_numbers,
    cv_groups,
    key,
    load_panel_rows,
    matrix,
    target,
)
from scripts.ml.t7.evaluate import SEED, full_report, top_decile_alerts

ROOT = Path(__file__).resolve().parents[3]
LABEL_TAG = "revised design (post-hoc)"


# ---------- provenance ----------

def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def provenance(panel_hash: str) -> dict:
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    files = [ROOT / "config" / "panel.yaml", ROOT / "config" / "bank_crosswalk.yaml", ROOT / "config" / "ml.yaml"]
    files += sorted((ROOT / "app/modules/eba_rules/config").rglob("*.yaml"))
    hashes = {str(f.relative_to(ROOT)): sha256_file(f) for f in files}
    tree = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    return {"git_head": head, "panel_hash": panel_hash, "config_sha256": hashes, "config_sha256_combined": tree}


# ---------- designs ----------

class Variant:
    """Training and test matrices of one feature set (optionally with country dummies)."""

    def __init__(self, data: Data, train, test, groups, names, countries=None, country_of=None):
        self.names = tuple(names)
        self.countries = countries
        X_tr, X_te = matrix(data, train, self.names), matrix(data, test, self.names)
        if countries:
            X_tr = np.hstack([X_tr, self._dummies(train, country_of)])
            X_te = np.hstack([X_te, self._dummies(test, country_of)])
        self.design = mdl.Design(X_tr, target(train), np.array([i["period"].year for i in train]),
                                 np.array([groups[i["unit"]] for i in train]))
        self.X_test, self.y_test = X_te, target(test)

    def _dummies(self, items, country_of):
        return np.array([[1.0 if country_of(i) == c else 0.0 for c in self.countries] for i in items])


def search_cached(variant: Variant, algorithm: str, cache: Path, tag: str, n_jobs: int) -> dict:
    path = cache / f"search_{tag}_{algorithm}.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())
    result = mdl.search(variant.design, algorithm, n_jobs)
    path.write_bytes(pickle.dumps(result))
    return result


def fit_and_score(variant: Variant, algorithm: str, found: dict):
    model = mdl.fit_final(variant.design, algorithm, found["best"]["params"])
    return model, mdl.predict(model, variant.X_test)


# ---------- checks on the real data (recorded in results.json) ----------

def point_in_time_checks(data: Data, rows: list[dict]) -> dict:
    """Features and label inputs at t recomputed on rows up to t (features) or t+12 months (E4, windows)."""
    from scripts.analyses.events import label_rows
    from scripts.analyses.features import build_features
    out = {"features": [], "labels": []}
    periods = sorted({r["period"] for r in rows if r["period"].month in (6, 12)})
    for t in (date(2016, 12, 31), date(2019, 6, 30), date(2020, 12, 31), date(2022, 12, 31), date(2024, 6, 30)):
        cut = build_features([r for r in rows if r["period"] <= t])
        full, diff, n = data.features, 0, 0
        for (bank, period), values in full.items():
            if period != t:
                continue
            for f in FEATURES:
                a, b = values.get(key(f)), cut.get((bank, period), {}).get(key(f))
                n += 1
                diff += (a is None) != (b is None) or (a is not None and abs(a - b) > 1e-12)
        out["features"].append({"period": str(t), "compared": n, "differences": int(diff)})
    last = max(periods)
    for t in periods:
        end = _month_end(t, 12)
        if end > last:
            continue
        items, _ = label_rows([r for r in rows if r["period"] <= end], True, RECOMMENDED)
        cut = {(i["bank_id"], i["period"]): i for i in items if i["period"] == t}
        diff = n = 0
        for i in data.items:
            if i["period"] != t:
                continue
            j = cut.get((i["bank_id"], t))
            n += 1
            if j is None:
                diff += 1
                continue
            for k in ("d_cet1", "d_npl", "scope", "e4", "ends_weak", "npl_ends_bad"):
                diff += i[k] != j[k] and not (i[k] is None and j[k] is None)
        out["labels"].append({"period": str(t), "rows": n, "differences": int(diff)})
    out["feature_differences"] = sum(x["differences"] for x in out["features"])
    out["label_input_differences"] = sum(x["differences"] for x in out["labels"])
    return out


# ---------- known cases ----------

def known_cases(data: Data, scores: dict, info: dict, alerts_cache: set) -> list[dict]:
    """First top-10% alert per case in the 24 months before the date; lead from reference and publication date."""
    by_unit = defaultdict(list)
    for i in data.items:
        by_unit[i["unit"]].append(i)
    result = []
    for pattern, when, what in KNOWN_CASES:
        units = sorted({d.get("unit", b) for b, d in info.items() if pattern.lower() in d["name"].lower()},
                       key=unit_sort_key)
        units = [u for u in units if u in by_unit]
        if not units:
            result.append({"case": pattern, "date": str(when), "what": what, "unit": None, "status": "not in panel"})
            continue
        for u in units:
            window = [i for i in by_unit[u] if _month_end(when, -24) <= i["period"] <= when]
            scored = [i for i in window if id(i) in scores]
            alerts = sorted(i["period"] for i in scored if id(i) in alerts_cache)
            rec = {"case": pattern, "date": str(when), "what": what, "unit": str(u),
                   "name": unit_meta(info, u).get("name"), "rows_in_window": len(window),
                   "rows_scored": len(scored)}
            if not scored:
                rec["status"] = "no scored row in the 24 months before"
            elif not alerts:
                rec["status"] = "no alert"
            else:
                first = alerts[0]
                rec.update({"status": "alert", "first_alert": str(first),
                            "lead_months_reference": _months_between(first, when),
                            "published": str(published(first)),
                            "lead_months_publication": _months_between(published(first), when),
                            "score_source": "out-of-fold (CV)" if first <= TRAIN_END else "final model"})
            result.append(rec)
    return result


# ---------- main ----------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/ml/current/T7")
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--stage", default="all", choices=("checkpoint", "all"))
    ap.add_argument("--jobs", type=int, default=3)
    args = ap.parse_args(argv)
    from app.core.protected import assert_writable
    assert_writable(ROOT / args.out)                 # data/ml/T7_final is frozen
    scratch, out = Path(args.scratch), (ROOT / args.out)
    scratch.mkdir(parents=True, exist_ok=True)

    panel = load_panel_rows()
    data = build_data(panel.rows)
    prov = provenance(panel.panel_hash)
    numbers = checkpoint_numbers(data)
    wrong = {k: (numbers[k], v) for k, v in CHECKPOINT.items() if numbers[k] != v}
    print(json.dumps({"checkpoint": numbers, "expected": CHECKPOINT, "differences": wrong}, default=str))
    if wrong:
        print("CHECKPOINT FAILED: stopping before training", file=sys.stderr)
        return 2
    if args.stage == "checkpoint":
        return 0

    info = bank_info()
    train, test = (sorted(g, key=mdl.canonical_key) for g in (data.train(), data.test()))    # canonical row order: see models.canonical_key
    units = {i["unit"] for i in data.labelled()}
    groups = cv_groups(units, mdl.N_GROUPS, SEED)

    def country_of(item):
        return unit_meta(info, item["unit"]).get("country") or "?"

    primary = Variant(data, train, test, groups, FEATURES)
    y_train, y_test = primary.design.y, primary.y_test
    test_units = np.array([str(i["unit"]) for i in test])
    test_countries = np.array([country_of(i) for i in test])
    train_units = np.array([str(i["unit"]) for i in train])

    # --- 2. candidates
    found = {a: search_cached(primary, a, scratch, "primary", args.jobs) for a in mdl.ALGORITHMS}
    selected = max(mdl.ALGORITHMS, key=lambda a: (found[a]["best"]["mean_pr_auc"], -mdl.ALGORITHMS.index(a)))
    fitted, test_scores = {}, {}
    for a in mdl.ALGORITHMS:
        fitted[a], test_scores[a] = fit_and_score(primary, a, found[a])
    print("selected", selected, {a: found[a]["best"]["mean_pr_auc"] for a in found})

    def report(s):
        return full_report(y_test, s, test_units, test_countries)
    results = {"design": DESIGN, "note": f"{DESIGN}: labels and features differ from T3, comparison is descriptive",
               "provenance": prov, "dataset": numbers, "bank_overlap_train_test": bank_overlap(train, test),
               "selected_model": selected, "selection_rule": "best mean validation PR-AUC over CV years 2016-2020",
               "cv": {a: {"n_configurations": found[a]["n_configurations"], **found[a]["best"]} for a in found},
               "candidates": {a: report(test_scores[a]) for a in mdl.ALGORITHMS}}

    # --- 3. baselines (same test rows)
    flags = recurrence_flags(data.items)
    base = {"recurrence_24m": np.array([1.0 if flags[id(i)] else 0.0 for i in test])}
    npl = primary.names.index("npl_ratio:rank")
    median = np.nanmedian(primary.design.X[:, npl])
    base["npl_rank_alone"] = np.where(np.isnan(primary.X_test[:, npl]), median, primary.X_test[:, npl])
    raw = Variant(data, train, test, groups, RAW_LEVELS)
    raw_found = search_cached(raw, "LR", scratch, "raw11", args.jobs)
    _, base["lr_raw_levels_11"] = fit_and_score(raw, "LR", raw_found)
    results["baselines"] = {k: report(v) for k, v in base.items()}
    results["baselines"]["lr_raw_levels_11"]["cv"] = {k: raw_found["best"][k] for k in ("params", "mean_pr_auc")}

    # --- 5. sensitivities (selected family, same pipeline incl. CV search)
    def sens(tag, variant, algorithm=selected, mod_train=None):
        f = search_cached(variant, algorithm, scratch, tag, args.jobs)
        _, s = fit_and_score(variant, algorithm, f)
        rep = full_report(variant.y_test, s, test_units, test_countries)
        rep.update({"cv_mean_pr_auc": f["best"]["mean_pr_auc"], "params": f["best"]["params"],
                    "n_train_rows": int(len(variant.design.y)), "n_train_events": int(variant.design.y.sum())})
        return rep

    sensitivities = {"a_without_sovereign_hhi": sens("sens_a", Variant(
        data, train, test, groups, [f for f in FEATURES if f != "sovereign_hhi:raw"]))}
    from scripts.analyses.features import build_features
    ext = [{**r, "rwa_density": (r["leverage_ratio"] / r["cet1_ratio"]) if r["leverage_ratio"] is not None
            and r["cet1_ratio"] else None} for r in panel.rows]
    rwa = build_features(ext, ("rwa_density", "cet1_ratio"))
    data_b = Data(rows=data.rows, items=data.items, info=data.info,
                  features={k: {**v, **{kk: vv for kk, vv in rwa.get(k, {}).items() if kk[0] == "rwa_density"}}
                            for k, v in data.features.items()})
    sensitivities["b_plus_rwa_density_rz"] = sens("sens_b", Variant(data_b, train, test, groups,
                                                                    list(FEATURES) + ["rwa_density:rz"]))
    # c) HSH episode starting 2015-12: its event windows become unknown
    from scripts.analyses.events import episode_starts
    hsh_units = {d.get("unit", b) for b, d in info.items() if "hsh" in d["name"].lower()}
    starts = [i for i in episode_starts(data.items) if i["unit"] in hsh_units and i["period"] == date(2015, 12, 31)]
    drop = set()
    for s in starts:
        t = s["period"]
        run = [i for i in sorted((x for x in data.items if x["unit"] == s["unit"]), key=lambda x: x["period"])
               if i["period"] >= t]
        prev = s
        for i in run:
            if i is not s and not (i["event"] and _month_end(prev["period"], 6) >= i["period"]):
                break
            if i["event"]:
                drop.add(id(i))
            prev = i
    train_c = [i for i in train if id(i) not in drop]
    vc = Variant(data, train_c, test, groups, FEATURES)
    f = search_cached(vc, selected, scratch, "sens_c", args.jobs)
    _, s_c = fit_and_score(vc, selected, f)
    sensitivities["c_without_HSH_episode_2015_12"] = {
        **full_report(vc.y_test, s_c, test_units, test_countries), "cv_mean_pr_auc": f["best"]["mean_pr_auc"],
        "params": f["best"]["params"], "rows_set_to_unknown": len(drop), "train_events": int(vc.design.y.sum()),
        "hsh_units": sorted(map(str, hsh_units)), "episodes_found": len(starts)}
    # d) logistic regression with country dummies
    countries = sorted({country_of(i) for i in train})
    vd = Variant(data, train, test, groups, FEATURES, countries=countries, country_of=country_of)
    sensitivities["d_lr_country_dummies"] = {**sens("sens_d", vd, "LR"), "n_countries": len(countries),
                                             "reference_lr_without_dummies": results["candidates"]["LR"]}
    results["sensitivities"] = sensitivities

    # --- 4b. known cases (scores: OOF for training years, final model afterwards)
    sel_oof = found[selected]["oof"]
    scores_by_item, period_scores = {}, defaultdict(list)
    for item, s in zip(train, sel_oof):
        if np.isfinite(s):
            scores_by_item[id(item)] = float(s)
    later = [i for i in data.items if i["period"] > TRAIN_END]
    for item, s in zip(later, mdl.predict(fitted[selected], matrix(data, later))):
        scores_by_item[id(item)] = float(s)
    for item in data.items:
        if id(item) in scores_by_item:
            period_scores[item["period"]].append((id(item), scores_by_item[id(item)]))
    alerts = top_decile_alerts(period_scores)
    results["known_cases"] = known_cases(data, scores_by_item, info, alerts)
    results["known_cases_note"] = ("alert = score in the top 10% of the rows scored in that period; scores are "
                                   "out-of-fold (CV) up to 2020, final model from 2021; labelled training rows only "
                                   "before 2021; 2014-2015 and unlabelled rows are not scored out of sample")

    # --- 6. hypotheses
    st = hyp.settings()
    oof = {a: found[a]["oof"] for a in mdl.ALGORITHMS}
    per_year = {a: {int(k): v for k, v in found[a]["best"]["pr_auc_by_year"].items()} for a in mdl.ALGORITHMS}
    H = {"design": DESIGN, "H1a": hyp.h1a(y_train, oof, train_units, per_year, st)}
    level_names = [f for f in FEATURES if not f.endswith(hyp.TREND_SUFFIX)]
    lv = Variant(data, train, test, groups, level_names)
    lf = search_cached(lv, selected, scratch, "h3_levels", args.jobs)
    H["H3"] = hyp.h3(y_train, found[selected]["oof"], lf["oof"], train_units, per_year[selected],
                     {int(k): v for k, v in lf["best"]["pr_auc_by_year"].items()}, st, lf["best"]["params"],
                     level_names)
    panel_index = {(r["bank_id"], r["period"]): r for r in panel.rows}
    H["H1b"] = hyp.h1b(test, y_test, test_scores[selected], panel_index, train, y_train, st)
    key_scores = {}
    for item, s in zip(train, sel_oof):
        if np.isfinite(s):
            key_scores[f"{item['unit']}:{item['period'].isoformat()}"] = float(s)
    for item, s in zip(test, test_scores[selected]):
        key_scores[f"{item['unit']}:{item['period'].isoformat()}"] = float(s)
    mask = np.isfinite(sel_oof)
    semi = [r for r in panel.rows if r["period"].month in (6, 12)]
    H["H2"] = hyp.h2(semi, key_scores, y_train[mask], sel_oof[mask], st)
    H["H4"] = {"status": "not evaluated"}
    H["H5"] = {"status": "not evaluated in T-7 (outside the H1-H3 scope of this task)"}
    H["settings"] = {"seed": st.seed, "replicates": st.replicates, "min_wilcoxon_n": st.min_wilcoxon_n}
    H["note"] = "labels and features of T3 and T-7 differ; the comparison with T3 is descriptive"

    results["checks"] = point_in_time_checks(data, panel.rows)

    # --- 8. artefacts
    out.mkdir(parents=True, exist_ok=True)
    write_artefacts(out, data, train, test, groups, country_of, primary, found, selected, fitted, results, H, prov)
    print("done", out)
    return 0


def write_artefacts(out, data, train, test, groups, country_of, primary, found, selected, fitted, results, H, prov):
    import csv
    columns = ["bank_id", "unit", "country", "period", "split", "cv_group", "event", "e2", "e3", "e4"] + \
        list(FEATURES) + [f for f in RAW_LEVELS if f not in FEATURES]
    path = out / "dataset.csv"
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(columns)
        for i in sorted(data.labelled(), key=lambda i: (i["period"], unit_sort_key(i["unit"]), i["bank_id"])):
            f = data.features.get((i["bank_id"], i["period"]), {})
            split = "train" if i["period"] <= TRAIN_END else "test" if TEST_START <= i["period"] <= TEST_END else "not_used"
            w.writerow([i["bank_id"], i["unit"], country_of(i), i["period"], split, groups.get(i["unit"], ""),
                        int(i["event"]), *(("" if i[k] is None else int(i[k])) for k in ("e2", "e3", "e4"))]
                       + [repr(f[key(n)]) if key(n) in f else "" for n in columns[10:]])
    manifest = {"design": DESIGN, "file": "dataset.csv", "sha256": sha256_file(path), "rows": len(data.labelled()),
                "columns": columns, "label": data.info["label"], "label_spec": RECOMMENDED.__dict__,
                "cutoffs_from_training_periods": {k: data.info[k] for k in ("cet1_fall", "npl_rise")},
                "split": {"train": f"<= {TRAIN_END}", "embargo": "2021", "test": f"{TEST_START} .. {TEST_END}"},
                "counts": results["dataset"], "provenance": prov,
                "note": "one row per economic bank and June/December period with a known label; empty = missing"}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    joblib.dump(fitted[selected], out / "model.joblib")
    model_sha = sha256_file(out / "model.joblib")
    cv = results["cv"][selected]
    card = {"design": DESIGN, "model": selected, "model_file": "model.joblib", "model_sha256": model_sha,
            "features": list(FEATURES), "label_spec": {**RECOMMENDED.__dict__, "name": data.info["label"]},
            "hyperparameters": cv["params"], "class_weights": "balanced (LR, RF); scale_pos_weight = neg/pos (XGB)",
            "cv_scores": {"mean_pr_auc": cv["mean_pr_auc"], "pr_auc_by_year": cv["pr_auc_by_year"],
                          "all_candidates": {a: results["cv"][a]["mean_pr_auc"] for a in results["cv"]}},
            "test_metrics_with_ci": results["candidates"][selected],
            "training": {"rows": int(len(primary.design.y)), "events": int(primary.design.y.sum())},
            "seeds": {"model": 20261121, "cv_groups": SEED, "bootstrap": SEED},
            "git_head": prov["git_head"], "config_sha256": prov["config_sha256"], "panel_hash": prov["panel_hash"],
            "label_note": "labels differ from T3 (reference model); comparison is descriptive",
            "registry": "not registered in the production registry"}
    if selected == "LR":
        lr = fitted["LR"].named_steps["model"]
        names = list(FEATURES) + [f"missing:{FEATURES[c]}" for c in
                                  fitted["LR"].named_steps["imputer"].indicator_.features_]
        card["lr_standardised_coefficients"] = dict(zip(names, map(float, lr.coef_[0])))
        card["lr_intercept"] = float(lr.intercept_[0])
    (out / "model_card.json").write_text(json.dumps(card, indent=2, default=str))
    (out / "results.json").write_text(json.dumps(results, indent=2, default=str))
    (out / "hypotheses.json").write_text(json.dumps(H, indent=2, default=str))


if __name__ == "__main__":
    sys.exit(main())
