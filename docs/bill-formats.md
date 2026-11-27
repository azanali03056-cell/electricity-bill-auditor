# Supported Bill Formats

**Status: Research completed — awaiting authorized sample documents before claiming format support.**

> [!IMPORTANT]
> Do not claim support for a provider/layout until the team has examined a genuine, readable, authorized sample and written a parser/evaluation fixture.

---

## 1. Unified PITC Bill Layout (All Pakistani DISCOs)

All ten state-owned Distribution Companies (LESCO, FESCO, IESCO, MEPCO, GEPCO, PESCO, HESCO, SEPCO, QESCO, TESCO) use a **unified bill layout** managed by the **Power Information Technology Company (PITC)**.

**Source:** bill-pitc.com.pk (PITC official portal)

### 1.1 Header & Consumer Details

| Field Label | Description | Schema Mapping |
|---|---|---|
| REFERENCE NO | 14-digit unique account: `Batch(2) + Sub-Division(5) + Consumer(7)` + optional U/R suffix | `reference_number` (string — leading zeros preserved) |
| CONSUMER ID | 7–10 digit secondary tracking number | Not currently mapped separately |
| NAME & ADDRESS | Registered consumer name and supply address | `consumer_name` (name only; address not stored) |
| TARIFF / TARIFF CATEGORY | Rate category code (e.g. A-1 for domestic, A-2 for commercial) | `tariff_category` |
| SANCTIONED LOAD (SAN LOAD) | Approved load limit in kW | Not currently mapped |
| CURR MDI | Maximum Demand Indicator (peak load; relevant for commercial/industrial) | Not currently mapped |
| SUB-DIVISION / FEEDER | Administrative infrastructure tags | Not currently mapped |
| Company logo/name | Identifies the DISCO | `provider` |

### 1.2 Dates

| Field Label | Description | Schema Mapping |
|---|---|---|
| BILL MONTH | Month/year of billing cycle | `billing_period.billing_month` |
| READING DATE | Date meter was read | `meter_readings.current_reading_date` |
| ISSUE DATE | Date bill was generated | `billing_period.issue_date` |
| DUE DATE | Deadline before late surcharge applies | `billing_period.due_date` |

### 1.3 Meter Readings & Consumption

| Field Label | Description | Schema Mapping |
|---|---|---|
| METER NO | Physical serial number on the meter | `meter_number` (string) |
| PREVIOUS READING | Previous meter register value | `meter_readings.previous_reading` |
| PRESENT READING | Current meter register value | `meter_readings.current_reading` |
| MULTIPLIER FACTOR (MF) | Scaling factor (usually 1 for residential single-phase) | `meter_readings.meter_multiplier` |
| UNITS CONSUMED | `(Present − Previous) × MF` | `meter_readings.units_billed` |

**TOU (Time-of-Use) meters** expand readings into Peak Hours and Off-Peak Hours sub-rows.

**Net-metering meters** show Import/Export rows.

### 1.4 Charges Breakdown

| Field Label | Description | Schema Mapping |
|---|---|---|
| COST OF ELECTRICITY / ELECTRICITY CHARGES | Slab-based or peak/off-peak energy charges | `amounts.energy_charges` |
| FIXED CHARGES | Based on sanctioned load | `amounts.fixed_charges` |
| ARREARS / AGE | Unpaid balances from prior bills | `amounts.arrears` |
| BILL ADJUSTMENTS / SUBSIDIES | Government reliefs, rebates, manual adjustments | `amounts.adjustments` |
| FUEL PRICE ADJUSTMENT (FPA) | Monthly fuel cost adjustments | `amounts.fuel_adjustments` |
| QUARTERLY TARIFF ADJUSTMENT (QTA) | Periodic NEPRA adjustments | `amounts.other_adjustments` or `amounts.other_charges["QTA"]` |

### 1.5 Taxes & Surcharges

| Field Label | Description | Schema Mapping |
|---|---|---|
| GST | General Sales Tax on electricity cost | Included in `amounts.taxes` |
| ELECTRICITY DUTY (E.D.) | Provincial government tax | Included in `amounts.taxes` |
| TV FEE | PTV Corporation fee (Rs. 35 flat) | `amounts.other_charges["TV_FEE"]` |
| F.C. SURCHARGE | Financing Cost Surcharge | `amounts.other_charges["FC_SURCHARGE"]` |
| INCOME TAX / FURTHER TAX | Withholding tax based on filer/non-filer status | `amounts.other_charges["INCOME_TAX"]` |

### 1.6 Payment Section

| Field Label | Description | Schema Mapping |
|---|---|---|
| PAYABLE WITHIN DUE DATE | Total net amount if paid before due date | `amounts.amount_payable` |
| LATE PAYMENT SURCHARGE | Penalty for late payment | `amounts.late_payment_surcharge` |
| PAYABLE AFTER DUE DATE | Cumulative total after surcharge | `amounts.amount_after_due_date` |
| 1-LINK / 1-BILL CODE | Digital payment code | Not currently mapped |
| QR CODE | Scan code for account/payment | Not currently mapped |

---

## 2. Format Variations Under Investigation

### 2.1 Standard Domestic (Single-Phase) — Format Candidate A

- **Meter type:** Single-phase electromechanical or digital
- **Readings:** Single row: Previous / Present / MF / Units Consumed
- **Charges:** Standard slab-based Cost of Electricity + listed taxes/levies
- **Characteristics:** Simplest layout; MF usually 1

### 2.2 TOU / Three-Phase — Format Candidate B

- **Meter type:** Three-phase TOU meter
- **Readings:** Multiple rows: Peak / Off-Peak sub-readings
- **Charges:** May show peak/off-peak energy charges separately
- **Characteristics:** Additional MDI row; more complex charge breakdown

> [!WARNING]
> **We cannot currently verify two genuinely different bill *layouts* from authorized samples.** The PITC layout is unified across all DISCOs; the main variation is in the meter readings section (single-row vs TOU sub-rows). We need:
>
> 1. An authorized, redacted sample of a standard single-phase domestic bill
> 2. An authorized, redacted sample of a TOU/three-phase bill
>
> Until samples are obtained and examined, neither format is "supported."

---

## 3. Known Extraction Challenges

| Challenge | Description | Impact |
|---|---|---|
| Reference number leading zeros | 14-digit codes must be preserved as strings | Schema enforces string type |
| Urdu text mixed with English | Bill headers and labels may contain Urdu | Extraction pipeline concern |
| Low-quality scans/photos | Handwritten meter readings in older bills | Low confidence scores |
| Variable tax line ordering | Tax items may appear in different positions | Extraction must be field-aware |
| FPA/QTA sign conventions | Can be negative (credit) or positive | Must preserve sign |
| TOU sub-row parsing | Peak/Off-Peak rows not in simple layout | Needs dedicated extraction logic |
| Net-metering rows | Import/Export separate from standard consumption | Out of scope for initial release |

---

## 4. Required Evidence Before Claiming Support

For each format to be marked "supported":

1. ☐ Obtain authorized, appropriately redacted sample bill
2. ☐ Map every field label to schema fields
3. ☐ Create annotated JSON fixture with independently verified expected values
4. ☐ Build and test extraction template/parser
5. ☐ Confirm extraction accuracy on the specific sample
6. ☐ Document edge cases and known failure modes
7. ☐ Record format ID, version, and effective date range

---

## 5. Format Registration Template

For each confirmed format, record:

| Attribute | Value |
|---|---|
| Format ID | (e.g. `PITC-DOMESTIC-STD-V1`) |
| Provider / DISCO | |
| Consumer Category | |
| Bill Type | (Standard / TOU / Net-metering) |
| Sample Source | |
| Authorization Status | |
| Sample Period | |
| Page Count | |
| Redacted Sample Filename | |
| JSON Fixture Filename | |
| Known Limitations | |
| Support Status | UNSUPPORTED / PARTIAL / SUPPORTED |
