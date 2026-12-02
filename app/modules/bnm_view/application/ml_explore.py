"""Query of the BNM-ML exploratory scores for one bank (read-only; the data come from the verified, cached run files)."""
from __future__ import annotations

from collections.abc import Callable

import yaml

from app.core.config.settings import PROJECT_ROOT
from app.core.exceptions import NotFoundError
from app.modules.bnm_view.domain.model import ML_EXPLORE_LABEL, BnmNoData
from app.modules.bnm_view.infrastructure.ml_explore_files import MlExploreData, cached


class MlExplore:
    def __init__(self, loader: Callable[[], MlExploreData], bank_ids: set[str] | None = None) -> None:
        self._loader = loader
        self._bank_ids = bank_ids

    def _known(self) -> set[str]:
        if self._bank_ids is None:
            registry = yaml.safe_load((PROJECT_ROOT / "config/bnm/banks.yaml").read_text(encoding="utf-8"))
            self._bank_ids = {b["id"] for b in registry["banks"]}
        return self._bank_ids

    def bank(self, bank_id: str) -> dict:
        data = self._loader()
        if bank_id not in self._known() and bank_id not in data.scores:
            raise NotFoundError(f"unknown BNM bank {bank_id!r}")
        rows = data.scores.get(bank_id)
        if not rows:
            raise BnmNoData(f"{bank_id} has no exploratory scores")
        run = data.run
        return {"label": ML_EXPLORE_LABEL, "threshold": float(run["threshold"]["value"]), "model": run["model"]["name"], "bank_id": bank_id,
                "rows": rows, "cases": [{k: v for k, v in c.items() if k != "bank"} for c in data.cases.get(bank_id, [])],
                "run": {"model_sha256": run["model"]["sha256"], "git_head": run["git_head"]}}


def build_ml_explore() -> MlExplore:
    """Over the real run (`data/bnm/ml_explore`), read and verified once per process."""
    return MlExplore(cached)
