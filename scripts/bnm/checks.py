"""Helpers of the descriptive checks: threshold text to fraction, overlap resolution, unit check."""
from __future__ import annotations

import re
import statistics

THRESHOLD_VALUE = re.compile(r"\((?P<op>≥|≤|<|>)(?P<num>[\d.,]+)(?P<pct>%?)\)")


def threshold_fraction(text: str) -> float | None:
    """'(≤30)' and '(≤30%)' -> 0.30: the file expresses every concentration/LCR limit in percent, with or without the sign."""
    match = THRESHOLD_VALUE.fullmatch(text)
    return float(match["num"].replace(",", ".")) / 100.0 if match else None


def is_superseded(item_id: str, period: str, items: list[dict]) -> bool:
    """True when `period` lies in the overlap of this definition with a newer one of the same concept."""
    me = next(i for i in items if i["id"] == item_id)
    for other in items:
        if other["concept"] == me["concept"] and str(other["window"]["first"]) > str(me["window"]["first"]):
            if str(other["window"]["first"]) <= period <= str(me["window"]["last"]):
                return True
    return False


def scale_summary(raw_values: list[float]) -> dict:
    """min / median / max of the raw source values (percent points)."""
    return {"min": min(raw_values), "median": statistics.median(raw_values), "max": max(raw_values)}
