# data/ml

Only the reference model lives here.

- `reference/`: the reference model `thesis-T3-primary-lr` (design T3) and the files that prove its reported numbers.
  See `reference/README.md`.
- `T7_final/`: T-7 revised design (post-hoc) on the rebuilt `eba`: one selected model (XGB), model card, labelled dataset, results and hypotheses. Not the pre-specified result; see `T7_final/README.md`.
- Everything else produced before (T2, T3 sensitivity and check runs, R1 golden, stage 5b/5c runs, T5 results, stage-5
  datasets, the other registry models) is archived outside the repository:
  `/home/enigma/backups/ml_archive_20261129_143841.tar.gz`
  (sha256 `6689dcf897ca28887341d7f082af736ffc55d59999da6dc2832dcc0479aaf62b`; inside it `MANIFEST.sha256`, also next to it as
  `ml_archive_20261129_143841.manifest.sha256`). Inventory: `docs/ml/MODEL_INVENTORY.md`.
- git: this folder is ignored except `README.md`, `reference/` and `T7_final/` (see `.gitignore`).
