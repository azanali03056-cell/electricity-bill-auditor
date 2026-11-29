"""Versioned tariff data schemas for electricity bill auditing.

These schemas define the data model for recording, versioning, and looking up
official electricity tariff information.  They do NOT implement tariff
calculations, populate real rates, or contain any hard-coded tariff values.

Design goals
~~~~~~~~~~~~
1. Every tariff entry must trace back to a verifiable official source document.
2. Verification stages are strictly separated: locating a PDF, inspecting it,
   verifying applicability, and independently verifying numerical values.
3. Unverified, expired, superseded, or missing tariff data is explicitly
   represented — never silently fabricated or used in calculations.
4. Slab ordering, calculation methods, fixed-charge structures, adjustments
   (FCA/QTA), tax rules, and billing-period boundaries are enforced at the
   schema level.
5. The module is usable by future deterministic calculation engines once
   official tariff data is loaded and independently verified.
"""

from __future__ import annotations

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


class VerificationStage(str, Enum):
    """Ordered verification stages distinguishing discovery from approval.

    An official PDF being located or inspected does NOT make its numerical
    values eligible for deterministic calculations.  Only ``VALUES_VERIFIED``
    qualifies a record for calculation use.
    """

    UNVERIFIED = "UNVERIFIED"
    SOURCE_LOCATED = "SOURCE_LOCATED"
    DOCUMENT_INSPECTED = "DOCUMENT_INSPECTED"
    APPLICABILITY_VERIFIED = "APPLICABILITY_VERIFIED"
    VALUES_VERIFIED = "VALUES_VERIFIED"


class TariffLookupOutcome(str, Enum):
    """Outcome of a tariff look-up request."""

    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"
    EXPIRED = "EXPIRED"
    SUPERSEDED = "SUPERSEDED"
    UNVERIFIED = "UNVERIFIED"
    UNSUPPORTED = "UNSUPPORTED"
    MULTIPLE_MATCHES = "MULTIPLE_MATCHES"
    AMBIGUOUS_PERIOD = "AMBIGUOUS_PERIOD"


class ConsumerCategoryType(str, Enum):
    """Known Pakistani electricity consumer categories (A-series and others)."""

    DOMESTIC = "DOMESTIC"               # A-1
    COMMERCIAL = "COMMERCIAL"           # A-2
    INDUSTRIAL = "INDUSTRIAL"           # B / C series
    AGRICULTURAL = "AGRICULTURAL"       # D / AG series
    BULK_SUPPLY = "BULK_SUPPLY"         # C series
    OTHER = "OTHER"
    UNSUPPORTED = "UNSUPPORTED"


class SlabCalculationMethod(str, Enum):
    """How consumption slabs are applied to billed units."""

    INCREMENTAL = "INCREMENTAL"     # Progressive marginal slabs
    TOTAL_BAND = "TOTAL_BAND"       # Entire consumption billed at the matching band rate
    UNSPECIFIED = "UNSPECIFIED"     # Not yet verified from official source


class FixedChargeBasis(str, Enum):
    """Basis on which a fixed monthly charge is assessed."""

    PER_CONNECTION_PER_MONTH = "PER_CONNECTION_PER_MONTH"
    PER_KW_PER_MONTH = "PER_KW_PER_MONTH"
    FLAT_MONTHLY = "FLAT_MONTHLY"
    CONSUMPTION_BRACKETED = "CONSUMPTION_BRACKETED"
    MINIMUM_MONTHLY_CHARGE = "MINIMUM_MONTHLY_CHARGE"


class TariffAdjustmentType(str, Enum):
    """Formally notified tariff adjustment categories separate from base rates."""

    FCA = "FCA"             # Monthly Fuel Charges Adjustment
    QTA = "QTA"             # Quarterly Tariff Adjustment
    PERIODIC = "PERIODIC"   # Other periodic adjustment
    SURCHARGE = "SURCHARGE"
    OTHER = "OTHER"


class TaxCalculationBasis(str, Enum):
    """Calculation basis for a tax, duty, or levy rule."""

    PERCENT_OF_ENERGY_CHARGES = "PERCENT_OF_ENERGY_CHARGES"
    PERCENT_OF_TAXABLE_BASE = "PERCENT_OF_TAXABLE_BASE"
    PERCENT_OF_TOTAL_BILL = "PERCENT_OF_TOTAL_BILL"
    FIXED_PER_MONTH = "FIXED_PER_MONTH"
    FIXED_PER_UNIT = "FIXED_PER_UNIT"
    UNSPECIFIED = "UNSPECIFIED"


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


def _validate_required_text(value: Any, label: str = "This field") -> str:
    """Require a non-blank string."""
    if value is None:
        raise ValueError(f"{label} is required and cannot be null.")
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string.")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{label} is required and cannot be blank.")
    return cleaned


def _validate_text_list(values: Any) -> list[str]:
    """Strip items in a string list and drop empty entries."""
    if values is None:
        return []
    if not isinstance(values, list):
        raise ValueError("Expected a list of strings.")
    cleaned: list[str] = []
    for item in values:
        if not isinstance(item, str):
            raise ValueError("List items must be strings.")
        s = item.strip()
        if s:
            cleaned.append(s)
    return cleaned


# ---------------------------------------------------------------------------
# Shared typed structures
# ---------------------------------------------------------------------------


class BillingPeriod(BaseModel):
    """Explicit inclusive date range representing a billing or consumption period."""

    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    label: str | None = None

    @field_validator("label", mode="before")
    @classmethod
    def check_label(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @model_validator(mode="after")
    def validate_period_range(self) -> "BillingPeriod":
        if self.end_date < self.start_date:
            raise ValueError(
                f"end_date ({self.end_date}) cannot be earlier than "
                f"start_date ({self.start_date})."
            )
        return self


class TariffCondition(BaseModel):
    """Typed condition or exclusion attached to a tariff, fixed charge, or tax rule."""

    model_config = ConfigDict(extra="forbid")

    field: str
    operator: str
    value: str | int | float | bool | list[str] | None = None
    description: str | None = None

    @field_validator("field", "operator", mode="before")
    @classmethod
    def check_required(cls, value: Any) -> str:
        return _validate_required_text(value)

    @field_validator("description", mode="before")
    @classmethod
    def check_description(cls, value: Any) -> str | None:
        return _validate_optional_text(value)


class CalculationEligibilityResult(BaseModel):
    """Structured result of checking whether a tariff record may be used in calculations."""

    model_config = ConfigDict(extra="forbid")

    eligible: bool
    verification_status: TariffVerificationStatus
    verification_stage: VerificationStage
    reasons: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Source metadata & dataset revision history
# ---------------------------------------------------------------------------


class TariffSource(BaseModel):
    """Metadata for an official tariff source document.

    Every field that cannot be verified from the actual document must remain
    ``None``.  Source URLs that have not been accessed are recorded with
    ``verification_status = UNVERIFIED``.
    """

    model_config = ConfigDict(extra="forbid")

    source_id: str | None = None
    source_organization: str
    document_title: str
    notification_number: str | None = None
    official_url: str | None = None
    document_date: date | None = None
    decision_date: date | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    amends: list[str] = Field(default_factory=list)
    amended_by: list[str] = Field(default_factory=list)
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: str | None = None
    consumer_category: str | None = None
    applicable_consumer_categories: list[str] = Field(default_factory=list)
    applicable_provider: str | None = None
    applicable_providers: list[str] = Field(default_factory=list)
    tariff_type: str | None = None
    relevant_section: str | None = None
    annex_reference: str | None = None
    page_references: str | None = None
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED
    verification_stage: VerificationStage | None = None
    verification_date: date | None = None
    verified_by: str | None = None
    limitations: list[str] = Field(default_factory=list)
    unresolved_conditions: list[str] = Field(default_factory=list)

    @field_validator("source_organization", "document_title", mode="before")
    @classmethod
    def check_required_text(cls, value: Any) -> str:
        return _validate_required_text(value)

    @field_validator(
        "source_id",
        "notification_number",
        "official_url",
        "superseded_by",
        "consumer_category",
        "applicable_provider",
        "tariff_type",
        "relevant_section",
        "annex_reference",
        "page_references",
        "verified_by",
        mode="before",
    )
    @classmethod
    def check_optional_text(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @field_validator(
        "amends",
        "amended_by",
        "supersedes",
        "applicable_consumer_categories",
        "applicable_providers",
        "limitations",
        "unresolved_conditions",
        mode="before",
    )
    @classmethod
    def check_lists(cls, value: Any) -> list[str]:
        return _validate_text_list(value)

    @model_validator(mode="after")
    def validate_source_integrity(self) -> "TariffSource":
        if (
            self.effective_date is not None
            and self.expiry_date is not None
            and self.expiry_date < self.effective_date
        ):
            raise ValueError(
                f"expiry_date ({self.expiry_date}) cannot be earlier than "
                f"effective_date ({self.effective_date})."
            )

        # Harmonize verification_status and verification_stage
        if self.verification_status == TariffVerificationStatus.VERIFIED:
            if self.verification_stage is None:
                self.verification_stage = VerificationStage.VALUES_VERIFIED
            elif self.verification_stage != VerificationStage.VALUES_VERIFIED:
                raise ValueError(
                    "A VERIFIED source requires verification_stage=VALUES_VERIFIED."
                )
        elif self.verification_stage is None:
            self.verification_stage = VerificationStage.UNVERIFIED

        if (
            self.verification_status == TariffVerificationStatus.VERIFIED
            or self.verification_stage == VerificationStage.VALUES_VERIFIED
        ):
            if self.verification_date is None:
                raise ValueError(
                    "A VERIFIED source must have a verification_date."
                )
            if self.verified_by is None:
                raise ValueError(
                    "A VERIFIED source must record who performed the verification (verified_by)."
                )
        return self


class DatasetRevision(BaseModel):
    """A single versioned revision entry in a TariffDataset's history."""

    model_config = ConfigDict(extra="forbid")

    version: str
    revision_date: date
    author: str | None = None
    summary: str
    source_ids: list[str] = Field(default_factory=list)

    @field_validator("version", "summary", mode="before")
    @classmethod
    def check_required(cls, value: Any) -> str:
        return _validate_required_text(value)

    @field_validator("author", mode="before")
    @classmethod
    def check_author(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @field_validator("source_ids", mode="before")
    @classmethod
    def check_sources(cls, value: Any) -> list[str]:
        return _validate_text_list(value)


# ---------------------------------------------------------------------------
# Tariff slab & fixed charges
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
    lifeline_eligible: bool | None = None
    slab_application_method: SlabCalculationMethod | None = None
    sanctioned_load_min_kw: Decimal | None = None
    sanctioned_load_max_kw: Decimal | None = None

    @field_validator("rate_per_unit", "sanctioned_load_min_kw", "sanctioned_load_max_kw", mode="before")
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
        if (
            self.sanctioned_load_min_kw is not None
            and self.sanctioned_load_max_kw is not None
            and self.sanctioned_load_max_kw < self.sanctioned_load_min_kw
        ):
            raise ValueError(
                "sanctioned_load_max_kw cannot be less than sanctioned_load_min_kw."
            )
        return self


class FixedChargeRule(BaseModel):
    """Typed fixed-charge rule supporting per-connection, per-kW, flat,
    consumption-bracketed, and minimum monthly charge structures.
    """

    model_config = ConfigDict(extra="forbid")

    rule_id: str | None = None
    basis: FixedChargeBasis
    amount: Decimal | None = None
    currency: str = "PKR"
    effective_start: date | None = None
    effective_end: date | None = None
    min_units: int | None = Field(default=None, ge=0)
    max_units: int | None = Field(default=None, ge=0)
    min_sanctioned_load_kw: Decimal | None = None
    max_sanctioned_load_kw: Decimal | None = None
    requires_mdi_or_load_max: bool = False
    phase: str | None = None
    eligibility_conditions: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    source_reference: str | None = None
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED
    verification_stage: VerificationStage = VerificationStage.UNVERIFIED

    @field_validator("amount", "min_sanctioned_load_kw", "max_sanctioned_load_kw", mode="before")
    @classmethod
    def check_decimal(cls, value: Any) -> Decimal | None:
        return _validate_finite_decimal(value)

    @field_validator("rule_id", "currency", "phase", "source_reference", mode="before")
    @classmethod
    def check_text(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @field_validator("eligibility_conditions", "exclusions", mode="before")
    @classmethod
    def check_lists(cls, value: Any) -> list[str]:
        return _validate_text_list(value)

    @model_validator(mode="after")
    def validate_fixed_charge(self) -> "FixedChargeRule":
        if (
            self.effective_start is not None
            and self.effective_end is not None
            and self.effective_end < self.effective_start
        ):
            raise ValueError(
                f"effective_end ({self.effective_end}) cannot be earlier than "
                f"effective_start ({self.effective_start})."
            )
        if (
            self.min_units is not None
            and self.max_units is not None
            and self.max_units < self.min_units
        ):
            raise ValueError(
                f"max_units ({self.max_units}) cannot be less than min_units ({self.min_units})."
            )
        if (
            self.min_sanctioned_load_kw is not None
            and self.max_sanctioned_load_kw is not None
            and self.max_sanctioned_load_kw < self.min_sanctioned_load_kw
        ):
            raise ValueError(
                "max_sanctioned_load_kw cannot be less than min_sanctioned_load_kw."
            )
        if (
            self.verification_status == TariffVerificationStatus.VERIFIED
            and self.verification_stage != VerificationStage.VALUES_VERIFIED
        ):
            if self.verification_stage == VerificationStage.UNVERIFIED:
                self.verification_stage = VerificationStage.VALUES_VERIFIED
            else:
                raise ValueError(
                    "A VERIFIED FixedChargeRule requires verification_stage=VALUES_VERIFIED."
                )
        return self


# ---------------------------------------------------------------------------
# Separate periodic adjustment schedules (FCA, QTA, etc.)
# ---------------------------------------------------------------------------


class TariffAdjustmentSchedule(BaseModel):
    """Separate schedule for FCA, QTA, or other periodic adjustments.

    Allows the consumption period (e.g. September 2026) and the billing period
    (e.g. November 2026) to differ, and keeps adjustments distinct from base rates.
    """

    model_config = ConfigDict(extra="forbid")

    adjustment_id: str
    adjustment_type: TariffAdjustmentType
    title: str
    rate_per_unit: Decimal | None = None
    rate_unit: str = "PKR/kWh"
    consumption_period: BillingPeriod | None = None
    billing_period: BillingPeriod | None = None
    effective_start: date
    effective_end: date | None = None
    applicable_providers: list[str] = Field(default_factory=list)
    applicable_consumer_categories: list[str] = Field(default_factory=list)
    excluded_consumer_categories: list[str] = Field(default_factory=list)
    conditions: list[TariffCondition] = Field(default_factory=list)
    source: TariffSource
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED
    verification_stage: VerificationStage | None = None

    @field_validator("adjustment_id", "title", mode="before")
    @classmethod
    def check_required(cls, value: Any) -> str:
        return _validate_required_text(value)

    @field_validator("rate_per_unit", mode="before")
    @classmethod
    def check_rate(cls, value: Any) -> Decimal | None:
        return _validate_finite_decimal(value)

    @field_validator("rate_unit", mode="before")
    @classmethod
    def check_unit(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @field_validator(
        "applicable_providers",
        "applicable_consumer_categories",
        "excluded_consumer_categories",
        mode="before",
    )
    @classmethod
    def check_lists(cls, value: Any) -> list[str]:
        return _validate_text_list(value)

    @model_validator(mode="after")
    def validate_adjustment(self) -> "TariffAdjustmentSchedule":
        if (
            self.effective_end is not None
            and self.effective_end < self.effective_start
        ):
            raise ValueError(
                f"effective_end ({self.effective_end}) cannot be earlier than "
                f"effective_start ({self.effective_start})."
            )
        if self.verification_status == TariffVerificationStatus.VERIFIED:
            if self.source.verification_status != TariffVerificationStatus.VERIFIED:
                raise ValueError(
                    "A VERIFIED adjustment schedule requires a VERIFIED source document."
                )
            if self.verification_stage is None:
                self.verification_stage = VerificationStage.VALUES_VERIFIED
            elif self.verification_stage != VerificationStage.VALUES_VERIFIED:
                raise ValueError(
                    "A VERIFIED adjustment schedule requires verification_stage=VALUES_VERIFIED."
                )
        elif self.verification_stage is None:
            self.verification_stage = VerificationStage.UNVERIFIED
        return self

    def is_verified_for_calculation(self) -> bool:
        """Return True only when the adjustment and its source are both VALUES_VERIFIED."""
        return (
            self.verification_status == TariffVerificationStatus.VERIFIED
            and self.verification_stage == VerificationStage.VALUES_VERIFIED
            and self.source.verification_status == TariffVerificationStatus.VERIFIED
            and self.source.verification_stage == VerificationStage.VALUES_VERIFIED
        )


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
    calculation_basis: TaxCalculationBasis = TaxCalculationBasis.UNSPECIFIED
    applies_to: str | None = None  # e.g. "energy_charges", "total"
    effective_start: date | None = None
    effective_end: date | None = None
    applicable_consumer_categories: list[str] = Field(default_factory=list)
    applicable_providers: list[str] = Field(default_factory=list)
    applicable_provinces: list[str] = Field(default_factory=list)
    exemptions: list[str] = Field(default_factory=list)
    conditions: list[TariffCondition] = Field(default_factory=list)
    description: str | None = None
    source_reference: str | None = None
    source: TariffSource | None = None
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED
    verification_stage: VerificationStage = VerificationStage.UNVERIFIED

    @field_validator("name", mode="before")
    @classmethod
    def check_name(cls, value: Any) -> str:
        return _validate_required_text(value, label="Tax/levy name")

    @field_validator("rate_percent", "fixed_amount", mode="before")
    @classmethod
    def check_decimal(cls, value: Any) -> Decimal | None:
        return _validate_finite_decimal(value)

    @field_validator("code", "applies_to", "description", "source_reference", "currency", mode="before")
    @classmethod
    def check_text(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @field_validator(
        "applicable_consumer_categories",
        "applicable_providers",
        "applicable_provinces",
        "exemptions",
        mode="before",
    )
    @classmethod
    def check_lists(cls, value: Any) -> list[str]:
        return _validate_text_list(value)

    @model_validator(mode="after")
    def validate_tax_rule(self) -> "TaxOrLevyRule":
        if (
            self.effective_start is not None
            and self.effective_end is not None
            and self.effective_end < self.effective_start
        ):
            raise ValueError(
                f"effective_end ({self.effective_end}) cannot be earlier than "
                f"effective_start ({self.effective_start})."
            )
        if self.verification_status == TariffVerificationStatus.VERIFIED:
            if self.verification_stage == VerificationStage.UNVERIFIED:
                self.verification_stage = VerificationStage.VALUES_VERIFIED
            elif self.verification_stage != VerificationStage.VALUES_VERIFIED:
                raise ValueError(
                    "A VERIFIED TaxOrLevyRule requires verification_stage=VALUES_VERIFIED."
                )
            if (
                self.source is not None
                and self.source.verification_status != TariffVerificationStatus.VERIFIED
            ):
                raise ValueError(
                    "A VERIFIED TaxOrLevyRule with an attached source requires a VERIFIED source."
                )
        return self


# ---------------------------------------------------------------------------
# Tariff entry
# ---------------------------------------------------------------------------


class TariffEntry(BaseModel):
    """A complete versioned tariff record for a specific provider, consumer
    category, and effective period.

    Entries with ``verification_status != VERIFIED`` or
    ``verification_stage != VALUES_VERIFIED`` must NOT be used for
    deterministic audit calculations.
    """

    model_config = ConfigDict(extra="forbid")

    tariff_id: str
    provider: str
    consumer_category: str
    consumer_category_type: ConsumerCategoryType = ConsumerCategoryType.UNSUPPORTED
    tariff_classification: str | None = None  # e.g. "A-1(a)", "A-1(b)"
    is_protected_category: bool | None = None
    is_tou: bool | None = None
    is_prepaid: bool | None = None
    effective_start: date
    effective_end: date | None = None
    slab_calculation_method: SlabCalculationMethod = SlabCalculationMethod.UNSPECIFIED
    slabs: list[TariffSlab] = Field(default_factory=list)
    fixed_charge_per_kw: Decimal | None = None
    minimum_charge: Decimal | None = None
    fixed_charges: list[FixedChargeRule] = Field(default_factory=list)
    taxes_and_levies: list[TaxOrLevyRule] = Field(default_factory=list)
    conditions: list[TariffCondition] = Field(default_factory=list)
    source: TariffSource
    dataset_version: str | None = None
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED
    verification_stage: VerificationStage | None = None
    notes: list[str] = Field(default_factory=list)

    @field_validator("tariff_id", "provider", "consumer_category", mode="before")
    @classmethod
    def check_required_strings(cls, value: Any) -> str:
        return _validate_required_text(value)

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
        # min_units must be non-decreasing without overlap.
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

        # Verified entries require a verified source and VALUES_VERIFIED stage
        if self.verification_status == TariffVerificationStatus.VERIFIED:
            if self.source.verification_status != TariffVerificationStatus.VERIFIED:
                raise ValueError(
                    "A VERIFIED tariff entry requires a VERIFIED source document."
                )
            if self.verification_stage is None:
                self.verification_stage = VerificationStage.VALUES_VERIFIED
            elif self.verification_stage != VerificationStage.VALUES_VERIFIED:
                raise ValueError(
                    "A VERIFIED tariff entry requires verification_stage=VALUES_VERIFIED."
                )
        elif self.verification_stage is None:
            self.verification_stage = VerificationStage.UNVERIFIED

        return self

    def is_effective_on(self, check_date: date) -> bool:
        """Return True if this tariff entry covers the given date."""
        if check_date < self.effective_start:
            return False
        if self.effective_end is not None and check_date > self.effective_end:
            return False
        return True

    def overlaps_period(self, period: BillingPeriod) -> bool:
        """Return True if this entry's effective range overlaps the billing period."""
        if period.end_date < self.effective_start:
            return False
        if self.effective_end is not None and period.start_date > self.effective_end:
            return False
        return True

    def covers_full_period(self, period: BillingPeriod) -> bool:
        """Return True only if this entry covers the entire billing period."""
        if period.start_date < self.effective_start:
            return False
        if self.effective_end is not None and period.end_date > self.effective_end:
            return False
        return True

    def is_superseded(self) -> bool:
        """Return True if the entry or its source is marked SUPERSEDED."""
        return (
            self.verification_status == TariffVerificationStatus.SUPERSEDED
            or self.source.verification_status == TariffVerificationStatus.SUPERSEDED
        )

    def check_calculation_eligibility(
        self,
        *,
        as_of: date | None = None,
        billing_period: BillingPeriod | None = None,
    ) -> CalculationEligibilityResult:
        """Evaluate whether this tariff entry satisfies all calculation gates."""
        reasons: list[str] = []
        stage = self.verification_stage or VerificationStage.UNVERIFIED

        if self.is_superseded():
            reasons.append("Tariff entry or source is SUPERSEDED.")
        if self.verification_status != TariffVerificationStatus.VERIFIED:
            reasons.append(
                f"Entry verification_status is {self.verification_status.value}, not VERIFIED."
            )
        if stage != VerificationStage.VALUES_VERIFIED:
            reasons.append(
                f"Entry verification_stage is {stage.value}, not VALUES_VERIFIED."
            )
        if self.source.verification_status != TariffVerificationStatus.VERIFIED:
            reasons.append(
                f"Source verification_status is {self.source.verification_status.value}, not VERIFIED."
            )
        source_stage = self.source.verification_stage or VerificationStage.UNVERIFIED
        if source_stage != VerificationStage.VALUES_VERIFIED:
            reasons.append(
                f"Source verification_stage is {source_stage.value}, not VALUES_VERIFIED."
            )
        if self.consumer_category_type == ConsumerCategoryType.UNSUPPORTED:
            reasons.append("Consumer category type is UNSUPPORTED.")
        if as_of is not None and not self.is_effective_on(as_of):
            reasons.append(f"Tariff entry is not effective on {as_of}.")
        if billing_period is not None and not self.covers_full_period(billing_period):
            reasons.append(
                "Tariff entry does not cover the full billing period."
            )

        return CalculationEligibilityResult(
            eligible=len(reasons) == 0,
            verification_status=self.verification_status,
            verification_stage=stage,
            reasons=reasons,
        )

    def is_verified_for_calculation(self) -> bool:
        """Return True only if the entry and its source are both VALUES_VERIFIED and not superseded."""
        return (
            not self.is_superseded()
            and self.verification_status == TariffVerificationStatus.VERIFIED
            and self.verification_stage == VerificationStage.VALUES_VERIFIED
            and self.source.verification_status == TariffVerificationStatus.VERIFIED
            and self.source.verification_stage == VerificationStage.VALUES_VERIFIED
        )


# ---------------------------------------------------------------------------
# Tariff dataset
# ---------------------------------------------------------------------------


class TariffDataset(BaseModel):
    """A collection of tariff entries, adjustments, and tax rules forming a
    versioned dataset.

    An empty dataset is valid — it simply means no tariffs have been verified yet.
    """

    model_config = ConfigDict(extra="forbid")

    dataset_version: str
    description: str | None = None
    last_updated: date | None = None
    entries: list[TariffEntry] = Field(default_factory=list)
    adjustments: list[TariffAdjustmentSchedule] = Field(default_factory=list)
    tax_rules: list[TaxOrLevyRule] = Field(default_factory=list)
    revision_history: list[DatasetRevision] = Field(default_factory=list)

    @field_validator("dataset_version", mode="before")
    @classmethod
    def check_version(cls, value: Any) -> str:
        return _validate_required_text(value, label="dataset_version")

    @field_validator("description", mode="before")
    @classmethod
    def check_description(cls, value: Any) -> str | None:
        return _validate_optional_text(value)


# ---------------------------------------------------------------------------
# Tariff look-up result
# ---------------------------------------------------------------------------


class TariffLookupResult(BaseModel):
    """Result of searching the tariff dataset for applicable tariff data.

    ``outcome`` is always explicit. When no single applicable tariff is
    returned, ``entry`` is ``None``.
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
    billing_period: BillingPeriod | None = None,
    require_verified: bool = False,
) -> TariffLookupResult:
    """Find an applicable tariff entry in the dataset.

    This function performs look-up only.  It does NOT calculate charges,
    apply slabs, or return monetary values.

    Safety guarantees:
    - Superseded entries are never returned as ``FOUND``.
    - Multiple matching entries return ``MULTIPLE_MATCHES`` (never silently
      picking the newest).
    - A ``billing_period`` that overlaps a tariff boundary or multiple
      entries returns ``AMBIGUOUS_PERIOD``.
    - When ``require_verified=True``, entries not passing
      ``is_verified_for_calculation()`` return ``UNVERIFIED``.
    """
    provider_norm = provider.strip().upper()
    category_norm = consumer_category.strip().upper()
    class_norm = tariff_classification.strip().upper() if tariff_classification else None

    candidates: list[TariffEntry] = []
    for entry in dataset.entries:
        if entry.provider.strip().upper() != provider_norm:
            continue
        if entry.consumer_category.strip().upper() != category_norm:
            continue
        if class_norm is not None and entry.tariff_classification:
            if entry.tariff_classification.strip().upper() != class_norm:
                continue
        candidates.append(entry)

    # Check billing_period overlap safety if a period is provided
    if billing_period is not None:
        active_overlapping = [
            e for e in candidates
            if not e.is_superseded() and e.overlaps_period(billing_period)
        ]
        if len(active_overlapping) > 1 or any(
            not e.covers_full_period(billing_period) for e in active_overlapping
        ):
            ids = [e.tariff_id for e in active_overlapping]
            return TariffLookupResult(
                outcome=TariffLookupOutcome.AMBIGUOUS_PERIOD,
                message=(
                    f"Billing period {billing_period.start_date} to {billing_period.end_date} "
                    f"overlaps tariff boundary or multiple entries for "
                    f"{provider_norm} / {category_norm}: {ids}."
                ),
                limitations=[
                    "Split-period or prorated tariff calculation is not implemented; "
                    "manual review is required."
                ],
            )

    matches: list[TariffEntry] = []
    superseded_matches: list[TariffEntry] = []
    expired: list[TariffEntry] = []

    for entry in candidates:
        if entry.is_superseded():
            if entry.is_effective_on(billing_date):
                superseded_matches.append(entry)
            continue

        if entry.is_effective_on(billing_date):
            matches.append(entry)
        elif (
            entry.effective_end is not None
            and billing_date > entry.effective_end
        ):
            expired.append(entry)

    if len(matches) == 1:
        matched = matches[0]
        if matched.consumer_category_type == ConsumerCategoryType.UNSUPPORTED:
            return TariffLookupResult(
                outcome=TariffLookupOutcome.UNSUPPORTED,
                message=(
                    f"Tariff entry '{matched.tariff_id}' for {provider_norm} / "
                    f"{category_norm} has consumer_category_type=UNSUPPORTED."
                ),
                limitations=[
                    "This consumer category is explicitly outside supported scope."
                ],
            )
        if require_verified and not matched.is_verified_for_calculation():
            eligibility = matched.check_calculation_eligibility(
                as_of=billing_date,
                billing_period=billing_period,
            )
            return TariffLookupResult(
                outcome=TariffLookupOutcome.UNVERIFIED,
                message=(
                    f"Tariff entry '{matched.tariff_id}' is not verified for calculation."
                ),
                limitations=eligibility.reasons,
            )
        return TariffLookupResult(
            outcome=TariffLookupOutcome.FOUND,
            entry=matched,
            message=(
                f"Found applicable tariff entry '{matched.tariff_id}' "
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

    if superseded_matches:
        ids = [m.tariff_id for m in superseded_matches]
        return TariffLookupResult(
            outcome=TariffLookupOutcome.SUPERSEDED,
            message=(
                f"Matching tariff entries for {provider_norm} / {category_norm} "
                f"on {billing_date} are superseded: {ids}."
            ),
            limitations=[
                "Superseded tariff entries cannot be used for calculation."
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
