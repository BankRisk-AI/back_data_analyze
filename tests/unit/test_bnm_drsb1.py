"""BNM DRSB1 reader: label normalisation, the LCR key, forward-filled periods."""
import pytest

from scripts.bnm import drsb1


@pytest.mark.parametrize("raw, label, threshold", [
    ("\xa0\xa0\xa0Suficienta capitalului ponderat la risc (≥ 16%)", "Suficienta capitalului ponderat la risc", "(≥16%)"),
    ("Rata fondurilor proprii totale (≥ 10%)", "Rata fondurilor proprii totale", "(≥10%)"),
    ("Rentabilitatea capitalului (ROE) ⁹", "Rentabilitatea capitalului (ROE)", ""),
    ("Indicatorul de acoperire a necesarului de lichiditate 14¹", "Indicatorul de acoperire a necesarului de lichiditate", ""),
    ("Fondurile proprii de nivel 2", "Fondurile proprii de nivel 2", ""),          # a plain trailing digit is part of the label
    ("Expunerea neta maxima / CNT ( ≤ 15%)", "Expunerea neta maxima / CNT", "(≤15%)"),
    ("Suma primelor zece datorii (suma de bază)* (≤ 30) ***", "Suma primelor zece datorii (suma de bază)", "(≤30)"),
    ("Total active pe sistemul bancar / PIB**", "Total active pe sistemul bancar / PIB", ""),
    ("\xa0\xa0 - filiale", "filiale", ""),
])
def test_normalise_label(raw, label, threshold):
    assert drsb1.normalise_label(raw) == (label, threshold)


def test_lcr_key_is_label_plus_threshold():
    old = drsb1.normalise_label("Indicatorul de acoperire a necesarului de lichiditate (LCR)")
    new = drsb1.normalise_label("Indicatorul de acoperire a necesarului de lichiditate (LCR)(≥ 100%)")
    assert old[0] == new[0] and old[1] == "" and new[1] == "(≥100%)"      # same label, told apart by the threshold only


def test_period_forward_fill_and_rows():
    grid = [[None] * 8 for _ in range(5)]
    grid[3][4], grid[3][6] = "Trimestrul 4, 2025", "Trimestrul 3, 2025"           # merged cells: first column of a block only
    grid[4] = [None, "Nr. d/o", None, "Unitatea", "total pe sectorul bancar", "Bank A", "total pe sectorul bancar", "Bank A"]
    grid.append([None, "1.1", "\xa0Capitalul social", "mil. lei", 1.0, 2.0, 3.0, 4.0])
    primary = drsb1.parse_rows(grid)
    assert primary.periods == ("2025Q4", "2025Q4", "2025Q3", "2025Q3")
    assert primary.rows[0].label == "Capitalul social" and primary.rows[0].values == (1.0, 2.0, 3.0, 4.0)
    assert primary.rows[0].excel_row == 6


def test_duplicate_key_is_an_error():
    grid = [[None] * 6 for _ in range(5)]
    grid[3][4] = "Trimestrul 1, 2015"
    grid[4] = [None, None, None, None, "total pe sectorul bancar", "Bank A"]
    grid += [[None, "1.2", "Same", "%", 1.0, 2.0], [None, "1.3", "Same", "%", 1.0, 2.0]]
    with pytest.raises(drsb1.Drsb1Error):
        drsb1.parse_rows(grid).key_index()


def test_period_helpers():
    assert drsb1.period_label("Trimestrul 3, 2025") == "2025Q3"
    assert drsb1.period_yyyymm("2015Q1") == "201503" and drsb1.period_yyyymm("2018Q4") == "201812"
    with pytest.raises(drsb1.Drsb1Error):
        drsb1.period_label("Q3 2025")
