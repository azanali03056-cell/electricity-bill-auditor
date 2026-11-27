# Tariff Source Register

**No tariff values are approved yet.** This file is a register of identified official sources, not a tariff table. Do not use any entry here for deterministic calculations until its verification_status is VERIFIED.

> [!CAUTION]
> Do not use AI model memory, blog posts, social posts, news articles, search snippets, or a prior year's tariff as a substitute for the applicable official notification. Record entries as UNVERIFIED until an authoritative document has been accessed and independently reviewed.

---

## 1. Identified Authoritative Sources

### 1.1 NEPRA — National Electric Power Regulatory Authority

| Attribute | Value |
|---|---|
| **Source Organization** | National Electric Power Regulatory Authority (NEPRA) |
| **Role** | Primary regulatory authority for electricity tariff determinations in Pakistan |
| **Official Website** | https://nepra.org.pk |
| **Tariff Section** | https://nepra.org.pk (Notifications & Tariff section) |
| **Document Types** | Tariff Determinations, Consumer-End Tariff Notifications (SRO series), Quarterly Tariff Adjustments (QTA), Fuel Charge Adjustments (FCA) |
| **Verification Status** | UNVERIFIED — website identified but specific notification documents not yet independently accessed and reviewed |

#### Known NEPRA Notification Types

| Notification Type | Description | Frequency | Applies To |
|---|---|---|---|
| Annual Tariff Determination | Base tariff schedule (Annex-A) for all DISCOs | Annual (typically July) | All XWDISCOs |
| SRO Notifications | Federal government notifications implementing NEPRA determinations | As issued | Specific DISCOs or all |
| Quarterly Tariff Adjustment (QTA) | Capacity cost and system loss adjustments | Quarterly | All consumers (non-lifeline) |
| Monthly Fuel Charge Adjustment (FCA) | Fuel cost variation pass-through | Monthly | All consumers |

#### FY 2024–25 Research Findings (UNVERIFIED)

The following information was gathered from web research and has NOT been independently verified against the actual NEPRA notification document:

- **Average base rate:** Approximately Rs. 35.50/kWh (reported ~19% increase over FY 2023–24)
- **Residential tariff structure:** General Supply A-1 with protected/unprotected consumer categories
- **Lifeline consumers:** Up to 50 and 50–100 unit subsidized slabs
- **Protected consumers:** Consumption ≤ 200 units consistently for past 6 months — lower rates
- **Unprotected consumers:** Above 200 units, progressive slab rates up to 700+ units
- **Fixed charges:** Applied based on sanctioned load or consumption brackets
- **QTA values:** Specific negative quarterly adjustments reported (e.g. -Rs. 1.5538/kWh, -Rs. 1.8881/kWh in some quarters) for non-lifeline/non-prepaid categories
- **FCA:** Monthly, variable based on fuel mix (coal, LNG, furnace oil, imports)

> [!WARNING]
> The rates, slab boundaries, and adjustment values above are from search results, NOT from verified NEPRA notification documents. They must NOT be used in calculations. Each value needs to be verified against the actual SRO/notification Annex-A before being loaded into the tariff dataset.

### 1.2 Government of Pakistan — Ministry of Energy (Power Division)

| Attribute | Value |
|---|---|
| **Source Organization** | Ministry of Energy (Power Division), Government of Pakistan |
| **Role** | Issues S.R.O notifications implementing NEPRA tariff determinations |
| **Official Website** | https://energy.gov.pk (not independently verified) |
| **Document Types** | S.R.O notifications, policy directives |
| **Verification Status** | UNVERIFIED |

### 1.3 Distribution Companies (DISCOs)

| Attribute | Value |
|---|---|
| **Source Organization** | Individual DISCOs (LESCO, FESCO, IESCO, MEPCO, GEPCO, PESCO, HESCO, SEPCO, QESCO, TESCO) |
| **Role** | Secondary sources; implement NEPRA/government tariff notifications |
| **Document Types** | Consumer tariff schedules on DISCO websites |
| **Verification Status** | UNVERIFIED — not authoritative without matching NEPRA notification |
| **Limitation** | DISCO websites may show outdated or summarized tariffs; always cross-reference with NEPRA |

---

## 2. Source Verification Workflow

Before any tariff entry can be marked VERIFIED:

1. **Identify** the specific NEPRA notification/SRO document
2. **Access** the document from the official source (nepra.org.pk or gazette)
3. **Record** document title, notification number, date, effective date
4. **Extract** applicable slab rates, fixed charges, tax rules from the specified Annex/Table/Section
5. **Cross-reference** with at least one other official source (e.g. SRO matching the NEPRA determination)
6. **Record** who verified, date of verification, exact page/table/section used
7. **Check** effective date range — ensure the notification has not been superseded
8. **Document** any gaps, exclusions, or ambiguities in the source
9. **Update** the tariff dataset entry with `verification_status = VERIFIED`

### Verification Record Template

| Field | Value |
|---|---|
| Source Document Title | |
| Notification/SRO Number | |
| Document Date | |
| Effective Start | |
| Effective End / Superseded Date | |
| Provider(s) | |
| Consumer Category | |
| Page/Table/Section Used | |
| Verified By | |
| Verification Date | |
| Cross-Reference Source | |
| Gaps / Exclusions | |
| Dataset Version | |

---

## 3. Source Priority Rules

When resolving tariff questions:

1. **NEPRA official notifications and tariff determinations** — highest authority
2. **Government of Pakistan SRO notifications** — legal implementation of NEPRA decisions
3. **Official DISCO tariff schedules** — useful for discovery, but must match a NEPRA notification
4. **All other sources (news, blogs, AI summaries, Scribd uploads)** — for discovery only; never authoritative evidence

If sources conflict, the most recent NEPRA notification takes precedence. If the conflict cannot be resolved, mark the entry as UNVERIFIED and document the conflicting sources.

---

## 4. Currently Catalogued Sources

### Entry Template

```
Source ID: (auto-assigned)
Organization: 
Document Title:
Official URL:
Document Date:
Effective Date:
Expiry/Superseded Date:
Provider:
Consumer Category:
Tariff Type:
Relevant Section:
Verification Status: UNVERIFIED
Verification Date:
Verified By:
Limitations:
```

### CAT-001: NEPRA FY2024–25 Tariff Determination (Domestic)

| Field | Value |
|---|---|
| Source ID | CAT-001 |
| Organization | NEPRA |
| Document Title | Consumer-End Tariff Determination for XWDISCOs FY 2024–25 (Annex-A) |
| Official URL | https://nepra.org.pk (specific document URL not yet obtained) |
| Document Date | Approximately July 2024 |
| Effective Date | Approximately July 2024 |
| Expiry/Superseded Date | Unknown — likely superseded by FY 2025–26 determination |
| Provider | All XWDISCOs |
| Consumer Category | Residential / Domestic (A-1) |
| Tariff Type | Slab-based variable + fixed charges |
| Relevant Section | Annex-A, Schedule of Tariff |
| Verification Status | **UNVERIFIED** |
| Verification Date | — |
| Verified By | — |
| Limitations | Specific document URL, exact slab rates, exact fixed charge amounts not independently accessed |

### CAT-002: NEPRA Quarterly Tariff Adjustment Notifications

| Field | Value |
|---|---|
| Source ID | CAT-002 |
| Organization | NEPRA |
| Document Title | Quarterly Tariff Adjustment Determinations (various quarters FY 2024–25) |
| Official URL | https://nepra.org.pk |
| Document Date | Various (quarterly) |
| Effective Date | Various (per quarter) |
| Expiry/Superseded Date | Each quarter supersedes the previous |
| Provider | All XWDISCOs |
| Consumer Category | All (non-lifeline, non-prepaid) |
| Tariff Type | Quarterly adjustment (Rs./kWh) |
| Relevant Section | QTA Determination documents |
| Verification Status | **UNVERIFIED** |
| Limitations | Specific adjustment amounts not independently verified from source documents |

### CAT-003: NEPRA Monthly Fuel Charge Adjustments

| Field | Value |
|---|---|
| Source ID | CAT-003 |
| Organization | NEPRA |
| Document Title | Monthly Fuel Charge Adjustment Determinations |
| Official URL | https://nepra.org.pk |
| Document Date | Monthly |
| Effective Date | Monthly (following month's billing) |
| Provider | All XWDISCOs |
| Consumer Category | All |
| Tariff Type | FCA (Rs./kWh) |
| Verification Status | **UNVERIFIED** |
| Limitations | Monthly values change; each month's FCA needs separate verification |

---

## 5. Evidence Gaps

The following evidence is needed before any tariff entry can be marked VERIFIED:

1. ☐ Actual NEPRA Annex-A document for FY 2024–25 domestic tariff schedule with slab boundaries and rates
2. ☐ Corresponding Government SRO notification number and date
3. ☐ Current effective QTA value and applicable notification
4. ☐ Current effective FCA value and applicable notification
5. ☐ Fixed charge schedule by sanctioned load bracket
6. ☐ Tax/levy rates (GST, E.D., TV Fee, Further Tax) with applicable notification references
7. ☐ Protected vs unprotected consumer qualification criteria with source
8. ☐ Lifeline consumer eligibility criteria with source
9. ☐ Confirmation whether FY 2025–26 determination has superseded FY 2024–25
