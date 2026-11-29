"""Bank identity rules of the load (AUD-5). Pure functions: no database access.

Rule 1, which bank a source LEI belongs to, decided from the files of the edition being loaded only:
  a. the LEI is a current LEI in the edition's own TR_Metadata, or the edition says nothing about it: it is the bank
     with that LEI (exact match first; an unknown LEI becomes a new bank);
  b. otherwise, when the edition's own metadata lists the LEI in the history of exactly one bank, the facts belong to
     that bank;
  c. when it lists it in the history of several banks the load is refused and logged (AmbiguousBankIdentity), nothing
     is guessed.
  Why only the edition's own metadata: a lookup in the banks and histories already in the database depends on which
  editions were loaded before (edition 2016 has no TR_Metadata; 15 of its LEIs are the history of a bank in other
  editions, docs/audit/AUD-5_bank_identity.md), so the same files would give different facts in different import orders.
  History declared in another edition stays evidence on the bank; joining two LEIs into one entity is the owner's
  crosswalk (config/bank_crosswalk.yaml).
Rule 2, bank metadata (name, country, finrep_reported): the newest edition that has the bank decides; an older edition
  never overwrites it; a reload of the same edition rewrites the same values. `previous_leis` only grow (sorted union);
  no bank is merged into another at ingest.
Neither rule looks at the order in which editions were imported.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from app.modules.eba_ingest.domain.exceptions import LoadError

# Oldest to newest. Labels outside the list (test fixtures) rank after the known ones, alphabetically.
EDITION_ORDER = ("2015", "2016", "2017", "2018", "2019", "2020S", "2020A",
                 "2021", "2022", "2023", "2024", "2025")


def edition_rank(label: str | None) -> tuple[int, str]:
    """Sortable position of an edition label; None (no metadata yet) is older than every edition."""
    if not label:
        return (-1, "")
    return (EDITION_ORDER.index(label), "") if label in EDITION_ORDER else (len(EDITION_ORDER), label)


class AmbiguousBankIdentity(LoadError):
    """A source LEI is in the history of several banks of the edition and is not a current LEI there."""

    kind = "ambiguous-bank-identity"
    title = "Bank identity is ambiguous"

    def __init__(self, ambiguities: Mapping[str, list[str]]):
        self.ambiguities = {lei: sorted(banks) for lei, banks in sorted(ambiguities.items())}
        shown = "; ".join(f"{lei} in the history of {', '.join(banks)}" for lei, banks in self.ambiguities.items())
        super().__init__(f"ambiguous-bank-identity: {shown}; no facts inserted")


@dataclass(frozen=True)
class BankMetadata:
    name: str | None
    country_code: str | None
    finrep_reported: bool | None
    previous_leis: tuple[str, ...]
    metadata_edition: str | None


def merge_metadata(existing: BankMetadata | None, incoming: BankMetadata) -> BankMetadata:
    """Result of reading one edition's metadata row for a bank (rule 2). `incoming.metadata_edition` is that edition."""
    if existing is None:
        return incoming
    history = tuple(sorted(set(existing.previous_leis) | set(incoming.previous_leis)))
    legacy_protected = existing.metadata_edition is None and existing.name is not None   # provenance unknown: keep
    if legacy_protected or edition_rank(incoming.metadata_edition) < edition_rank(existing.metadata_edition):
        return BankMetadata(existing.name, existing.country_code, existing.finrep_reported, history,
                            existing.metadata_edition)
    return BankMetadata(incoming.name or existing.name, incoming.country_code or existing.country_code,
                        incoming.finrep_reported if incoming.finrep_reported is not None else existing.finrep_reported,
                        history, incoming.metadata_edition)


def resolve_leis(source_leis: Iterable[str], edition_current: Iterable[str],
                 edition_history: Mapping[str, Iterable[str]]) -> dict[str, str]:
    """Rule 1. `edition_current`: current LEIs of the edition's metadata; `edition_history`: LEI -> LEIs of the banks of
    the same metadata that list it in their history. Returns {source LEI: LEI of the bank it belongs to}."""
    current = set(edition_current)
    owner: dict[str, str] = {}
    ambiguous: dict[str, list[str]] = {}
    for lei in sorted(set(source_leis)):
        candidates = sorted(set(edition_history.get(lei, ())) - {lei})
        if lei in current or not candidates:
            owner[lei] = lei
        elif len(candidates) == 1:
            owner[lei] = candidates[0]
        else:
            ambiguous[lei] = candidates
    if ambiguous:
        raise AmbiguousBankIdentity(ambiguous)
    return owner
