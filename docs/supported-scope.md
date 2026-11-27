# Supported Scope

**Last updated:** Module 05 — November 2026

This document defines what the electricity bill auditor currently supports, what it explicitly does not support, and what evidence is needed to expand support.

---

## 1. Supported Providers

| Provider | Status | Evidence |
|---|---|---|
| All Pakistani DISCOs (unified PITC layout) | **Pending verification** | Bill layout researched; awaiting authorized sample documents |
| Specific pilot DISCO | **TBD** | FESCO is a candidate, not an approved assumption (see SPEC.md §14) |
| K-Electric | Not supported | Different billing system; not investigated |

> [!NOTE]
> The initial pilot provider is TBD pending verified bill samples and matching official tariff documentation. See SPEC.md Decision Table §14.

---

## 2. Supported Consumer Categories

| Category | Tariff Code | Status | Evidence |
|---|---|---|---|
| Domestic / Residential | A-1 | **Candidate** (not yet verified) | Tariff structure identified from web research; official notification not yet accessed |
| Commercial | A-2 | Not supported | Out of initial scope |
| Industrial | B / C series | Not supported | Out of initial scope |
| Agricultural | AG series | Not supported | Out of initial scope |
| Bulk Supply | — | Not supported | Out of initial scope |

---

## 3. Supported Bill Formats

| Format | Description | Status | Evidence Needed |
|---|---|---|---|
| Standard domestic single-phase | PITC unified layout, single meter reading row, MF=1 typically | **Candidate** (pending sample) | Authorized redacted sample bill |
| TOU / three-phase | PITC layout with Peak/Off-Peak sub-rows | **Candidate** (pending sample) | Authorized redacted sample bill |
| Net-metering | Import/Export rows | **Not supported** | Out of initial scope |

> [!IMPORTANT]
> Two genuinely different bill layouts have NOT been verified from authorized samples. The PITC layout is unified; the main variation is in the meter readings section. See `docs/bill-formats.md` for details.

---

## 4. Supported Calculations

### 4.1 Currently Implemented

| Calculation | Module | Description | Accuracy |
|---|---|---|---|
| Meter consumption | Module 01 | `(current_reading - previous_reading) × meter_multiplier` | Deterministic arithmetic; exact for valid inputs |
| Billing period validation | Module 02 | Date ordering, billing days consistency | Deterministic date validation |
| Bill schema validation | Module 02 | Type, range, and consistency checks on all bill fields | Deterministic rule-based |
| Consumption reconciliation | Module 03 | Compares calculated consumption vs billed units | Deterministic comparison |
| Bill arithmetic reconciliation | Module 03 | Sums provided components and compares to stated amount_payable | Deterministic arithmetic |
| Meter reading verification | Module 03 | Validates non-negativity, progression, multiplier validity | Deterministic checks |

### 4.2 Not Supported (Requires Verified Tariff Data)

| Calculation | Reason | Required Evidence |
|---|---|---|
| Slab-based energy charge calculation | No verified slab rates loaded | NEPRA Annex-A with effective-dated rates |
| Fixed charge calculation | No verified fixed charge schedule | NEPRA notification |
| Tax/levy calculation (GST, E.D., etc.) | No verified tax rates loaded | FBR / provincial notifications |
| FPA calculation | Monthly values; none verified | NEPRA monthly FCA determination |
| QTA calculation | Quarterly values; none verified | NEPRA quarterly QTA determination |
| Tariff category validation | No verified category definitions | NEPRA tariff classification rules |

### 4.3 Explicitly Unsupported (Out of Initial Scope)

| Feature | Reason |
|---|---|
| Meter rollover / reset / replacement | No verified meter documentation standards |
| Net-metering / solar export credits | Specialized NEPRA net-metering regulations required |
| TOU peak/off-peak rate verification | TOU tariff rates not verified |
| Previous bill comparison | Requires bill history (not in single-bill audit) |
| Commercial / industrial / agricultural auditing | Out of consumer category scope |

---

## 5. Tariff Data Status

| Attribute | Status |
|---|---|
| Tariff schema | ✅ Implemented (`backend/app/domain/tariff_schemas.py`) |
| Tariff dataset | ✅ Empty dataset — no entries loaded |
| Verified tariff entries | ❌ Zero — no official notifications independently accessed |
| Source register | ✅ Structure defined (`docs/tariff-sources.md`) |
| Source verification workflow | ✅ Documented |

---

## 6. Requirements to Expand Support

### Adding a new provider
1. Obtain authorized, redacted sample bill(s)
2. Map bill fields to schema (see `docs/bill-formats.md` template)
3. Access applicable NEPRA tariff notifications
4. Verify tariff data and load into dataset
5. Create test fixtures with independently verified expected values
6. Update this document and `docs/audit-coverage.md`
7. Update SPEC.md Decision Table §14

### Adding a new consumer category
1. Identify NEPRA tariff classification and slab structure
2. Access and verify official notification
3. Load verified tariff entry with source metadata
4. Create category-specific test fixtures
5. Update scope documentation

### Adding a new calculation
1. Identify official source for the calculation rule
2. Verify source document
3. Implement deterministic calculation with source provenance
4. Create test fixtures with independently verified expected values
5. Update `docs/audit-coverage.md` and `docs/audit-rules.md`

---

## 7. Honest Limitations

1. **No tariff calculations possible yet** — all tariff-dependent components (energy charges, taxes, FPA, QTA) report as UNVERIFIABLE
2. **Bill format support is theoretical** — the PITC unified layout has been researched but no authorized samples examined
3. **Single-bill audit only** — no comparison to previous bills or historical patterns
4. **No extraction pipeline** — schemas and validation exist but bill parsing/OCR is not implemented
5. **Pakistani domestic bills only** — no international, commercial, or industrial coverage
6. **Meter multiplier trust** — MF from the bill is used as-is after user confirmation; no independent verification against meter documentation
