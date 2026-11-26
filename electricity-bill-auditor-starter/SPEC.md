# Electricity Bill Auditor & Complaint Agent

**Project codename:** Electricity Bill Auditor  
**Buildathon:** DevFest Pakistan 2026 — Agents of Change  
**Specification status:** v0.1 — initial scope; unresolved items are intentionally marked TBD  
**Last updated:** 26 November 2026

## 1. Product thesis

Electricity consumers often receive a bill without a clear way to independently check the readings, units, billing period, arithmetic, and supporting charges before raising a dispute. Existing complaint channels help consumers submit and track complaints; this project addresses the earlier gap: **understanding what can be checked, identifying evidence-backed discrepancies, and preparing a clear complaint package when needed.**

The product is an AI-assisted consumer bill auditor. It is not a regulator, utility, lawyer, or official complaint-submission service.

## 2. Target user and pilot scope

- **Primary user:** A domestic electricity consumer in Pakistan who wants to understand and check a bill.
- **Initial geography:** Pakistan; pilot utility/distribution company is **TBD pending verified bill samples and official tariff documentation**. Faisalabad/FESCO is a candidate, not an approved assumption.
- **Initial bill formats:** Exactly two verified bill layouts, to be selected after obtaining genuine, appropriately anonymized samples. The two formats may be different layouts from the same utility; do not expand to two utilities merely to claim wider coverage.
- **Language:** English and Urdu explanations. The original extracted bill values remain unchanged and are shown alongside normalized values.
- **Supported file types:** PDF, JPG, JPEG, PNG, subject to implementation and upload limits.

## 3. User problem and product outcome

A user should be able to upload a bill, confirm any uncertain extracted fields, see independent calculations and reconciliation results, understand findings in plain Urdu or English, and export an evidence-based complaint draft/checklist.

The product must answer these questions:
1. What information did the system read from the bill?
2. Which values are uncertain and need confirmation?
3. Which calculations can be independently reproduced?
4. Which bill components reconcile, which do not, and which cannot yet be verified?
5. What evidence should the consumer collect or include if they contact the utility?

## 4. Core user journey

1. User opens the auditor and uploads one electricity bill.
2. Backend validates file type, size, and readability; unsupported/corrupt files fail safely.
3. Extraction service proposes structured fields and field-level confidence/evidence.
4. Validation service checks schema, value types, arithmetic relationships, and required fields.
5. User reviews and confirms low-confidence or ambiguous values. The system never silently guesses digits.
6. Deterministic audit engine checks supported readings, units, billing days, arithmetic, and only those tariff/charge rules backed by verified, effective-dated official sources.
7. Agent orchestrator chooses appropriate audit tools, gathers results, and produces a grounded explanation with explicit evidence and uncertainty.
8. User receives an editable Urdu or English complaint draft and an evidence checklist. The product does not submit the complaint.
9. User can download/share an audit report. Persistence/history is included only after the single-bill workflow is reliable.

## 5. MVP requirements (P0)

### 5.1 Bill upload and extraction
- Accept only documented file types and enforce configurable size/page limits.
- Extract only visible/legible fields; return `null` for unreadable or absent values.
- Preserve raw text/value and normalized value separately where normalization is needed.
- Attach per-field confidence and, where feasible, page/region or text evidence.
- Never convert a low-confidence digit into a confident value without user confirmation.

### 5.2 Structured validation
- Use a typed schema (Pydantic on the backend).
- Validate required fields, numeric ranges, date ordering, meter-reading consistency, and unit relationships.
- Distinguish missing, malformed, low-confidence, and inconsistent fields.
- Require user confirmation for material uncertain fields before dependent calculations.

### 5.3 Deterministic audit engine
- Calculate consumption from confirmed current/previous readings and a verified meter multiplier, if applicable.
- Check billing-period duration and unit arithmetic when the source fields permit it.
- Reconcile visible bill line-items and totals using deterministic arithmetic.
- Apply tariff/slab/fixed-charge/tax rules only when the exact applicable rule is documented in the versioned tariff source and the bill's consumer category and effective period are known.
- Produce component-level outcomes: `PASS`, `MISMATCH`, `UNVERIFIABLE`, or `NEEDS_USER_CONFIRMATION`.
- If the tariff or a charge rule is unsupported, explain that limitation and perform only the checks that are supported. Do not invent an expected total.

### 5.4 Agentic investigation and explanation
- The agent must be a real workflow component, not a chat interface that merely restates an LLM answer.
- It receives validated data and calls approved audit/retrieval tools, interprets their structured outputs, and builds an evidence-linked finding list.
- It must be able to decide that more user input is needed or that a result is unverifiable.
- It must not override deterministic calculation outputs or create new tariff values.
- Explanations are concise, bilingual, and distinguish observed facts from possible causes.

### 5.5 Complaint preparation
- Generate an editable complaint draft using only confirmed bill facts and verified process guidance.
- Include issue summary, bill identifiers as available, calculation/evidence, requested review, and attachment checklist.
- Do not fabricate complaint IDs, submission status, legal conclusions, deadlines, or guaranteed outcomes.
- Do not accuse a utility of fraud based solely on a discrepancy.

### 5.6 Report
- Download a report containing extracted/confirmed values, checks performed, outcomes, calculation details, sources/versions used, limitations, and complaint draft/checklist.
- Clearly label the report as an independent informational audit, not an official utility decision.

## 6. Finding taxonomy and wording

Use these labels consistently:

- **Verified mismatch:** A reproducible arithmetic/data inconsistency supported by confirmed bill fields or a verified rule.
- **Potential anomaly:** A pattern that merits review but does not establish an error or its cause.
- **Unverifiable:** Required tariff, rule, bill field, or evidence is unavailable or unsupported.
- **Check passed:** The performed check reconciled within its defined rule/tolerance.
- **Needs confirmation:** A material field is ambiguous or low-confidence.

Never use “fraud”, “overcharged”, or “illegal” as a conclusion unless supported by an authoritative determination. Prefer “possible discrepancy” and describe exactly what was compared.

## 7. Out of scope for the initial release

- Automatic complaint submission or claiming integration with a utility/NEPRA system.
- All Pakistan DISCOs or all consumer categories.
- Commercial, industrial, agricultural, net-metering, solar-export, or complex TOU cases unless separately verified and explicitly added.
- Legal advice, guaranteed refunds, guaranteed complaint outcomes, or predictions of a final utility decision.
- Automatic complaint tracking, bill payment, payment collection, or account modification.
- Voice assistant/TTS, advanced analytics, and chatbot-first design.

## 8. Technical architecture (proposed; subject to credit and deployment verification)

- **Frontend:** Next.js + TypeScript + Tailwind CSS.
- **Backend:** FastAPI + Python.
- **AI extraction/orchestration:** Gemini multimodal through Vertex AI, only after confirming the buildathon credit/account configuration covers the selected service and region. If not, stop and document an approved alternative before enabling billing.
- **Validation/calculation:** Python, Pydantic, and deterministic audited functions. These are not delegated to the LLM.
- **Persistence:** Firestore, only for records required by the product.
- **Authentication:** Firebase Authentication if accounts are needed for the MVP.
- **File storage:** Google Cloud Storage or Firebase Storage with private access and ownership checks.
- **Deployment:** Cloud Run, subject to credit and quota verification.
- **Tests:** pytest for backend logic; frontend tests for critical upload/review/results states.

Architecture principle: the browser calls the backend; secrets stay server-side. The backend coordinates extraction, validation, deterministic calculations, approved retrieval, and report generation. Do not expose Vertex/Gemini credentials in browser code.

## 9. Data model (initial)

### Audit
- `audit_id`
- `owner_id` or guest-session identifier
- `created_at`
- `status`
- `utility_name` (nullable until confirmed)
- `bill_format_id`
- `source_file_ref` (private storage reference; not a public URL)
- `extracted_fields`
- `confirmed_fields`
- `validation_issues`
- `audit_results`
- `source_versions`
- `report_ref`

### Extracted field
- `field_name`
- `raw_value`
- `normalized_value`
- `confidence` (calibrated numeric value or defined categorical band)
- `evidence` (page/region/text reference when available)
- `status`: `CONFIDENT`, `NEEDS_CONFIRMATION`, `MISSING`, `UNREADABLE`

### Audit finding
- `finding_id`
- `check_id`
- `status`
- `severity` (only where defined)
- `observed_values`
- `expected_or_reconciliation_rule`
- `calculation_trace`
- `source_reference` (nullable)
- `explanation_en`
- `explanation_ur`
- `limitations`

Do not store unnecessary personal data. Define retention/deletion behavior before public deployment.

## 10. Agent tools and permitted actions

Initial tools may include:
- `calculate_consumption(confirmed_reading_fields)`
- `check_billing_period(confirmed_dates)`
- `reconcile_bill_components(confirmed_line_items)`
- `calculate_supported_tariff(category, units, billing_period, tariff_version)`
- `compare_previous_bill(current_audit, prior_audit)` (stretch)
- `retrieve_official_guidance(topic, jurisdiction, effective_date)`
- `build_evidence_checklist(findings)`

Every tool returns structured data, source/version where relevant, and explicit errors/unsupported states. Tool invocation and outputs must be logged without unnecessarily retaining sensitive bill contents.

## 11. Data/source policy

- Tariff data must come from an official notification/document, not model memory or unofficial summaries.
- Every tariff rule must record source title, issuing authority, source URL/file, notification/publication date, effective-from/effective-to dates, consumer category, unit, and version.
- Complaint-route guidance must cite the official authority and be rechecked before release.
- If sources conflict, are incomplete, or do not cover the bill period/category, mark the item `UNVERIFIABLE` and explain why.
- Keep source documents and a human-readable coverage matrix in `docs/`.

## 12. Security, privacy, and abuse prevention

- Validate extension, MIME/content signature, file size, page count, and parseability.
- Store uploads privately; use short-lived access links only where needed.
- Enforce audit ownership on every read/write operation.
- Keep API keys and service credentials out of source control and client bundles.
- Apply request limits and reasonable rate controls.
- Sanitize filenames and never trust user-supplied paths.
- Avoid logging full bills, CNICs, addresses, reference numbers, or other personal identifiers.
- Provide a clear privacy/retention statement and deletion path before public user testing.

## 13. Evaluation and acceptance criteria

Create an annotated set of test bills for each supported layout. Each fixture must have expected field values and independent expected calculations/reconciliations. Use only bills the team is authorized to use and redact personal identifiers.

Minimum release gates:
1. Every supported fixture parses or fails with a clear, safe reason.
2. Critical fields are never silently guessed; ambiguous values trigger confirmation.
3. Deterministic calculations match independently checked expected results for all supported test cases.
4. Unsupported tariff/category/charge scenarios return `UNVERIFIABLE`, not fabricated estimates.
5. Findings show their inputs and calculation trace.
6. Complaint drafts contain no unsupported legal claims, deadlines, or submission assertions.
7. Cross-user access tests confirm one user cannot retrieve another user's audits/files.
8. Deployment smoke test proves upload → extraction → confirmation → audit → explanation → report on a real supported test bill.

Track, do not fabricate: field-level extraction accuracy, critical-field completeness, confirmation rate, arithmetic test pass rate, false-positive rate, unsupported-claim count, end-to-end success rate, and average processing time.

## 14. Open decisions — must be resolved with evidence

| Decision | Status | Evidence required |
|---|---|---|
| Pilot utility/provider | TBD | Real sample bills and matching official tariff/consumer guidance |
| Two supported bill layouts | TBD | Two representative, readable, authorized sample bills and layout notes |
| Applicable consumer category | TBD | Sample bill and official tariff category definition |
| Tariff coverage | TBD | Effective-dated official notifications and component coverage matrix |
| Vertex AI credit coverage | TBD | Buildathon credit terms, billing account/project verification, service/region availability |
| Guest vs account-first flow | Proposed: guest single-bill audit first | Security/privacy and implementation time assessment |
| Report format | Proposed: PDF | Library/rendering test and deadline assessment |

Do not mark an open decision complete from assumption.

## 15. Deadline-driven priority

- **P0:** One verified pilot scope; one end-to-end bill; upload; extraction; confirmation; deterministic checks; agent investigation; bilingual findings; complaint draft; downloadable report; deployed demo.
- **P1:** Second verified layout; robust evaluation set; polished mobile experience; previous-bill comparison.
- **P2:** Multi-utility coverage, accounts/history extras, voice, advanced analytics, automated tracking.

Cut P2 before weakening correctness, privacy, testing, or the working end-to-end flow.

## 16. Definition of done

The MVP is done only when the deployed product can process an authorized bill in a supported layout end-to-end; each result is traceable to confirmed inputs and deterministic checks or an identified official source; uncertainty is visible; the agent uses tools to investigate rather than invent; a useful complaint package/report is generated; tests and security checks pass; and the README/demo explain limitations honestly.
