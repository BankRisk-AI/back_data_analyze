# T7_final — T-7 revised design (post-hoc)

One final model on the rebuilt `eba`, with the label, features and bank identity taken from the data analysis (`scripts/analyses`).
**Not** the pre-specified result: that is T3 (`../reference/`). Labels differ from T3, so any comparison is descriptive.
Not registered in the production registry. Results and limits: `docs/audit/T-7_results.md`; design choices: `docs/ml/T-7_decisions.md`.

| file | content |
|---|---|
| `model.joblib` | the selected model (XGB; see `model_card.json`), sklearn/xgboost object, `predict_proba` on the 7 features |
| `shap_families.png`, `shap_background.csv` | H5 figure; the 100 training rows used as background by the LR LinearExplainer |
| `shap_beeswarm.png`, `shap_case_*.png` | SHAP beeswarm (test rows) and waterfalls of the first alert of Monte dei Paschi, Veneto Banca, HSH, Novo Banco (out-of-fold scores) |
| `model_card.json` | design, features, label spec, hyperparameters, CV scores, test metrics with CIs, config sha256, git HEAD, panel hash |
| `dataset.csv`, `manifest.json` | 2,099 labelled rows (economic bank x June/December), split, CV group, label parts, 7 features + the 11 raw levels; manifest has the sha256, counts and provenance |
| `results.json` | all candidates, baselines, sensitivities, known cases, checks: numbers only |
| `hypotheses.json` | H1a, H1b, H2, H3 with the unchanged criteria; H4/H5 not evaluated |

## Load

```python
import csv, json, joblib, numpy as np
card = json.load(open("data/ml/T7_final/model_card.json"))
model = joblib.load("data/ml/T7_final/model.joblib")
rows = [r for r in csv.DictReader(open("data/ml/T7_final/dataset.csv")) if r["split"] == "test"]
X = np.array([[float(r[f]) if r[f] != "" else np.nan for f in card["features"]] for r in rows])
scores = model.predict_proba(X)[:, 1]          # reproduces the test ROC-AUC / PR-AUC of the model card
```

Features are point in time: ranks and robust z within period t, volatility from t, t-6, t-12. Empty cell = missing (XGB handles NaN).

## Reproduce against the new eba

```
python -m scripts.ml.t7.run --scratch <dir outside the repository> [--stage checkpoint]
```
Reads `eba` read-only, stops before training if the checkpoint differs (2,099 labelled rows, 88 event rows, 49 episodes,
37 economic banks with an episode, 23 E4 rows, 529 test rows with 21 events), then rewrites this folder. A different panel hash than the one in the model
card means a different panel. Seeds are fixed (20261121). The search (3 families, 4 sensitivity searches) takes about 25 minutes on 3 cores.
