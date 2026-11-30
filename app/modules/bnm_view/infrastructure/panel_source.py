"""The BNM panel (database eba_bnm) through a read-only connection and the single panel reader."""
from __future__ import annotations

import os
from urllib.parse import urlparse

import psycopg2

from app.core.panel_reader import load_panel
from app.modules.bnm_view.domain.model import BnmUnavailable, quarter_of

ENV_URL = "BNM_DATABASE_URL"
REFUSED_DATABASES = frozenset({"eba", "eba_archive_t3", "eba_prepared"})     # the EBA data are never read through this module
FIELDS = ("cet1_ratio", "tier1_ratio", "total_capital_ratio", "npl_ratio", "leverage_ratio")


def bnm_database_url() -> str:
    """BNM_DATABASE_URL, or BnmUnavailable when it is unset or names an EBA database."""
    url = os.environ.get(ENV_URL, "").strip()
    if not url:
        raise BnmUnavailable("BNM_DATABASE_URL is not configured")
    if urlparse(url).path.lstrip("/").lower() in REFUSED_DATABASES:
        raise BnmUnavailable("BNM_DATABASE_URL names an EBA database; the BNM view only reads the BNM database")
    return url


class PanelSource:
    """Rows of the BNM panel by bank LEI (synthetic ids). One short read-only connection per call."""

    def __init__(self, url: str) -> None:
        self.url = url

    def rows_by_lei(self) -> dict[str, list[dict]]:
        try:
            conn = psycopg2.connect(self.url, options="-c default_transaction_read_only=on", connect_timeout=5)
        except psycopg2.Error as exc:
            raise BnmUnavailable("cannot connect to the BNM database") from exc
        try:
            conn.set_session(readonly=True, autocommit=True)
            with conn.cursor() as cur:
                cur.execute("SELECT bank_id, btrim(lei) FROM bank")
                lei_of = dict(cur.fetchall())
                panel = load_panel(cur).rows
        except psycopg2.Error as exc:
            raise BnmUnavailable("cannot read the BNM panel") from exc
        finally:
            conn.close()
        out: dict[str, list[dict]] = {}
        for row in panel:
            period = row["period"]
            out.setdefault(lei_of[row["bank_id"]], []).append(
                {"period": quarter_of(period.year, period.month), **{f: row[f] for f in FIELDS}})
        for rows in out.values():
            rows.sort(key=lambda r: r["period"])
        return out
