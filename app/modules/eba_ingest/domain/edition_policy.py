"""Which edition labels may enter which database (DAT-01). Pure functions: the allowlist and the database's jurisdiction come in as arguments."""
from __future__ import annotations

from collections.abc import Mapping

from app.modules.eba_ingest.domain.exceptions import (
    ForeignVersionSupersede,
    JurisdictionMismatch,
    UnknownEdition,
)

Allowlist = Mapping[str, frozenset[str]]       # jurisdiction -> allowed edition labels


def family_of(label: str | None, allowlist: Allowlist) -> str | None:
    """The jurisdiction a label belongs to, None when the label is missing or in no list."""
    return next((name for name, labels in allowlist.items() if label is not None and label in labels), None)     # exact match: no blanks, no case folding


def check_known(label: str | None, allowlist: Allowlist) -> str:
    """The label itself, or UnknownEdition."""
    if not label or not label.strip():
        raise UnknownEdition("an edition label is required to load data (known: " + ", ".join(sorted(name for names in allowlist.values() for name in names)) + ")")
    if family_of(label, allowlist) is None:
        raise UnknownEdition(f"edition {label!r} is not in the allowlist of config/editions.yaml")
    return label


def check_for_database(label: str | None, allowlist: Allowlist, database_jurisdiction: str) -> str:
    """The label when it is known and belongs to this database's jurisdiction; UnknownEdition or JurisdictionMismatch otherwise."""
    label = check_known(label, allowlist)
    family = family_of(label, allowlist)
    if family != database_jurisdiction:
        raise JurisdictionMismatch(f"edition {label!r} is a {family} edition; this database is configured for {database_jurisdiction} data "
                                   f"(EBA_JURISDICTION={database_jurisdiction})")
    return label


def check_supersede(new_edition: str | None, old_edition: str | None, allowlist: Allowlist) -> None:
    """A load may replace an active version only when both editions are known and of the same jurisdiction."""
    new_family, old_family = family_of(new_edition, allowlist), family_of(old_edition, allowlist)
    if new_family is None or old_family is None or new_family != old_family:
        raise ForeignVersionSupersede(f"the load of edition {new_edition!r} ({new_family or 'unknown'}) would deactivate an active version of "
                                      f"edition {old_edition!r} ({old_family or 'unknown'}); only a reload of the same edition "
                                      f"(--replace-loaded with a reason) may replace a version")
