"""T-7 dataset (revised design, post-hoc): label, features and identity from scripts/analyses.

Nothing is re-implemented: labels come from `scripts.analyses.events.label_rows` (RECOMMENDED spec), features from
`scripts.analyses.features.build_features`, the split dates from `scripts.analyses.dataset`.
The economic bank (`unit`) is the approved crosswalk group, else the bank_id (CW-2).
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from app.core.panel_reader import INDICATORS, continuity_keys, load_panel
from scripts.analyses.dataset import TEST_END, TEST_START, TRAIN_END
from scripts.analyses.draw_graph import DEFAULT_INDICATORS
from scripts.analyses.events import RECOMMENDED, LabelSpec, episode_starts, label_rows, unit, unit_sort_key
from scripts.analyses.features import build_features
from scripts.analyses.panel_data import _read_only_cursor
from scripts.analyses.validity import FINAL

DESIGN = "T-7 revised design (post-hoc)"
FEATURES: tuple[str, ...] = tuple(FINAL)                       # 7 features, point in time
RAW_LEVELS: tuple[str, ...] = tuple(f"{i}:raw" for i in DEFAULT_INDICATORS)   # baseline: the 11 levels
CHECKPOINT = {"labelled": 2099, "event_rows": 88, "episodes": 49, "banks_with_episode": 37,
              "e4_rows": 23, "test_rows": 529, "test_events": 21}


def key(feature: str) -> tuple[str, str]:
    """'npl_ratio:rank' -> ('npl_ratio', 'rank')."""
    indicator, variant = feature.split(":")
    return indicator, variant


@dataclass
class Panel:
    """Non-specialist panel rows plus the provenance of the production panel."""
    rows: list[dict]
    panel_hash: str                      # hash of the whole active panel (all rows, as the ML pipeline defines it)
    n_rows_all: int


def load_panel_rows() -> Panel:
    """Read the active panel of `eba` (read-only session) and attach the economic bank to every row."""
    with _read_only_cursor() as cur:
        keys = continuity_keys(cur)
        data = load_panel(cur)
    for row in data.rows:
        row["unit"] = keys.get(row["bank_id"], str(row["bank_id"]))
    rows = [r for r in data.rows if not r["is_specialist"]]
    return Panel(rows=rows, panel_hash=data.panel_hash, n_rows_all=len(data.rows))


@dataclass
class Data:
    """Labelled semiannual dataset. `items` = label_rows output for all June/December rows."""
    rows: list[dict]
    items: list[dict]
    info: dict
    features: dict
    spec: LabelSpec = RECOMMENDED
    extra: dict = field(default_factory=dict)

    def labelled(self) -> list[dict]:
        """Items with a known event label."""
        return [i for i in self.items if i["event"] is not None]

    def train(self) -> list[dict]:
        return [i for i in self.labelled() if i["period"] <= TRAIN_END]

    def test(self) -> list[dict]:
        return [i for i in self.labelled() if TEST_START <= i["period"] <= TEST_END]


def build_data(rows: list[dict], spec: LabelSpec = RECOMMENDED) -> Data:
    """Labels (same code as the analysis) and all candidate features of the panel rows."""
    items, info = label_rows(rows, True, spec)
    return Data(rows=rows, items=items, info=info, features=build_features(rows))


def matrix(data: Data, group: list[dict], names: tuple[str, ...] = FEATURES) -> np.ndarray:
    """Feature matrix (NaN = missing); one row per item, columns in the order of `names`."""
    out = np.full((len(group), len(names)), np.nan)
    keys = [key(n) for n in names]
    for r, item in enumerate(group):
        values = data.features.get((item["bank_id"], item["period"]), {})
        for c, k in enumerate(keys):
            v = values.get(k)
            if v is not None:
                out[r, c] = v
    return out


def target(group: list[dict]) -> np.ndarray:
    return np.array([bool(i["event"]) for i in group], dtype=int)


def checkpoint_numbers(data: Data) -> dict:
    """The numbers the analysis reports, recomputed on the T-7 dataset."""
    known = data.labelled()
    events = [i for i in known if i["event"]]
    starts = episode_starts(data.items)
    test = data.test()
    return {"labelled": len(known), "event_rows": len(events), "episodes": len(starts),
            "banks_with_episode": len({unit(i) for i in starts}),
            "e4_rows": sum(1 for i in data.items if i["e4"]),
            "test_rows": len(test), "test_events": sum(1 for i in test if i["event"]),
            "train_rows": len(data.train()), "train_events": sum(1 for i in data.train() if i["event"]),
            "cutoffs": {k: data.info[k] for k in ("cet1_fall", "npl_rise")},
            "scope_dropped": data.info["scope_dropped"], "label": data.info["label"]}


def bank_overlap(train: list[dict], test: list[dict]) -> dict:
    a, b = {unit(i) for i in train}, {unit(i) for i in test}
    return {"train_banks": len(a), "test_banks": len(b), "both": len(a & b),
            "only_train": len(a - b), "only_test": len(b - a)}


def cv_groups(units: set, n_groups: int, seed: int) -> dict:
    """Economic bank -> CV group (fixed permutation of the sorted units)."""
    ordered = sorted(units, key=unit_sort_key)
    order = np.random.default_rng(seed).permutation(len(ordered))
    return {ordered[j]: int(pos % n_groups) for pos, j in enumerate(order)}


def manifest_hash(data_rows: list[dict]) -> str:
    return hashlib.sha256("\n".join(repr(r) for r in data_rows).encode()).hexdigest()
