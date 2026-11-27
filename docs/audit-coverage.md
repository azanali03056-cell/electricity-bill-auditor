# Audit Coverage Matrix

**Last updated:** Module 05 — November 2026

This matrix documents every bill component that the audit system can, cannot, or partially verify, along with the evidence and sources required for each.

> [!IMPORTANT]
> Components marked "No" under "Can Independently Calculate?" are reported as UNVERIFIABLE in audit results, not silently skipped or fabricated.

---

## Coverage Matrix

| Component | Available Bill Data | Required Information | Can Independently Calculate? | Verified Source Required? | Current Implementation Status | Supported? | Limitations | Evidence Source |
|---|---|---|---|---|---|---|---|---|
| **Meter Consumption** | Previous reading, Present reading, MF, Units Consumed | Confirmed readings and multiplier | ✅ Yes | No (arithmetic only) | ✅ Implemented (Module 01 + Module 03) | Yes | Rollover/reset/replacement unsupported; MF never assumed if missing | Bill field data |
| **Billing Days** | Issue date, Due date, Reading date, Billing period start/end | Confirmed start and end dates | ✅ Yes | No (calendar math) | ✅ Implemented (Module 02 validation) | Yes | Inclusive/exclusive day counting convention not officially confirmed | Bill field data |
| **Bill Component Arithmetic** | Energy charges, Fixed charges, Taxes, FPA, QTA, Arrears, Adjustments, Amount Payable | All listed component amounts | ✅ Yes (sum reconciliation) | No (arithmetic only) | ✅ Implemented (Module 03) | Yes | Only reconciles provided components; missing components never assumed zero; does not verify individual component correctness | Bill field data |
| **Slab-Based Energy Charges** | Units consumed, Tariff category | Official slab rates, boundaries, protected/unprotected status | ❌ No | Yes (NEPRA notification) | ❌ Not implemented | No | Requires verified NEPRA Annex-A with effective-dated slab rates | NEPRA tariff determination (UNVERIFIED) |
| **Fixed Charges** | Sanctioned load / consumption bracket | Official fixed charge schedule per kW or bracket | ❌ No | Yes (NEPRA notification) | ❌ Not implemented | No | Requires verified fixed charge schedule | NEPRA tariff determination (UNVERIFIED) |
| **GST** | Taxes amount on bill | Official GST rate and applicable base | ❌ No | Yes (FBR / gazette) | ❌ Not implemented | No | Rate may vary; needs official notification reference | Government gazette (UNVERIFIED) |
| **Electricity Duty (E.D.)** | Included in taxes | Provincial E.D. rate and applicable base | ❌ No | Yes (provincial notification) | ❌ Not implemented | No | Province-specific; needs official notification | Provincial government (UNVERIFIED) |
| **Fuel Price Adjustment (FPA)** | FPA amount on bill | Monthly FPA rate (Rs./kWh) | ❌ No | Yes (NEPRA FCA determination) | ❌ Not implemented | No | Changes monthly; each month needs separate verification | NEPRA monthly FCA (UNVERIFIED) |
| **Quarterly Tariff Adjustment (QTA)** | QTA amount on bill | Quarterly QTA rate (Rs./kWh) | ❌ No | Yes (NEPRA QTA determination) | ❌ Not implemented | No | Changes quarterly; each quarter needs separate verification | NEPRA quarterly QTA (UNVERIFIED) |
| **TV Fee** | TV Fee on bill (Rs. 35 flat reported) | Official PTV fee notification | ❌ No | Yes | ❌ Not implemented | No | Flat fee; reportedly Rs. 35 but needs official source | PTV / government notification (UNVERIFIED) |
| **Further Tax / Income Tax** | Amount on bill | Withholding tax rates, filer/non-filer status | ❌ No | Yes (FBR notification) | ❌ Not implemented | No | Filer status not available from bill alone | FBR (UNVERIFIED) |
| **F.C. Surcharge** | Amount on bill if present | Financing Cost Surcharge notification | ❌ No | Yes | ❌ Not implemented | No | Not always present on bills | Government notification (UNVERIFIED) |
| **Arrears** | Arrears amount on bill | Previous bill history | ⚠️ Partial (presence detected) | No | ⚠️ Partial (included in arithmetic reconciliation) | Partial | Cannot verify arrears correctness — only included in sum | Previous bills (not available) |
| **Rebates / Credits** | Amount on bill | Subsidy/rebate notification | ⚠️ Partial (presence detected) | Yes for verification | ⚠️ Partial (included in arithmetic reconciliation) | Partial | Cannot verify rebate eligibility or amount | Government notification (UNVERIFIED) |
| **Late Payment Surcharge** | LPS amount, Amount after due date | LPS rate / policy | ⚠️ Partial | Yes for rate verification | ⚠️ Partial (after-due-date arithmetic check in Module 03) | Partial | Checks `amount_payable + LPS = amount_after_due_date` but does not verify LPS rate itself | Bill field data + policy (UNVERIFIED) |
| **Meter Multiplier Verification** | MF on bill | Meter type/CT ratio documentation | ❌ No | Yes (meter certificate) | ❌ Not verified against source | No | Bill-stated MF is used as-is after confirmation; not independently verified | Meter documentation (not available) |
| **Net Metering / Solar** | Solar/net-metering flag, Import/Export rows | Net-metering policy, export credit rates | ❌ No | Yes | ❌ Not implemented | No | Flagged as UNSUPPORTED in reconciliation | NEPRA net-metering regulations (UNVERIFIED) |
| **TOU (Peak/Off-Peak)** | Peak/Off-Peak sub-readings | TOU tariff rates, peak hours definition | ❌ No | Yes | ❌ Not implemented | No | Out of initial scope | NEPRA TOU tariff (UNVERIFIED) |
| **Total Payable Verification** | Amount Payable on bill | All component amounts | ⚠️ Partial (sum check) | No (arithmetic only) | ✅ Implemented (Module 03) | Partial | Verifies arithmetic sum only; does not verify individual component correctness | Bill field data |

---

## Summary

| Status | Count | Components |
|---|---|---|
| ✅ Fully Supported | 3 | Meter Consumption, Billing Days, Bill Component Arithmetic |
| ⚠️ Partially Supported | 4 | Arrears, Rebates/Credits, Late Payment Surcharge, Total Payable |
| ❌ Not Supported | 10 | Slab Energy Charges, Fixed Charges, GST, E.D., FPA, QTA, TV Fee, Further Tax, F.C. Surcharge, Net Metering, TOU |

---

## What "Supported" Means

- **Fully Supported:** The system can independently calculate the expected value from confirmed bill inputs using deterministic arithmetic. No external tariff data is required.
- **Partially Supported:** The system can detect the component and include it in arithmetic reconciliation, but cannot independently verify the component's individual correctness.
- **Not Supported:** The system cannot verify the component because it requires external tariff data, official notifications, or information not available from the bill alone. These are reported as UNVERIFIABLE.

---

## Requirements to Expand Coverage

For each unsupported component to become supported:

1. Identify the official source document (NEPRA notification, SRO, gazette)
2. Access and independently verify the document
3. Extract applicable rates/rules with effective dates
4. Load into the versioned tariff dataset with full source metadata
5. Implement the deterministic calculation rule
6. Create test fixtures with independently verified expected values
7. Update this coverage matrix and `docs/supported-scope.md`
