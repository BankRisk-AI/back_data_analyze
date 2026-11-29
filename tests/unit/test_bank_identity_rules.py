"""AUD-5: bank identity rules (pure functions, no database)."""
import itertools

import pytest
from app.modules.eba_ingest.domain.bank_identity import (
    AmbiguousBankIdentity,
    BankMetadata,
    edition_rank,
    merge_metadata,
    resolve_leis,
)


def _meta(name, edition, previous=(), country="DE", finrep=True):
    return BankMetadata(name, country, finrep, tuple(previous), edition)


def test_edition_rank_follows_the_edition_order_and_puts_unknown_labels_last():
    assert edition_rank(None) < edition_rank("2015") < edition_rank("2020S") < edition_rank("2020A") < edition_rank("2025")
    assert edition_rank("2025") < edition_rank("T1") < edition_rank("T2")


def test_the_newest_edition_decides_whatever_the_order_of_reading():
    editions = {"2018": _meta("Old name", "2018", ["P1"]), "2021": _meta("Mid name", "2021", ["P2"]),
                "2025": _meta("New name", "2025", ["P1", "P3"], country="AT", finrep=False)}
    results = set()
    for order in itertools.permutations(editions):
        state = None
        for edition in order:
            state = merge_metadata(state, editions[edition])
        results.add(state)
    assert results == {BankMetadata("New name", "AT", False, ("P1", "P2", "P3"), "2025")}


def test_an_older_edition_never_overwrites_but_its_history_is_added():
    newest = _meta("Name 2025", "2025", ["B"])
    merged = merge_metadata(newest, _meta("Name 2018", "2018", ["A"], country="FR"))
    assert merged == BankMetadata("Name 2025", "DE", True, ("A", "B"), "2025")


def test_the_same_edition_again_changes_nothing():
    state = _meta("Name", "2020S", ["A", "B"])
    assert merge_metadata(state, _meta("Name", "2020S", ["B", "A"])) == state


def test_a_row_with_metadata_of_unknown_provenance_is_not_rewritten_but_a_bank_without_metadata_is_filled():
    legacy = BankMetadata("Legacy", "DE", True, (), None)
    assert merge_metadata(legacy, _meta("Older", "2015")).name == "Legacy"
    assert merge_metadata(BankMetadata(None, None, None, (), None), _meta("Filled", "2015")).name == "Filled"


def test_missing_incoming_values_do_not_erase_known_ones():
    assert merge_metadata(_meta("Name", "2018"), BankMetadata(None, None, None, (), "2020S")).name == "Name"


def test_a_current_lei_of_the_edition_is_its_own_bank_even_when_another_bank_lists_it():
    assert resolve_leis(["L"], {"L", "Y"}, {"L": ["Y"]}) == {"L": "L"}


def test_a_lei_only_in_the_edition_history_of_one_bank_belongs_to_that_bank():
    assert resolve_leis(["L", "M"], {"Y"}, {"L": ["Y"]}) == {"L": "Y", "M": "M"}


def test_a_lei_the_edition_does_not_mention_is_its_own_bank_whatever_other_editions_say():
    assert resolve_leis(["L"], set(), {}) == {"L": "L"}


def test_several_candidates_refuse_and_name_them():
    with pytest.raises(AmbiguousBankIdentity) as error:
        resolve_leis(["L"], {"Y", "Z"}, {"L": ["Y", "Z"]})
    assert error.value.ambiguities == {"L": ["Y", "Z"]}
    assert "ambiguous-bank-identity" in str(error.value)


def test_resolution_does_not_depend_on_the_order_of_the_leis():
    assert resolve_leis(["N", "M", "L", "M"], {"Y"}, {"L": ["Y"]}) == resolve_leis(["L", "M", "N"], {"Y"}, {"L": ["Y"]})
