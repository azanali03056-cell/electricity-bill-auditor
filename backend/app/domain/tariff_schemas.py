"""Versioned tariff data schemas for electricity bill auditing.

These schemas define the data model for recording, versioning, and looking up
official electricity tariff information.  They do NOT implement tariff
calculations, populate real rates, or contain any hard-coded tariff values.

Design goals
~~~~~~~~~~~~
1. Every tariff entry must trace back to a verifiable official source document.
2. Unverified, expired, or missing tariff data is explicitly represented —
   never silently fabricated.
3. Slab ordering and date-range integrity are enforced at the schema level.
4. The module is usable by future deterministic calculation engines once
   official tariff data is loaded and verified.
"""

from __future__ import annotations

import math
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class TariffVerificationStatus(str, Enum):
    """Verification state of a tariff record or its source document."""

    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    EXPIRED = "EXPIRED"
    SUPERSEDED = "SUPERSEDED"
    MISSING = "MISSING"
    UNSUPPORTED = "UNSUPPORTED"


class TariffLookupOutcome(str, Enum):
    """Outcome of a tariff look-up request."""

    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"
    EXPIRED = "EXPIRED"
    UNSUPPORTED = "UNSUPPORTED"
    MULTIPLE_MATCHES = "MULTIPLE_MATCHES"


class ConsumerCategoryType(str, Enum):
    """Known Pakistani electricity consumer categories (A-series)."""

    DOMESTIC = "DOMESTIC"               # A-1
    COMMERCIAL = "COMMERCIAL"           # A-2
    INDUSTRIAL = "INDUSTRIAL"           # B / C series
    AGRICULTURAL = "AGRICULTURAL"       # AG series
    BULK_SUPPLY = "BULK_SUPPLY"
    OTHER = "OTHER"
    UNSUPPORTED = "UNSUPPORTED"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_finite_decimal(value: Any) -> Decimal | None:
    """Parse a finite Decimal; reject booleans and NaN/Inf."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Numeric field must not be a boolean.")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Invalid numeric value.") from exc
    if not dec.is_finite():
        raise ValueError("Numeric value must be finite.")
    return dec


def _validate_optional_text(value: Any) -> str | None:
    """Strip and normalise optional text; return None for blanks."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Text field must be a string.")
    cleaned = value.strip()
    return cleaned if cleaned else None


# ---------------------------------------------------------------------------
# Source metadata
# ---------------------------------------------------------------------------


class TariffSource(BaseModel):
    """Metadata for an official tariff source document.

    Every field that cannot be verified from the actual document must remain
    ``None``.  Source URLs that have not been accessed are recorded with
    ``verification_status = UNVERIFIED``.
    """

    model_config = ConfigDict(extra="forbid")

    source_organization: str
    document_title: str
    official_url: str | None = None
    document_date: date | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    superseded_by: str | None = None
    consumer_category: str | None = None
    applicable_provider: str | None = None
    tariff_type: str | None = None
    relevant_section: str | None = None
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED
    verification_date: date | None = None
    verified_by: str | None = None
    limitations: list[str] = Field(default_factory=list)

    @field_validator(
        "source_organization",
        "document_title",
        mode="before",
    )
    @classmethod
    def check_required_text(cls, value: Any) -> str:
        if value is None:
            raise ValueError("This field is required and cannot be null.")
        if not isinstance(value, str):
            raise ValueError("Text field must be a string.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field is required and cannot be blank.")
        return cleaned

    @field_validator(
        "official_url",
        "superseded_by",
        "consumer_category",
        "applicable_provider",
        "tariff_type",
        "relevant_section",
        "verified_by",
        mode="before",
    )
    @classmethod
    def check_optional_text(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @model_validator(mode="after")
    def validate_date_range(self) -> "TariffSource":
        if (
            self.effective_date is not None
            and self.expiry_date is not None
            and self.expiry_date < self.effective_date
        ):
            raise ValueError(
                f"expiry_date ({self.expiry_date}) cannot be earlier than "
                f"effective_date ({self.effective_date})."
            )
        if self.verification_status == TariffVerificationStatus.VERIFIED:
            if self.verification_date is None:
                raise ValueError(
                    "A VERIFIED source must have a verification_date."
                )
            if self.verified_by is None:
                raise ValueError(
                    "A VERIFIED source must record who performed the verification (verified_by)."
                )
        return self


# ---------------------------------------------------------------------------
# Tariff slab
# ---------------------------------------------------------------------------


class TariffSlab(BaseModel):
    """A single consumption slab within a tariff schedule.

    Rates are stored as Decimal for exactness.  ``None`` means the rate is
    unknown/unverified and must NOT be used in calculations.
    """

    model_config = ConfigDict(extra="forbid")

    slab_number: int = Field(ge=1)
    min_units: int = Field(ge=0)
    max_units: int | None = None  # None means "unlimited / no cap"
    rate_per_unit: Decimal | None = None
    rate_currency: str = "PKR"
    description: str | None = None
    is_protected: bool | None = None  # protected vs unprotected consumer

    @field_validator("rate_per_unit", mode="before")
    @classmethod
    def check_rate(cls, value: Any) -> Decimal | None:
        return _validate_finite_decimal(value)

    @field_validator("description", "rate_currency", mode="before")
    @classmethod
    def check_text(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @model_validator(mode="after")
    def validate_slab_range(self) -> "TariffSlab":
        if self.max_units is not None and self.max_units < self.min_units:
            raise ValueError(
                f"max_units ({self.max_units}) cannot be less than "
                f"min_units ({self.min_units}) in slab {self.slab_number}."
            )
        return self


# ---------------------------------------------------------------------------
# Tax / levy rule
# ---------------------------------------------------------------------------


class TaxOrLevyRule(BaseModel):
    """A single tax, duty, surcharge, or levy rule associated with a tariff.

    Rate and amount must come from an official source; ``None`` means the
    value is unverified.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    code: str | None = None
    rate_percent: Decimal | None = None
    fixed_amount: Decimal | None = None
    currency: str = "PKR"
    applies_to: str | None = None  # e.g. "energy_charges", "total"
    description: str | None = None
    source_reference: str | None = None
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED

    @field_validator("name", mode="before")
    @classmethod
    def check_name(cls, value: Any) -> str:
        if value is None:
            raise ValueError("Tax/levy name is required.")
        if not isinstance(value, str):
            raise ValueError("Tax/levy name must be a string.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Tax/levy name cannot be blank.")
        return cleaned

    @field_validator("rate_percent", "fixed_amount", mode="before")
    @classmethod
    def check_decimal(cls, value: Any) -> Decimal | None:
        return _validate_finite_decimal(value)

    @field_validator("code", "applies_to", "description", "source_reference", "currency", mode="before")
    @classmethod
    def check_text(cls, value: Any) -> str | None:
        return _validate_optional_text(value)


# ---------------------------------------------------------------------------
# Tariff entry
# ---------------------------------------------------------------------------


class TariffEntry(BaseModel):
    """A complete versioned tariff record for a specific provider, consumer
    category, and effective period.

    Entries with ``verification_status != VERIFIED`` must NOT be used for
    deterministic audit calculations that claim verified accuracy.
    """

    model_config = ConfigDict(extra="forbid")

    tariff_id: str
    provider: str
    consumer_category: str
    consumer_category_type: ConsumerCategoryType = ConsumerCategoryType.UNSUPPORTED
    tariff_classification: str | None = None  # e.g. "A-1(a)", "A-1(b)"
    effective_start: date
    effective_end: date | None = None
    slabs: list[TariffSlab] = Field(default_factory=list)
    fixed_charge_per_kw: Decimal | None = None
    minimum_charge: Decimal | None = None
    taxes_and_levies: list[TaxOrLevyRule] = Field(default_factory=list)
    source: TariffSource
    dataset_version: str | None = None
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED
    notes: list[str] = Field(default_factory=list)

    @field_validator("tariff_id", "provider", "consumer_category", mode="before")
    @classmethod
    def check_required_strings(cls, value: Any) -> str:
        if value is None:
            raise ValueError("This field is required.")
        if not isinstance(value, str):
            raise ValueError("Text field must be a string.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("tariff_classification", "dataset_version", mode="before")
    @classmethod
    def check_optional_strings(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @field_validator("fixed_charge_per_kw", "minimum_charge", mode="before")
    @classmethod
    def check_decimal(cls, value: Any) -> Decimal | None:
        return _validate_finite_decimal(value)

    @model_validator(mode="after")
    def validate_tariff_entry(self) -> "TariffEntry":
        # Date range integrity
        if (
            self.effective_end is not None
            and self.effective_end < self.effective_start
        ):
            raise ValueError(
                f"effective_end ({self.effective_end}) cannot be earlier than "
                f"effective_start ({self.effective_start})."
            )

        # Slab ordering: slab_number must be contiguous from 1 and
        # min_units must be non-decreasing.
        if self.slabs:
            prev_max: int | None = None
            for idx, slab in enumerate(self.slabs):
                expected_number = idx + 1
                if slab.slab_number != expected_number:
                    raise ValueError(
                        f"Slab numbers must be contiguous starting from 1; "
                        f"expected {expected_number}, got {slab.slab_number}."
                    )
                if prev_max is not None and slab.min_units < prev_max:
                    raise ValueError(
                        f"Slab {slab.slab_number} min_units ({slab.min_units}) "
                        f"overlaps with previous slab max_units ({prev_max})."
                    )
                prev_max = slab.max_units

        # Verified entries require a verified source
        if self.verification_status == TariffVerificationStatus.VERIFIED:
            if self.source.verification_status != TariffVerificationStatus.VERIFIED:
                raise ValueError(
                    "A VERIFIED tariff entry requires a VERIFIED source document."
                )

        return self

    def is_effective_on(self, check_date: date) -> bool:
        """Return True if this tariff entry covers the given date."""
        if check_date < self.effective_start:
            return False
        if self.effective_end is not None and check_date > self.effective_end:
            return False
        return True

    def is_verified_for_calculation(self) -> bool:
        """Return True only if the entry and its source are both VERIFIED."""
        return (
            self.verification_status == TariffVerificationStatus.VERIFIED
            and self.source.verification_status == TariffVerificationStatus.VERIFIED
        )


# ---------------------------------------------------------------------------
# Tariff dataset
# ---------------------------------------------------------------------------


class TariffDataset(BaseModel):
    """A collection of tariff entries forming a versioned dataset.

    The dataset version tracks the overall state of tariff data the system
    has loaded.  An empty dataset is valid — it simply means no tariffs have
    been verified yet.
    """

    model_config = ConfigDict(extra="forbid")

    dataset_version: str
    description: str | None = None
    last_updated: date | None = None
    entries: list[TariffEntry] = Field(default_factory=list)

    @field_validator("dataset_version", mode="before")
    @classmethod
    def check_version(cls, value: Any) -> str:
        if value is None:
            raise ValueError("dataset_version is required.")
        if not isinstance(value, str):
            raise ValueError("dataset_version must be a string.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("dataset_version cannot be blank.")
        return cleaned

    @field_validator("description", mode="before")
    @classmethod
    def check_description(cls, value: Any) -> str | None:
        return _validate_optional_text(value)


# ---------------------------------------------------------------------------
# Tariff look-up result
# ---------------------------------------------------------------------------


class TariffLookupResult(BaseModel):
    """Result of searching the tariff dataset for applicable tariff data.

    ``outcome`` is always explicit: FOUND, NOT_FOUND, EXPIRED, UNSUPPORTED,
    or MULTIPLE_MATCHES.  When no matching tariff exists, ``entry`` is None.
    """

    model_config = ConfigDict(extra="forbid")

    outcome: TariffLookupOutcome
    entry: TariffEntry | None = None
    message: str
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_outcome_consistency(self) -> "TariffLookupResult":
        if self.outcome == TariffLookupOutcome.FOUND and self.entry is None:
            raise ValueError(
                "A FOUND lookup result must include the matched tariff entry."
            )
        if self.outcome != TariffLookupOutcome.FOUND and self.entry is not None:
            raise ValueError(
                f"A {self.outcome.value} lookup result must not include a tariff entry."
            )
        return self


# ---------------------------------------------------------------------------
# Tariff look-up (pure function — no calculation)
# ---------------------------------------------------------------------------


def lookup_tariff(
    dataset: TariffDataset,
    *,
    provider: str,
    consumer_category: str,
    billing_date: date,
    tariff_classification: str | None = None,
) -> TariffLookupResult:
    """Find an applicable tariff entry in the dataset.

    This function performs look-up only.  It does NOT calculate charges,
    apply slabs, or return monetary values.  Callers must still check
    ``entry.is_verified_for_calculation()`` before using rates.
    """
    provider_norm = provider.strip().upper()
    category_norm = consumer_category.strip().upper()
    class_norm = tariff_classification.strip().upper() if tariff_classification else None

    matches: list[TariffEntry] = []
    expired: list[TariffEntry] = []

    for entry in dataset.entries:
        if entry.provider.strip().upper() != provider_norm:
            continue
        if entry.consumer_category.strip().upper() != category_norm:
            continue
        if class_norm is not None and entry.tariff_classification:
            if entry.tariff_classification.strip().upper() != class_norm:
                continue

        if entry.is_effective_on(billing_date):
            matches.append(entry)
        elif (
            entry.effective_end is not None
            and billing_date > entry.effective_end
        ):
            expired.append(entry)

    if len(matches) == 1:
        return TariffLookupResult(
            outcome=TariffLookupOutcome.FOUND,
            entry=matches[0],
            message=(
                f"Found applicable tariff entry '{matches[0].tariff_id}' "
                f"for {provider_norm} / {category_norm} effective on {billing_date}."
            ),
        )

    if len(matches) > 1:
        ids = [m.tariff_id for m in matches]
        return TariffLookupResult(
            outcome=TariffLookupOutcome.MULTIPLE_MATCHES,
            message=(
                f"Multiple tariff entries match {provider_norm} / {category_norm} "
                f"on {billing_date}: {ids}. Manual disambiguation required."
            ),
            limitations=[
                "Automatic tariff selection is not supported when multiple entries match."
            ],
        )

    if expired:
        most_recent = max(expired, key=lambda e: e.effective_end or date.min)
        return TariffLookupResult(
            outcome=TariffLookupOutcome.EXPIRED,
            message=(
                f"No current tariff for {provider_norm} / {category_norm} on {billing_date}. "
                f"Most recent expired entry '{most_recent.tariff_id}' ended "
                f"{most_recent.effective_end}."
            ),
            limitations=[
                "Expired tariffs are not applied; an updated notification is required."
            ],
        )

    return TariffLookupResult(
        outcome=TariffLookupOutcome.NOT_FOUND,
        message=(
            f"No tariff entry found for provider='{provider_norm}', "
            f"consumer_category='{category_norm}', billing_date={billing_date}."
        ),
        limitations=[
            "Tariff data for this combination has not been loaded into the dataset."
        ],
    )
