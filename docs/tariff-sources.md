# Tariff Source Register

**No tariff values are approved for deterministic calculations yet.** This file is a structured register of identified and inspected official sources, not a tariff rate table. Do not use any entry here for deterministic calculations until a corresponding verified dataset is approved with `verification_status = VERIFIED`.

> [!CAUTION]
> Do not use AI model memory, blog posts, social posts, news articles, search snippets, or a prior year's tariff as a substitute for the applicable official notification. Every source record below distinguishes between publication discovery, document inspection, applicability verification, and numerical value verification.

---

## 1. Authoritative Sources Overview

### 1.1 NEPRA — National Electric Power Regulatory Authority

| Attribute | Value |
|---|---|
| **Source Organization** | National Electric Power Regulatory Authority (NEPRA) |
| **Role** | Primary regulatory authority for electricity tariff determinations in Pakistan |
| **Official Website** | https://nepra.org.pk |
| **FESCO Tariff Archive** | https://nepra.org.pk/tariff/Distribution%20FESCO.php |
| **Document Types** | Tariff Determinations, Consumer-End Tariff Notifications (S.R.O. series), Quarterly Tariff Adjustments (QTA), Monthly Fuel Charge Adjustments (FCA), Use of System Charges (UoSC) |

### 1.2 Government of Pakistan — Ministry of Energy (Power Division)

| Attribute | Value |
|---|---|
| **Source Organization** | Ministry of Energy (Power Division), Government of Pakistan |
| **Role** | Issues Federal Government S.R.O. notifications in the Official Gazette implementing NEPRA consumer-end tariff determinations and tariff rationalization motions under Section 31(7) of the NEPRA Act, 1997 |
| **Official Website** | https://energy.gov.pk (not independently accessed; notifications accessed via NEPRA archive) |

### 1.3 Distribution Companies (DISCOs)

| Attribute | Value |
|---|---|
| **Source Organization** | Individual DISCOs (e.g., FESCO, LESCO, IESCO, MEPCO, GEPCO, PESCO, HESCO, SEPCO, QESCO, TESCO, HAZECO) |
| **Role** | Secondary sources; implement NEPRA/Federal Government tariff notifications |
| **Limitation** | DISCO websites may show summarized or lagging schedules; always cross-reference against NEPRA and Official Gazette S.R.O. notifications |

---

## 2. Verification Levels & Workflow

This register tracks four distinct verification stages for every document:

1. **`PUBLICATION_FOUND`** — Official PDF located on `nepra.org.pk` and archived URL recorded.
2. **`DOCUMENT_INSPECTED`** — PDF text or page scans directly read; authority, identifiers, dates, structure, and exclusions extracted.
3. **`APPLICABILITY_VERIFIED`** — Applicability to FESCO and Domestic A-1 (or non-applicability) established from the document's text.
4. **`VALUES_INDEPENDENTLY_VERIFIED`** — Numerical rates, slab boundaries, fixed charges, and cross-checks independently verified and approved for dataset entry (not yet performed for any source).

Before any tariff dataset entry can be marked `VERIFIED` in code/data:
1. Identify and access the official NEPRA determination and corresponding S.R.O. notification.
2. Confirm effective date range and check for subsequent modifications or superseding S.R.O.s.
3. Cross-reference base tariff, active QTA, active FCA, and applicable taxes/surcharges.
4. Document exclusions, conditions (e.g., Protected vs. Unprotected, Lifeline, ToU vs. Non-ToU, Sanctioned Load / MDI rules), and gaps.
5. Perform independent human review of numerical values before loading into `TariffDataset`.

---

## 3. Source Priority Rules

1. **NEPRA official notifications and tariff determinations** — highest regulatory authority.
2. **Government of Pakistan S.R.O. notifications** — legal implementation of NEPRA decisions in the Official Gazette.
3. **Official DISCO tariff schedules** — secondary discovery only; must match an active S.R.O. / NEPRA notification.
4. **All other sources (news, blogs, AI summaries, third-party calculators)** — never authoritative evidence.

If sources conflict or a later modification exists, the most recent effective S.R.O. / NEPRA notification takes precedence. If applicability for a billing period is ambiguous, the calculation must remain `UNVERIFIABLE`.

---

## 4. Official Source Register (FESCO Domestic A-1 Pilot Investigation)

### SRC-001: S.R.O. 41(I)/2026 — FESCO Consumer-End Tariff Notification (CY 2026)

| Field | Value |
|---|---|
| **Source ID** | SRC-001 |
| **Issuing Authority** | Government of Pakistan, Ministry of Energy (Power Division) |
| **Notification / Decision Number** | `S.R.O. 41(I)/2026` (amending `S.R.O. 376(I)/2018` dated 22 March 2018) |
| **Official URL** | https://nepra.org.pk/tariff/Tariff/Notifications/2026/01%20Jan/S.R.O.%2041%281%292026%20dated%2013.01.2026.pdf |
| **Document Publication Date** | 13 January 2026 |
| **Underlying Decision Date(s)** | 07 January 2026 (NEPRA FESCO tariff & Power Purchase Price decisions); 12 January 2026 (NEPRA final uniform tariff motion decision) |
| **Effective-From Date** | 01 January 2026 (explicitly stated in Paragraph 4) |
| **Effective-To / Superseded Date** | Not stated; **modified** by `S.R.O. 279(I)/2026` (SRC-002) dated 12 February 2026 |
| **Applicable DISCOs** | FESCO specifically |
| **Applicable Consumer Categories** | All consumer categories in `Annex-A-1`, `Annex-B-1`, `Annex-A`, `Annex-B` (including Domestic A-1) |
| **Tariff / Adjustment Type** | Base consumer-end tariff schedule (CY 2026) |
| **Document Type** | Final Federal Government S.R.O. notification (100-page scanned PDF) |
| **Relevant Sections / Annexes** | Cover notification (p. 1); `Annex-A-1`, `Annex-B-1`, `Annex-A`, `Annex-B` |
| **Domestic A-1 Applicability** | **APPLIES** (for January 2026 / prior to `S.R.O. 279(I)/2026` modification) |
| **Exclusions / Conditions** | Targeted subsidy modifications reflected in variable charges specified in `Annex-A-1` and `Annex-B-1` from time to time |
| **Verification Stage** | `DOCUMENT_INSPECTED` (Page 1 inspected via extracted scan; Pages 2–100 are CCITT-scanned images without OCR text layer) |
| **Limitations / Manual Review Needed** | Pages 2–100 lack an embedded OCR text layer; full visual/OCR inspection of FESCO's `Annex-A-1` in this PDF is required if auditing January 2026 bills prior to `S.R.O. 279(I)/2026`. Numerical values not extracted or verified. |

---

### SRC-002: S.R.O. 279(I)/2026 — Tariff Rationalization & Domestic Fixed Charges (XWDISCOs & KE)

| Field | Value |
|---|---|
| **Source ID** | SRC-002 |
| **Issuing Authority** | Government of Pakistan, Ministry of Energy (Power Division) |
| **Notification / Decision Number** | `S.R.O. 279(I)/2026`, notifying NEPRA Decision `No. NEPRA/R/DG(Trf)/TRF-100/2935-57` |
| **Official URL** | https://nepra.org.pk/tariff/Tariff/Notifications/2026/02%20Feb/S.R.O.%20279%281%292026%20dated%2012-02-2026.pdf |
| **Document Publication Date** | 12 February 2026 |
| **Underlying Decision Date(s)** | 11 February 2026 (NEPRA Decision, 51 pages); Federal Cabinet approval `Case No. 89/Rule-19/2026/111` dated 04 February 2026 |
| **Effective-From Date** | Not stated as a separate effective-date clause on p. 1; `Annex-A-1` notes *"For the month of February 2026..."*, indicating applicability from February 2026 |
| **Effective-To / Superseded Date** | Not stated; check subsequent 2026 S.R.O.s (e.g., `S.R.O. 2100(I)/2026` listed on FESCO archive) |
| **Applicable DISCOs** | All 11 XWDISCOs (including **FESCO**) and K-Electric |
| **Applicable Consumer Categories** | All consumer categories in `Annex-A`, `Annex-A-1`, `Annex-B`, `Annex-B-1`, `Annex-C`, and revised `Annex-II` & `Annex-III` |
| **Tariff / Adjustment Type** | Base tariff rationalization (recalibration of fixed charges and variable charges) |
| **Document Type** | Final Federal Government S.R.O. notification with full NEPRA Decision (54-page scanned PDF) |
| **Relevant Sections / Annexes** | Cover notification (p. 1); NEPRA forwarding letter (pp. 2–3); Decision (pp. 4–13 / internal pp. 1/51–10/51); `Annex-A` (p. 14 / 11/51); `Annex-A-1` (pp. 15–16 / 12/51–13/51) |
| **Domestic A-1 Applicability** | **APPLIES** — explicitly covers `A-1 General Supply Tariff - Residential` (Protected: Up to 50 Lifeline, 51–100 Lifeline, 01–100, 101–200; Un-Protected: 01–100, 101–200, 201–300, 301–400, 401–500, 501–600, 601–700, Above 700; Sanctioned load 5 kW & above ToU Peak/Off-Peak; Pre-Paid Residential; Temporary Supply E-1(i)) |
| **Exclusions / Conditions** | 1. **Modifies** `S.R.O. 41(I)/2026` to `52(I)/2026` dated 13 Jan 2026.<br>2. Introduces/revises **fixed charges for all domestic consumers except lifeline consumers**.<br>3. Protected consumers receive benefit of one previous slab only; lifeline consumers receive no slab benefit.<br>4. Non-ToU domestic fixed charges based on sanctioned load; ToU domestic fixed charges based on 50% of sanctioned load or actual MDI, whichever is higher (50% of sanctioned load in Feb 2026 where MDI unavailable).<br>5. Minimum monthly customer charge applies under A-1 unless monthly fixed charges are applicable. |
| **Verification Stage** | `APPLICABILITY_VERIFIED` (Cover notification, Decision, and `Annex-A` / `Annex-A-1` inspected via extracted page scans) |
| **Limitations / Manual Review Needed** | Exact effective date within/around February 2026 and whether any later 2026 S.R.O. (such as `S.R.O. 1410(I)/2026` or `S.R.O. 2100(I)/2026` visible in the FESCO archive) subsequently modified A-1 rates must be checked. Numerical values not extracted or verified. |

---

### SRC-003: S.R.O. 1501(I)/2026 — 2nd Quarter CY 2026 Periodic Adjustment (QTA)

| Field | Value |
|---|---|
| **Source ID** | SRC-003 |
| **Issuing Authority** | NEPRA (under Proviso (ii) to Section 31(7) of the NEPRA Act, 1997, as amended by Act XIV of 2021) |
| **Notification / Decision Number** | `S.R.O. 1501(I)/2026` (Gazette notification `No. NEPRA/TRF-Notifications/2nd-QA/CY-2026/` dated 07 September 2026) |
| **Official URL** | https://nepra.org.pk/tariff/Tariff/Notifications/2026/09%20Sep/SRO%201501%28I%29-2026%20Dated%2007-09-2026.pdf |
| **Document Publication Date** | 07 September 2026 |
| **Underlying Decision Date(s)** | 04 September 2026 (Decision in the matter of Requests filed by XWDISCOs for Periodic Adjustment in Tariff for 2nd Quarter of CY 2026, covering April–June 2026) |
| **Effective-From Date** | September 2026 |
| **Effective-To / Superseded Date** | November 2026 (3-month recovery window: September, October, and November 2026; if bills were already issued before notification, applied in subsequent month) |
| **Applicable DISCOs** | All 11 XWDISCOs (including **FESCO**) and K-Electric |
| **Applicable Consumer Categories** | All consumer categories **except** lifeline consumers, units billed under the Incremental Consumption Package, and prepaid consumers |
| **Tariff / Adjustment Type** | Quarterly Tariff Adjustment (QTA) — uniform positive per-kWh adjustment |
| **Document Type** | Final NEPRA Gazette Notification + Complete Authority Decision (14-page OCR PDF) |
| **Relevant Sections / Annexes** | Gazette Notification (p. 1, paras 1–5); Authority Decision (pp. 2–11, paras 1–35); Plant-wise Capacity Summary Q-2 CY 2026 (pp. 12–13); PCPP Gazette forwarding letter (p. 14) |
| **Domestic A-1 Applicability** | **APPLIES** to standard non-lifeline, non-prepaid Domestic A-1 consumers (for Sept–Nov 2026 billing); **EXEMPT** for Domestic A-1 Lifeline and Prepaid consumers |
| **Exclusions / Conditions** | Excludes lifeline consumers, Incremental Consumption Package units, and prepaid consumers. Subject to court orders. |
| **Verification Stage** | `APPLICABILITY_VERIFIED` (Full PDF text extracted and inspected) |
| **Limitations / Manual Review Needed** | Time-bounded to Sept–Nov 2026; separate QTA notifications apply to earlier/later quarters (e.g., `S.R.O. 459` / `S.R.O. 953(I)/2026` on archive). Numerical value not verified for dataset entry. |

---

### SRC-004: S.R.O. 2094(I)/2026 & Decision — September 2026 Monthly FCA

| Field | Value |
|---|---|
| **Source ID** | SRC-004 |
| **Issuing Authority** | NEPRA (under fourth proviso of Section 31(7) of the NEPRA Act, 1997) |
| **Notification / Decision Number** | `S.R.O. 2094(I)/2026`; Decision forwarding ref `No. NEPRA/DG(Tariff)/TRF-100/MFPA/21785-804` |
| **Official URL** | https://nepra.org.pk/tariff/Tariff/Ex-WAPDA%20DISCOS/2026/TRF-100%20XWDISCOs%20FCA%20Sept-2026%2006-11-2026%2021785-804.PDF |
| **Document Publication Date** | 06 November 2026 |
| **Underlying Decision Date(s)** | 06 November 2026 (hearing held 29 October 2026 on CPPA-G request dated 15 October 2026) |
| **Effective-From Date** | Billing month of **November 2026** (calculated on units billed in **September 2026**; if Nov 2026 bills already issued, applied in subsequent month) |
| **Effective-To / Superseded Date** | Single billing month (November 2026); each month has its own FCA decision |
| **Applicable DISCOs** | All 11 XWDISCOs (including **FESCO**) and K-Electric |
| **Applicable Consumer Categories** | All consumer categories **except** lifeline consumers, Electric Vehicle Charging Stations (EVCS), and pre-paid electricity consumers who opted for pre-paid tariff |
| **Tariff / Adjustment Type** | Monthly Fuel Charges Adjustment (FCA) — uniform positive per-kWh adjustment |
| **Document Type** | Final NEPRA Decision + Dissenting Note (Member Law) + Gazette Notification `S.R.O. 2094(I)/2026` (17-page OCR PDF) |
| **Relevant Sections / Annexes** | Forwarding letter (p. 1); Decision & Order (pp. 2–10, para 24); CPPA-G energy purchase data (pp. 11–13); Dissenting Note (pp. 14–16); `S.R.O. 2094(I)/2026` (p. 17) |
| **Domestic A-1 Applicability** | **APPLIES** to standard non-lifeline, non-prepaid Domestic A-1 consumers in the November 2026 billing month (on September 2026 billed units); **EXEMPT** for Domestic A-1 Lifeline and Prepaid consumers |
| **Exclusions / Conditions** | Excludes lifeline consumers, EVCS, and prepaid consumers. **Does** apply to Incremental Consumption Package consumption. Must be shown separately on consumer bills. |
| **Verification Stage** | `APPLICABILITY_VERIFIED` (Full PDF text extracted and inspected) |
| **Limitations / Manual Review Needed** | Applies only to September 2026 consumption billed in November 2026; every other billing month requires its own FCA notification. Numerical value not verified for dataset entry. |

---

### SRC-005: S.R.O. 1780(I)/2026 — Uniform Use of System Charges (UoSC) / Grid Charges

| Field | Value |
|---|---|
| **Source ID** | SRC-005 |
| **Issuing Authority** | NEPRA (under Section 31(7) of the NEPRA Act, 1997) |
| **Notification / Decision Number** | `S.R.O. 1780(I)/2026` |
| **Official URL** | https://nepra.org.pk/tariff/Tariff/Notifications/2026/10%20Oct/SRO%201780%28I%29-2026%20Dated%2009-10-2026.pdf |
| **Document Publication Date** | 09 October 2026 |
| **Underlying Decision Date(s)** | I. 07 September 2026 (Uniform Application of UoSC); II. 18 December 2025 (XWDISCOs Petitions for Determination of UoSC / Grid Charges for FY 2025-26) |
| **Effective-From Date** | Not stated as a billing-month schedule; governs CTBCM open-access / wheeling transactions |
| **Effective-To / Superseded Date** | Not stated |
| **Applicable DISCOs** | All 11 XWDISCOs (including **FESCO**) and K-Electric |
| **Applicable Consumer Categories** | Bulk Power Consumers (BPCs) and open-access / wheeling consumers (`B-3`, `B-4`, `C-3`, `C-2(a)`, `C-2(b)`, `A-2(c)`, `A-3`, `D-2(b)`) |
| **Tariff / Adjustment Type** | Use of System Charges (UoSC) / Grid Charges / Wheeling Charges + Uniform T&D Losses for open access |
| **Document Type** | Final NEPRA Gazette Notification + Two Authority Decisions (45-page OCR PDF) |
| **Relevant Sections / Annexes** | Gazette Notification (p. 1); Uniform UoSC Decision & Order (pp. 2–14, para 17); FY 2025–26 Grid Charges Decision (pp. 15–45) |
| **Domestic A-1 Applicability** | **DOES NOT APPLY** to standard regulated Domestic A-1 consumers. (Note: Para 15.9 discusses an interim "additional charge" for K-Electric UoSC differential applying to all SOLR consumers, but establishes no Domestic A-1 tariff schedule.) |
| **Exclusions / Conditions** | Limited to CTBCM open-access / wheeling participants in listed industrial, commercial, bulk, and agricultural categories. |
| **Verification Stage** | `APPLICABILITY_VERIFIED` (Confirmed non-applicable to Domestic A-1 base/adjustment billing) |
| **Limitations / Manual Review Needed** | Excluded from FESCO Domestic A-1 pilot dataset; retain only as a negative applicability reference. |

---

### SRC-006: TRF-605 & TRF-606 — FESCO MYT Review Decision (14 July 2026)

| Field | Value |
|---|---|
| **Source ID** | SRC-006 |
| **Issuing Authority** | NEPRA |
| **Notification / Decision Number** | `No. NEPRA/R/ADG(Tariff)/TRF-605&TRF-606/11982-88` |
| **Official URL** | https://nepra.org.pk/tariff/Tariff/Ex-WAPDA%20DISCOS/2026/TRF-605%20TRF-606%20FESCO%20CONSUMER%20END%20TARIFF%20MYT%2014-07-2026%2011982-88.pdf |
| **Document Publication Date** | 14 July 2026 |
| **Underlying Decision Date(s)** | 14 July 2026 (hearing held 05 March 2026 on FESCO Motion for Leave for Review against 07 January 2026 decision) |
| **Effective-From / Effective-To** | Revenue requirement adjustment to be allowed as Prior Year Adjustment (PYA) in subsequent rebasing of consumer-end tariff |
| **Applicable DISCOs** | FESCO specifically |
| **Applicable Consumer Categories** | None directly (utility-level revenue requirement review) |
| **Tariff / Adjustment Type** | MYT Revenue Requirement Review (Post-Retirement Benefits, RoRB/Depreciation, Working Capital) |
| **Domestic A-1 Applicability** | **DOES NOT DIRECTLY APPLY** — contains no consumer-end Domestic A-1 slab or fixed-charge schedule |
| **Verification Stage** | `APPLICABILITY_VERIFIED` (Full 13-page PDF text extracted and inspected) |
| **Limitations / Manual Review Needed** | Documented to prevent mistaking this MYT revenue-requirement review for a consumer-end Domestic A-1 tariff schedule. |

---

## 5. Amendment & Supersession Relationships

```text
S.R.O. 376(I)/2018 (22 Mar 2018 — prior FESCO base tariff notification)
  │
  └── amended by S.R.O. 41(I)/2026 (SRC-001, pub. 13 Jan 2026, eff. 01 Jan 2026)
        │  [FESCO CY 2026 base tariff: Annex-A-1, B-1, A, B]
        │
        └── modified by S.R.O. 279(I)/2026 (SRC-002, pub. 12 Feb 2026)
               [XWDISCOs & KE rationalization: introduces/revises domestic fixed charges
                (except lifeline) & adjusts variable rates in Annex-A-1, B-1, A, B, C]
               │
               └── [OPEN CHECK] Later 2026 S.R.O.s on FESCO archive
                   (e.g., S.R.O. 1410(I)/2026, S.R.O. 2100(I)/2026) not yet inspected

Layered Periodic Adjustments (applicable to non-lifeline, non-prepaid Domestic A-1):
  • QTA (2nd Qtr CY 2026): S.R.O. 1501(I)/2026 (SRC-003) — bills for Sept, Oct, Nov 2026
  • FCA (Sept 2026 consumption): S.R.O. 2094(I)/2026 (SRC-004) — Nov 2026 billing month

Non-Applicable to Standard Domestic A-1:
  • S.R.O. 1780(I)/2026 (SRC-005) — CTBCM open-access / BPC UoSC only
  • TRF-605/606 MYT Review (SRC-006) — FESCO utility revenue requirement only
```

---

## 6. Evidence Gaps Before Any Tariff Entry Can Be Marked `VERIFIED`

1. ☐ **Later 2026 base-tariff S.R.O. check:** Inspect `S.R.O. 80(I)/2026`, `S.R.O. 1410(I)/2026`, and `S.R.O. 2100(I)/2026` from the FESCO archive to confirm whether `S.R.O. 279(I)/2026` remains the active Domestic A-1 base schedule or was subsequently modified.
2. ☐ **January 2026 OCR gap:** Pages 2–100 of `S.R.O. 41(I)/2026` (SRC-001) are CCITT-scanned images without OCR; inspect FESCO's `Annex-A-1` pages if pre-12-Feb-2026 bills are in scope.
3. ☐ **Independent numerical verification:** Human review and cross-check of every Domestic A-1 slab boundary, variable rate, and fixed-charge bracket in `S.R.O. 279(I)/2026` `Annex-A-1` (plus `S.R.O. 1501(I)/2026` QTA and `S.R.O. 2094(I)/2026` FCA).
4. ☐ **Statutory taxes, duties, and surcharges:** Identify and verify official Federal/Provincial notifications for GST, Electricity Duty, Income Tax / Further Tax, PTV Fee, and Financing Cost / Debt Service Surcharge (DSS / PHL).
5. ☐ **Other months' QTA & FCA coverage:** Verify the specific QTA and FCA notifications for every billing month in the target pilot window (not just Q2 CY 2026 and Sept 2026 FCA).
6. ☐ **Protected & Lifeline qualification rules:** Obtain official NEPRA / MoE text defining 6-month historical consumption rules for Protected vs. Unprotected and Lifeline eligibility, and confirm whether FESCO bills expose enough history to verify them deterministically.
7. ☐ **FESCO bill format verification:** Inspect redacted real/sample FESCO Domestic A-1 bills to confirm exact field labels (Sanctioned Load vs. MDI, Protected/Unprotected indicator, FCA billing month vs. consumption month, QTA line item, taxes/surcharges).
