# ML model inventory (ML-CLEAN, 2026-11-29)

One reference model stays in the working tree; everything else is archived. Nothing was registered in the production registry.

## Kept: `data/ml/reference/`
| What | File | sha256 (first 16) |
|---|---|---|
| Reference model, `thesis-T3-primary-lr` (registry id 4, sha `e991032be5b3c169edcb269431b6685e99d9591cf36f710f2d351b0b07cc4549`) | `models/e991032b…/model.bin`, `model_card.json` | `e991032be5b3c169`, `ecb473af32985a8a` |
| its SHAP background | `models/0fa12ec3…/model.bin`, `model_card.json` | `0fa12ec332c5bca7`, `437a7a93d42716ae` |
| T3_primary dataset | `dataset_semiannual.npz` | `86dcf18ef767c694` |
| config manifest | `manifest_semiannual.json` | `d9d80cd5a6ce4192` |
| results (search, folds, pooled and final metrics) | `results_E2_or_E3_semiannual_robust.json` | `95ae8b143fb39ab4` |
| hyperparameter search | `search.json` | `5dcab3cc0b1af647` |
| H1-H5 | `hypotheses.json` | `166149dd44373df1` |

The two model directories are copies; the originals stay in `prod/eba_storage/models/` (the registry's files). Why LR is the
reference model, its metrics and how to load it: `data/ml/reference/README.md`. The stored hypotheses were reproduced
identically from `data/ml/reference/` against `eba_archive_t3` (it holds the thesis panel, hash `560c9063…`); against the
rebuilt `eba` or `eba_test` the `thesis` test skips because the panel hash differs.

## Archived
`/home/enigma/backups/ml_archive_20261129_143841.tar.gz`, 4,768,975 bytes, sha256 `6689dcf897ca28887341d7f082af736ffc55d59999da6dc2832dcc0479aaf62b`
(`/home/enigma/backups/ml_archive_20261129_143841.tar.gz.sha256`). Inside: `ml_archive_20261129_143841/{data_ml,models,MANIFEST.sha256}` (59 files; manifest also next to the
archive as `ml_archive_20261129_143841.manifest.sha256`). Verified: the archive lists and extracts, all 59 hashes match the
manifest, and every file equals its original in the tree (checked before the originals were removed).

| Archive path | What |
|---|---|
| `data_ml/T3_primary_check`, `R1_golden` | byte-identical re-runs of T3_primary (reproducibility, R-1 golden check) |
| `data_ml/T3_E3`, `T3_q975` | T3 sensitivity runs (numbers in `docs/design/T3_sensitivity.md`) |
| `data_ml/T2_primary`, `T2_invalid_leak` | run T-2 (superseded) and its leakage control |
| `data_ml/5bR`, `5bR_t35`, `results_T5_*.json`, `dataset_*.npz`, `manifest_*.json` | stage 5b/5c (T5 target) runs and stage-5 intermediate datasets |
| `models/8f68770d…`, `a8cd604e…` | T3 RF and XGB (`thesis-T3-primary-rf`, `-xgb`) |
| `models/21551fa…`, `612b070…`, `1ae4630…` | stage5c robustness LR, RF, XGB |

`eba_archive_t3` stays read-only. Its `ml_model` rows 1, 2, 3, 5, 6 (artifact sha256 `21551fa…`, `612b070…`, `1ae4630…`, `8f68770d…`,
`a8cd604e…`) now resolve to the archive tarball above (`models/<sha>/model.bin`), no longer to `prod/eba_storage/models/`;
row 4 (the reference model) still resolves there and in `data/ml/reference/`.

## Deleted (regenerable)
`storage_test/` (2.1 GB test copies of raw files, recreated by the tests), every `__pycache__/` outside `.venv`, `.pytest_cache/`.

## Paths changed
`data/ml/T3_primary` -> `data/ml/reference` in: `test_thesis_hypotheses.py`, `pytest.ini` and `tests/conftest.py` (thesis marker),
`registry.py` defaults, `scripts/hypotheses/main.py`, `scripts/ml/{r1_margin_grid,update_model_cards,compare_runs}.py`, `scripts/README.md`.
The stage-5 T5 default of `registry.import_thesis_experiment` and `scripts/figures/figures.py` (F8-F12) now stop with an error naming
the archive. `.gitignore`: `data/ml/*` except `README.md`, `reference/`, `T7_final/`.

## Figures F8-F12
They are drawn from the archived T5 results (stage 5b/5c). Their outputs stay in `docs/figures/`; only `PROGRESS.md` and
`scripts/README.md` mention them, no other doc embeds them (a thesis chapter outside this repository may).
