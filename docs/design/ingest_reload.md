# Reload of a loaded edition (`--replace-loaded`)

The importer refuses a file whose sha256 is already in a loaded import (`DuplicateFile`). A **reload** is the only,
explicit exception.

## When to use it
Only after an importer fix that changes what the same, unchanged files produce (example: AUD-3, owner exclusions applied
per file). Then rebuild the panel (`build_panel` with the registered hooks) so the panel, rules and scores follow the new
versions. Never to load changed files (those are a new edition/import) and never to repair data by hand.

    python -m scripts.data.import_data edition eba_prepared/2020S --edition 2020S --replace-loaded \
        --reason "AUD-3: owner exclusions now applied" --target prod

## Conditions (all checked in code, refused otherwise)
- The edition is named (`--edition`, equal to the `Reload` edition) and a non-empty `--reason` is given; the CLI refuses
  `--replace-loaded` without `--reason` and `--reason` without `--replace-loaded`.
- The new files are exactly the files (same names and sha256) of the newest loaded import of that edition: every file,
  unchanged. A subset, a changed file or a file loaded in another import stays refused. Without a reload nothing changes.
- The load supersedes only versions of the import it replaces: `load_executor._create_versions` is the single place that
  sets `is_active = false` on the previous version of a (year, quarter); in a reload an active version of any other import
  stops the load (`LoadError: ... would supersede`). After the reload there is one active version per period.

## What is recorded
- `decision_log` step `reload_request` on the new import (edition, reason, replaced import, file hashes).
- One `audit_log` row, action `reload_edition`, entity `import_batch`: edition, user, reason, file hashes, replaced import,
  old (superseded) and new version ids. A normal load writes none.
- Banks are matched by LEI as in every load: no bank is created or renumbered by a reload of unchanged files.
