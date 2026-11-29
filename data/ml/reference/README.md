# Reference model: thesis-T3-primary-lr (design T3)

The one ML model kept in the working tree. Everything else was archived (see `data/ml/README.md`).

## What it is
- **Model:** logistic regression, L1, `C=0.01`, solver `liblinear`, `class_weight=balanced`; sklearn `Pipeline`
  (`imputer` -> `scale` -> `model`), 34 input features (`manifest_semiannual.json` -> `columns`).
- **Why this model:** the protocol names no model; it fixes the criterion "select by mean validation PR-AUC, not ROC AUC"
  (`docs/design/ml_design.md`, Models and validation) and the primary label E2_or_E3 (`docs/design/thesis_alignment.md`).
  In the T3 primary run the best mean 5-fold validation PR-AUC is LR 0.2351, XGB 0.2237, RF 0.2224, so LR is selected.
  The choice does not use the test period.
- **Design T3:** label E2_or_E3, tail quantile 0.95, search space `table35`, robustness feature set, semiannual grid,
  five expanding folds (test years 2017-2021, 12-month embargo), final test 2022-2024, seed `20261121`, trained
  2026-11-25 at git commit `af32417`; `config/ml.yaml` sha256 prefix `6760b2bb38a5` (at the time of this README).
- **Metrics as recorded** (`results_E2_or_E3_semiannual_robust.json`): pooled out-of-fold PR-AUC 0.220, ROC-AUC 0.681,
  Brier 0.244; final test PR-AUC 0.206, ROC-AUC 0.595, Brier 0.239; F2 operating point: score 0.367 at threshold 0.4916.
- **Data:** panel hash `560c9063a632f1738c3282c3ee392628cfa43e865214a039410add2457ea914f` (the panel before the
  AUD-5 / REBUILD-1 rebuild), 2,516 rows in the dataset.

## Files
| File | sha256 (first 16) | Role |
|---|---|---|
| `dataset_semiannual.npz` | `86dcf18ef767c694` | the model dataset |
| `manifest_semiannual.json` | `d9d80cd5a6ce4192` | columns, grid, panel hash |
| `results_E2_or_E3_semiannual_robust.json` | `95ae8b143fb39ab4` | search, folds, pooled and final metrics, predictions |
| `search.json` | `5dcab3cc0b1af647` | the hyperparameter search |
| `hypotheses.json` | `166149dd44373df1` | H1-H5 results (SHAP, tests) |
| `models/e991032b…/model.bin` | `e991032be5b3c169` | the fitted pipeline (joblib), registry sha `e991032be5b3c169edcb269431b6685e99d9591cf36f710f2d351b0b07cc4549` |
| `models/e991032b…/model_card.json` | `ecb473af32985a8a` | model card |
| `models/0fa12ec3…/model.bin`, `model_card.json` | `0fa12ec332c5bca7`, `437a7a93d42716ae` | SHAP background (1,351 rows) of this model |

The copies of the two model directories are the same files that the model registry uses
(`prod/eba_storage/models/`); those originals stay there.

## How to load
```python
import joblib, json
model = joblib.load("data/ml/reference/models/e991032be5b3c169edcb269431b6685e99d9591cf36f710f2d351b0b07cc4549/model.bin")
columns = json.load(open("data/ml/reference/manifest_semiannual.json"))["columns"]
probability = model.predict_proba(X[columns])[:, 1]          # X: a DataFrame with these 34 columns
alert = probability >= 0.4916
```
Reproduce the numbers: `python -m scripts.hypotheses.main --run data/ml/reference` (needs the thesis panel; the stored
`panel_hash` differs from the rebuilt production panel, so the thesis test skips against the new `eba`).
