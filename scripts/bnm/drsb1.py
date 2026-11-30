"""Reader of the BNM DRSB1 export (primary multi-bank XLSX) and the label/threshold normalisation.

Layout (Excel rows, 1-based): row 4 period headers "Trimestrul Q, YYYY" on the first column of every
block (merged cells, forward-filled here), row 5 bank name per column, data from row 6; columns:
B code, C label, D unit, data from E. Values are floats or the tokens "X" / "**".
Codes repeat across regimes, so the key of an indicator is (normalised label, threshold text), never the code.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
THRESHOLD_RE = re.compile(r"\(\s*(?:≥|≤|<|>)\s*[\d.,]+\s*%?\s*\)")
PERIOD_RE = re.compile(r"Trimestrul\s+(\d)\s*,\s*(\d{4})")
FIRST_DATA_COLUMN = 4          # 0-based index of the first data column (E)
FIRST_DATA_ROW = 6             # Excel row of the first data row


class Drsb1Error(ValueError):
    """The file does not have the documented layout."""


def normalise_label(raw: str) -> tuple[str, str]:
    """(label, threshold text): no \\xa0, footnote superscripts, footnote digits or asterisks; threshold apart.

    Footnote digits are only removed when a superscript follows them ("14¹"); a plain trailing digit is part of
    the label ("Fondurile proprii de nivel 2"). The threshold text has no spaces: "(≥16%)".
    """
    text = raw.replace("\xa0", " ")
    text = re.sub(rf"\s*\d{{1,2}}(?=[{SUPERSCRIPTS}])", " ", text)
    text = re.sub(f"[{SUPERSCRIPTS}]+", " ", text).replace("*", " ")
    found = THRESHOLD_RE.findall(text)
    threshold = re.sub(r"\s+", "", found[0]) if found else ""
    for item in found:
        text = text.replace(item, " ")
    text = re.sub(r"\s+", " ", text).strip().strip("-").strip()
    return text, threshold


def period_label(header: str) -> str:
    """'Trimestrul 3, 2025' -> '2025Q3'."""
    match = PERIOD_RE.search(header)
    if not match:
        raise Drsb1Error(f"unexpected period header: {header!r}")
    return f"{match.group(2)}Q{match.group(1)}"


def period_yyyymm(period: str) -> str:
    """'2015Q2' -> '201506' (the importer's period format: last month of the quarter)."""
    return f"{period[:4]}{int(period[5]) * 3:02d}"


def sha256_of(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class Row:
    excel_row: int
    code: str
    raw_label: str
    label: str
    threshold: str
    unit: str
    values: tuple          # one value per data column


@dataclass(frozen=True)
class Primary:
    periods: tuple         # period ('2015Q1') per data column
    banks: tuple           # bank name per data column
    rows: tuple

    def key_index(self) -> dict[tuple[str, str], Row]:
        """{(label, threshold): Row}; a duplicate key is a layout error."""
        index: dict[tuple[str, str], Row] = {}
        for row in self.rows:
            key = (row.label, row.threshold)
            if key in index:
                raise Drsb1Error(f"duplicate indicator key {key}: rows {index[key].excel_row} and {row.excel_row}")
            index[key] = row
        return index


def parse_rows(grid: list[list]) -> Primary:
    """Build a Primary from the cell grid (list of rows, 0-based)."""
    if len(grid) < FIRST_DATA_ROW or len(grid[3]) <= FIRST_DATA_COLUMN:
        raise Drsb1Error("the sheet is smaller than the documented layout")
    header, banks_row = grid[3], grid[4]
    width = len(banks_row)
    periods, current = [], None
    for column in range(FIRST_DATA_COLUMN, width):
        cell = header[column] if column < len(header) else None
        if cell:
            current = period_label(str(cell))
        if current is None:
            raise Drsb1Error("a data column has no period (first block header missing)")
        periods.append(current)
    banks = tuple(str(banks_row[c]).strip() if banks_row[c] else "" for c in range(FIRST_DATA_COLUMN, width))
    if not all(banks):
        raise Drsb1Error("a data column has no bank name")
    rows = []
    for index in range(FIRST_DATA_ROW - 1, len(grid)):
        record = grid[index]
        if len(record) < 3 or record[2] in (None, ""):
            continue
        label, threshold = normalise_label(str(record[2]))
        cells = tuple(record[c] if c < len(record) else None for c in range(FIRST_DATA_COLUMN, width))
        rows.append(Row(index + 1, str(record[1] or "").strip(), str(record[2]).replace("\xa0", ""),
                        label, threshold, str(record[3] or "").strip(), cells))
    return Primary(tuple(periods), banks, tuple(rows))


def read_primary(path: str | Path) -> Primary:
    """Read the primary XLSX (values only; formulas are never evaluated)."""
    from openpyxl import load_workbook
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        sheet.reset_dimensions()      # the export declares A1:A1; read the real extent
        grid = [list(row) for row in sheet.iter_rows(values_only=True)]
    finally:
        workbook.close()
    return parse_rows(grid)
