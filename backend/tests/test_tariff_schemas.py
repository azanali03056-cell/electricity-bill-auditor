"""Tests for the versioned tariff data schemas and look-up function.

Covers:
- TariffSource required metadata and validation
- TariffSlab ordering, range, and rate validation
- TaxOrLevyRule required fields
- TariffEntry date ranges, slab integrity, verification rules
- TariffDataset version validation
- TariffLookupResult outcome consistency
- lookup_tariff() function: found, not-found, expired, multiple-match, unsupported
- Unverified tariffs blocked from verified calculations
- Missing data never fabricated
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.domain.tariff_schemas import (
    BillingPeriod,
    CalculationEligibilityResult,
    ConsumerCategoryType,
    DatasetRevision,
    FixedChargeBasis,
    FixedChargeRule,
    SlabCalculationMethod,
    TariffAdjustmentSchedule,
    TariffAdjustmentType,
    TariffCondition,
    TariffDataset,
    TariffEntry,
    TariffLookupOutcome,
    TariffLookupResult,
    TariffSlab,
    TariffSource,
    TariffVerificationStatus,
    TaxCalculationBasis,
    TaxOrLevyRule,
    VerificationStage,
    lookup_tariff,
)


# ---------------------------------------------------------------------------
# Helpers — reusable test fixtures
# ---------------------------------------------------------------------------


def _make_source(
    *,
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED,
    effective_date: date | None = date(2024, 7, 1),
    expiry_date: date | None = date(2025, 6, 30),
    verification_date: date | None = None,
    verified_by: str | None = None,
) -> TariffSource:
    kwargs: dict = dict(
        source_organization="NEPRA",
        document_title="Test Tariff Determination",
        official_url="https://nepra.org.pk/test",
        document_date=date(2024, 7, 1),
        effective_date=effective_date,
        expiry_date=expiry_date,
        verification_status=verification_status,
    )
    if verification_date is not None:
        kwargs["verification_date"] = verification_date
    if verified_by is not None:
        kwargs["verified_by"] = verified_by
    return TariffSource(**kwargs)


def _make_verified_source() -> TariffSource:
    return _make_source(
        verification_status=TariffVerificationStatus.VERIFIED,
        verification_date=date(2024, 8, 1),
        verified_by="Test Reviewer",
    )


def _make_slabs() -> list[TariffSlab]:
    return [
        TariffSlab(slab_number=1, min_units=0, max_units=100, rate_per_unit=Decimal("5.00")),
        TariffSlab(slab_number=2, min_units=101, max_units=200, rate_per_unit=Decimal("8.00")),
        TariffSlab(slab_number=3, min_units=201, max_units=None, rate_per_unit=Decimal("12.00")),
    ]


def _make_entry(
    *,
    tariff_id: str = "TEST-001",
    provider: str = "FESCO",
    consumer_category: str = "Domestic",
    effective_start: date = date(2024, 7, 1),
    effective_end: date | None = date(2025, 6, 30),
    source: TariffSource | None = None,
    verification_status: TariffVerificationStatus = TariffVerificationStatus.UNVERIFIED,
    slabs: list[TariffSlab] | None = None,
) -> TariffEntry:
    return TariffEntry(
        tariff_id=tariff_id,
        provider=provider,
        consumer_category=consumer_category,
        consumer_category_type=ConsumerCategoryType.DOMESTIC,
        effective_start=effective_start,
        effective_end=effective_end,
        slabs=slabs or [],
        source=source or _make_source(),
        verification_status=verification_status,
    )


# ===========================================================================
# TariffSource tests
# ===========================================================================


class TestTariffSource:
    """Tests for TariffSource metadata validation."""

    def test_valid_minimal_source(self) -> None:
        source = TariffSource(
            source_organization="NEPRA",
            document_title="Test Determination",
        )
        assert source.verification_status == TariffVerificationStatus.UNVERIFIED
        assert source.official_url is None

    def test_missing_organization_rejected(self) -> None:
        with pytest.raises(ValueError, match="required"):
            TariffSource(source_organization=None, document_title="Test")  # type: ignore[arg-type]

    def test_blank_organization_rejected(self) -> None:
        with pytest.raises(ValueError, match="required.*blank"):
            TariffSource(source_organization="   ", document_title="Test")

    def test_missing_document_title_rejected(self) -> None:
        with pytest.raises(ValueError, match="required"):
            TariffSource(source_organization="NEPRA", document_title=None)  # type: ignore[arg-type]

    def test_blank_document_title_rejected(self) -> None:
        with pytest.raises(ValueError, match="required.*blank"):
            TariffSource(source_organization="NEPRA", document_title="  ")

    def test_invalid_date_range_rejected(self) -> None:
        with pytest.raises(ValueError, match="expiry_date.*earlier"):
            _make_source(
                effective_date=date(2025, 1, 1),
                expiry_date=date(2024, 1, 1),
            )

    def test_same_effective_and_expiry_allowed(self) -> None:
        source = _make_source(
            effective_date=date(2025, 1, 1),
            expiry_date=date(2025, 1, 1),
        )
        assert source.effective_date == source.expiry_date

    def test_verified_requires_verification_date(self) -> None:
        with pytest.raises(ValueError, match="verification_date"):
            _make_source(
                verification_status=TariffVerificationStatus.VERIFIED,
                verified_by="Reviewer",
            )

    def test_verified_requires_verified_by(self) -> None:
        with pytest.raises(ValueError, match="verified_by"):
            _make_source(
                verification_status=TariffVerificationStatus.VERIFIED,
                verification_date=date(2024, 8, 1),
            )

    def test_verified_source_with_all_fields(self) -> None:
        source = _make_verified_source()
        assert source.verification_status == TariffVerificationStatus.VERIFIED
        assert source.verification_date == date(2024, 8, 1)
        assert source.verified_by == "Test Reviewer"

    def test_unverified_source_needs_no_reviewer(self) -> None:
        source = _make_source()
        assert source.verification_status == TariffVerificationStatus.UNVERIFIED
        assert source.verified_by is None

    def test_optional_text_stripped(self) -> None:
        source = TariffSource(
            source_organization="  NEPRA  ",
            document_title="  Test  ",
            applicable_provider="  FESCO  ",
        )
        assert source.source_organization == "NEPRA"
        assert source.document_title == "Test"
        assert source.applicable_provider == "FESCO"

    def test_blank_optional_text_becomes_none(self) -> None:
        source = TariffSource(
            source_organization="NEPRA",
            document_title="Test",
            applicable_provider="   ",
        )
        assert source.applicable_provider is None


# ===========================================================================
# TariffSlab tests
# ===========================================================================


class TestTariffSlab:
    """Tests for TariffSlab range and rate validation."""

    def test_valid_slab(self) -> None:
        slab = TariffSlab(slab_number=1, min_units=0, max_units=100, rate_per_unit=Decimal("5.50"))
        assert slab.min_units == 0
        assert slab.max_units == 100
        assert slab.rate_per_unit == Decimal("5.50")

    def test_unlimited_max_units(self) -> None:
        slab = TariffSlab(slab_number=1, min_units=201, max_units=None)
        assert slab.max_units is None

    def test_max_less_than_min_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_units.*less than.*min_units"):
            TariffSlab(slab_number=1, min_units=200, max_units=100)

    def test_equal_min_max_allowed(self) -> None:
        slab = TariffSlab(slab_number=1, min_units=100, max_units=100)
        assert slab.min_units == slab.max_units

    def test_negative_slab_number_rejected(self) -> None:
        with pytest.raises(ValueError):
            TariffSlab(slab_number=0, min_units=0, max_units=100)

    def test_negative_min_units_rejected(self) -> None:
        with pytest.raises(ValueError):
            TariffSlab(slab_number=1, min_units=-1, max_units=100)

    def test_rate_none_means_unverified(self) -> None:
        slab = TariffSlab(slab_number=1, min_units=0, max_units=100)
        assert slab.rate_per_unit is None

    def test_boolean_rate_rejected(self) -> None:
        with pytest.raises(ValueError, match="boolean"):
            TariffSlab(slab_number=1, min_units=0, max_units=100, rate_per_unit=True)  # type: ignore[arg-type]

    def test_nan_rate_rejected(self) -> None:
        with pytest.raises(ValueError, match="finite"):
            TariffSlab(slab_number=1, min_units=0, max_units=100, rate_per_unit="NaN")  # type: ignore[arg-type]

    def test_protected_flag(self) -> None:
        slab = TariffSlab(slab_number=1, min_units=0, max_units=200, is_protected=True)
        assert slab.is_protected is True


# ===========================================================================
# TaxOrLevyRule tests
# ===========================================================================


class TestTaxOrLevyRule:
    """Tests for TaxOrLevyRule validation."""

    def test_valid_tax_rule(self) -> None:
        rule = TaxOrLevyRule(
            name="GST",
            code="GST-001",
            rate_percent=Decimal("17.0"),
            applies_to="energy_charges",
        )
        assert rule.name == "GST"
        assert rule.rate_percent == Decimal("17.0")

    def test_missing_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="required"):
            TaxOrLevyRule(name=None, code="GST-001")  # type: ignore[arg-type]

    def test_blank_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="blank"):
            TaxOrLevyRule(name="  ")

    def test_fixed_amount_rule(self) -> None:
        rule = TaxOrLevyRule(name="TV Fee", fixed_amount=Decimal("35"))
        assert rule.fixed_amount == Decimal("35")
        assert rule.rate_percent is None

    def test_unverified_by_default(self) -> None:
        rule = TaxOrLevyRule(name="E.D.")
        assert rule.verification_status == TariffVerificationStatus.UNVERIFIED


# ===========================================================================
# TariffEntry tests
# ===========================================================================


class TestTariffEntry:
    """Tests for TariffEntry validation, date ranges, and slab integrity."""

    def test_valid_entry(self) -> None:
        entry = _make_entry()
        assert entry.tariff_id == "TEST-001"
        assert entry.verification_status == TariffVerificationStatus.UNVERIFIED

    def test_missing_tariff_id_rejected(self) -> None:
        with pytest.raises(ValueError, match="required"):
            TariffEntry(
                tariff_id=None,  # type: ignore[arg-type]
                provider="FESCO",
                consumer_category="Domestic",
                effective_start=date(2024, 7, 1),
                source=_make_source(),
            )

    def test_blank_provider_rejected(self) -> None:
        with pytest.raises(ValueError, match="blank"):
            TariffEntry(
                tariff_id="T-1",
                provider="  ",
                consumer_category="Domestic",
                effective_start=date(2024, 7, 1),
                source=_make_source(),
            )

    def test_invalid_date_range_rejected(self) -> None:
        with pytest.raises(ValueError, match="effective_end.*earlier"):
            _make_entry(
                effective_start=date(2025, 7, 1),
                effective_end=date(2024, 6, 30),
            )

    def test_same_start_and_end_allowed(self) -> None:
        entry = _make_entry(
            effective_start=date(2025, 1, 1),
            effective_end=date(2025, 1, 1),
        )
        assert entry.effective_start == entry.effective_end

    def test_open_ended_entry(self) -> None:
        entry = _make_entry(effective_end=None)
        assert entry.effective_end is None
        assert entry.is_effective_on(date(2099, 12, 31))

    def test_slab_ordering_valid(self) -> None:
        entry = _make_entry(slabs=_make_slabs())
        assert len(entry.slabs) == 3

    def test_slab_non_contiguous_numbers_rejected(self) -> None:
        with pytest.raises(ValueError, match="contiguous"):
            _make_entry(
                slabs=[
                    TariffSlab(slab_number=1, min_units=0, max_units=100),
                    TariffSlab(slab_number=3, min_units=101, max_units=200),  # skipped 2
                ]
            )

    def test_slab_overlap_rejected(self) -> None:
        with pytest.raises(ValueError, match="overlaps"):
            _make_entry(
                slabs=[
                    TariffSlab(slab_number=1, min_units=0, max_units=200),
                    TariffSlab(slab_number=2, min_units=100, max_units=300),  # overlaps
                ]
            )

    def test_verified_entry_requires_verified_source(self) -> None:
        with pytest.raises(ValueError, match="VERIFIED tariff entry requires a VERIFIED source"):
            _make_entry(
                source=_make_source(),  # UNVERIFIED
                verification_status=TariffVerificationStatus.VERIFIED,
            )

    def test_verified_entry_with_verified_source(self) -> None:
        entry = _make_entry(
            source=_make_verified_source(),
            verification_status=TariffVerificationStatus.VERIFIED,
        )
        assert entry.is_verified_for_calculation()

    def test_unverified_entry_not_for_calculation(self) -> None:
        entry = _make_entry()
        assert not entry.is_verified_for_calculation()

    def test_is_effective_on_before_start(self) -> None:
        entry = _make_entry(
            effective_start=date(2024, 7, 1),
            effective_end=date(2025, 6, 30),
        )
        assert not entry.is_effective_on(date(2024, 6, 30))

    def test_is_effective_on_at_start(self) -> None:
        entry = _make_entry(
            effective_start=date(2024, 7, 1),
            effective_end=date(2025, 6, 30),
        )
        assert entry.is_effective_on(date(2024, 7, 1))

    def test_is_effective_on_at_end(self) -> None:
        entry = _make_entry(
            effective_start=date(2024, 7, 1),
            effective_end=date(2025, 6, 30),
        )
        assert entry.is_effective_on(date(2025, 6, 30))

    def test_is_effective_on_after_end(self) -> None:
        entry = _make_entry(
            effective_start=date(2024, 7, 1),
            effective_end=date(2025, 6, 30),
        )
        assert not entry.is_effective_on(date(2025, 7, 1))

    def test_taxes_and_levies(self) -> None:
        entry = _make_entry()
        entry_with_taxes = entry.model_copy(
            update={
                "taxes_and_levies": [
                    TaxOrLevyRule(name="GST", rate_percent=Decimal("17.0")),
                    TaxOrLevyRule(name="TV Fee", fixed_amount=Decimal("35")),
                ]
            }
        )
        assert len(entry_with_taxes.taxes_and_levies) == 2


# ===========================================================================
# TariffDataset tests
# ===========================================================================


class TestTariffDataset:
    """Tests for TariffDataset validation."""

    def test_valid_empty_dataset(self) -> None:
        ds = TariffDataset(dataset_version="v0.1")
        assert ds.dataset_version == "v0.1"
        assert ds.entries == []

    def test_missing_version_rejected(self) -> None:
        with pytest.raises(ValueError, match="required"):
            TariffDataset(dataset_version=None)  # type: ignore[arg-type]

    def test_blank_version_rejected(self) -> None:
        with pytest.raises(ValueError, match="blank"):
            TariffDataset(dataset_version="  ")

    def test_dataset_with_entries(self) -> None:
        ds = TariffDataset(
            dataset_version="v0.1",
            entries=[_make_entry()],
        )
        assert len(ds.entries) == 1


# ===========================================================================
# TariffLookupResult tests
# ===========================================================================


class TestTariffLookupResult:
    """Tests for TariffLookupResult outcome consistency."""

    def test_found_requires_entry(self) -> None:
        with pytest.raises(ValueError, match="FOUND.*must include"):
            TariffLookupResult(
                outcome=TariffLookupOutcome.FOUND,
                entry=None,
                message="Test",
            )

    def test_not_found_must_not_include_entry(self) -> None:
        with pytest.raises(ValueError, match="NOT_FOUND.*must not include"):
            TariffLookupResult(
                outcome=TariffLookupOutcome.NOT_FOUND,
                entry=_make_entry(),
                message="Test",
            )

    def test_expired_must_not_include_entry(self) -> None:
        with pytest.raises(ValueError, match="EXPIRED.*must not include"):
            TariffLookupResult(
                outcome=TariffLookupOutcome.EXPIRED,
                entry=_make_entry(),
                message="Test",
            )

    def test_valid_found_result(self) -> None:
        entry = _make_entry()
        result = TariffLookupResult(
            outcome=TariffLookupOutcome.FOUND,
            entry=entry,
            message="Found tariff.",
        )
        assert result.entry is not None

    def test_valid_not_found_result(self) -> None:
        result = TariffLookupResult(
            outcome=TariffLookupOutcome.NOT_FOUND,
            message="No tariff found.",
        )
        assert result.entry is None


# ===========================================================================
# lookup_tariff() tests
# ===========================================================================


class TestLookupTariff:
    """Tests for the tariff look-up function."""

    def _dataset_with_entries(self, entries: list[TariffEntry] | None = None) -> TariffDataset:
        return TariffDataset(
            dataset_version="v0.1-test",
            entries=entries or [_make_entry()],
        )

    def test_found_matching_entry(self) -> None:
        ds = self._dataset_with_entries()
        result = lookup_tariff(
            ds,
            provider="FESCO",
            consumer_category="Domestic",
            billing_date=date(2024, 10, 1),
        )
        assert result.outcome == TariffLookupOutcome.FOUND
        assert result.entry is not None
        assert result.entry.tariff_id == "TEST-001"

    def test_case_insensitive_match(self) -> None:
        ds = self._dataset_with_entries()
        result = lookup_tariff(
            ds,
            provider="fesco",
            consumer_category="domestic",
            billing_date=date(2024, 10, 1),
        )
        assert result.outcome == TariffLookupOutcome.FOUND

    def test_not_found_wrong_provider(self) -> None:
        ds = self._dataset_with_entries()
        result = lookup_tariff(
            ds,
            provider="LESCO",
            consumer_category="Domestic",
            billing_date=date(2024, 10, 1),
        )
        assert result.outcome == TariffLookupOutcome.NOT_FOUND
        assert result.entry is None

    def test_not_found_wrong_category(self) -> None:
        ds = self._dataset_with_entries()
        result = lookup_tariff(
            ds,
            provider="FESCO",
            consumer_category="Commercial",
            billing_date=date(2024, 10, 1),
        )
        assert result.outcome == TariffLookupOutcome.NOT_FOUND

    def test_expired_entry(self) -> None:
        entry = _make_entry(
            effective_start=date(2023, 7, 1),
            effective_end=date(2024, 6, 30),
        )
        ds = self._dataset_with_entries([entry])
        result = lookup_tariff(
            ds,
            provider="FESCO",
            consumer_category="Domestic",
            billing_date=date(2024, 10, 1),
        )
        assert result.outcome == TariffLookupOutcome.EXPIRED
        assert result.entry is None
        assert "expired" in result.message.lower()

    def test_before_effective_start(self) -> None:
        ds = self._dataset_with_entries()
        result = lookup_tariff(
            ds,
            provider="FESCO",
            consumer_category="Domestic",
            billing_date=date(2024, 1, 1),
        )
        assert result.outcome == TariffLookupOutcome.NOT_FOUND

    def test_multiple_matches(self) -> None:
        entry1 = _make_entry(tariff_id="T-1")
        entry2 = _make_entry(tariff_id="T-2")
        ds = self._dataset_with_entries([entry1, entry2])
        result = lookup_tariff(
            ds,
            provider="FESCO",
            consumer_category="Domestic",
            billing_date=date(2024, 10, 1),
        )
        assert result.outcome == TariffLookupOutcome.MULTIPLE_MATCHES
        assert result.entry is None

    def test_empty_dataset(self) -> None:
        ds = TariffDataset(dataset_version="v0.1-empty")
        result = lookup_tariff(
            ds,
            provider="FESCO",
            consumer_category="Domestic",
            billing_date=date(2024, 10, 1),
        )
        assert result.outcome == TariffLookupOutcome.NOT_FOUND

    def test_tariff_classification_filter(self) -> None:
        entry_a1a = _make_entry(tariff_id="T-A1A")
        entry_a1a_with_class = entry_a1a.model_copy(
            update={"tariff_classification": "A-1(a)"}
        )
        entry_a1b = _make_entry(tariff_id="T-A1B")
        entry_a1b_with_class = entry_a1b.model_copy(
            update={"tariff_classification": "A-1(b)"}
        )
        ds = self._dataset_with_entries([entry_a1a_with_class, entry_a1b_with_class])
        result = lookup_tariff(
            ds,
            provider="FESCO",
            consumer_category="Domestic",
            billing_date=date(2024, 10, 1),
            tariff_classification="A-1(a)",
        )
        assert result.outcome == TariffLookupOutcome.FOUND
        assert result.entry is not None
        assert result.entry.tariff_id == "T-A1A"

    def test_found_entry_verification_check(self) -> None:
        """Verify that callers can check is_verified_for_calculation on found entries."""
        ds = self._dataset_with_entries()
        result = lookup_tariff(
            ds,
            provider="FESCO",
            consumer_category="Domestic",
            billing_date=date(2024, 10, 1),
        )
        assert result.outcome == TariffLookupOutcome.FOUND
        assert result.entry is not None
        # Unverified entry should NOT be used for verified calculations
        assert not result.entry.is_verified_for_calculation()

    def test_missing_data_never_fabricated(self) -> None:
        """When tariff data is missing, the result is explicit NOT_FOUND — never invented."""
        ds = TariffDataset(dataset_version="v0.1-empty")
        result = lookup_tariff(
            ds,
            provider="NONEXISTENT_DISCO",
            consumer_category="Unknown",
            billing_date=date(2024, 10, 1),
        )
        assert result.outcome == TariffLookupOutcome.NOT_FOUND
        assert result.entry is None
        assert "not found" in result.message.lower() or "no tariff" in result.message.lower()


# ===========================================================================
# Integration / edge-case tests
# ===========================================================================


class TestTariffEdgeCases:
    """Edge cases and integration scenarios for the tariff schema module."""

    def test_slab_with_zero_rate_is_valid(self) -> None:
        """Zero rate is valid (e.g. lifeline slab with zero charge)."""
        slab = TariffSlab(
            slab_number=1,
            min_units=0,
            max_units=50,
            rate_per_unit=Decimal("0.00"),
        )
        assert slab.rate_per_unit == Decimal("0.00")

    def test_negative_rate_is_valid(self) -> None:
        """Negative rate may represent a credit/rebate slab."""
        slab = TariffSlab(
            slab_number=1,
            min_units=0,
            max_units=50,
            rate_per_unit=Decimal("-2.50"),
        )
        assert slab.rate_per_unit == Decimal("-2.50")

    def test_expired_verification_status_on_source(self) -> None:
        source = TariffSource(
            source_organization="NEPRA",
            document_title="Old Determination",
            verification_status=TariffVerificationStatus.EXPIRED,
        )
        assert source.verification_status == TariffVerificationStatus.EXPIRED

    def test_superseded_source(self) -> None:
        source = TariffSource(
            source_organization="NEPRA",
            document_title="FY2023-24 Determination",
            verification_status=TariffVerificationStatus.SUPERSEDED,
            superseded_by="FY2024-25 Determination",
        )
        assert source.superseded_by == "FY2024-25 Determination"

    def test_unsupported_category_explicit(self) -> None:
        entry = _make_entry()
        assert entry.consumer_category_type == ConsumerCategoryType.DOMESTIC
        # An entry with UNSUPPORTED type
        entry_unsupported = entry.model_copy(
            update={"consumer_category_type": ConsumerCategoryType.UNSUPPORTED}
        )
        assert entry_unsupported.consumer_category_type == ConsumerCategoryType.UNSUPPORTED

    def test_dataset_description_stripped(self) -> None:
        ds = TariffDataset(
            dataset_version="v0.1",
            description="  Test description  ",
        )
        assert ds.description == "Test description"

    def test_full_roundtrip_json(self) -> None:
        """Ensure a tariff entry can be serialized and deserialized via JSON."""
        entry = _make_entry(slabs=_make_slabs())
        json_str = entry.model_dump_json()
        restored = TariffEntry.model_validate_json(json_str)
        assert restored.tariff_id == entry.tariff_id
        assert len(restored.slabs) == 3
        assert restored.slabs[0].rate_per_unit == Decimal("5.00")

    def test_inf_decimal_rejected_in_slab(self) -> None:
        with pytest.raises(ValueError, match="finite"):
            TariffSlab(slab_number=1, min_units=0, max_units=100, rate_per_unit="Infinity")  # type: ignore[arg-type]

    def test_extra_fields_forbidden(self) -> None:
        with pytest.raises(ValueError):
            TariffSource(
                source_organization="NEPRA",
                document_title="Test",
                unknown_field="value",  # type: ignore[call-arg]
            )
