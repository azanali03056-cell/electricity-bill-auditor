# Phase 0 — Setup checklist

## GitHub and local workspace
- [ ] Create a private repository named `electricity-bill-auditor`.
- [ ] Initialize it with this starter package; keep the default branch protected if practical.
- [ ] Clone it locally and open the folder in Antigravity.
- [ ] Confirm `SPEC.md`, `AGENTS.md`, `README.md`, `.env.example`, and `docs/` are at repository root.
- [ ] Create `.gitignore` before adding local credentials, uploads, or environment files.
- [ ] Make the initial commit: `docs: add product specification and agent rules`.

## Google Cloud and buildathon credits
- [ ] Create or select the Google Cloud project dedicated to this buildathon.
- [ ] Redeem the official buildathon credits using the official event instructions.
- [ ] Save a screenshot showing redemption/credit availability for submission evidence. Redact sensitive account information.
- [ ] Verify the credit balance, expiry date, eligible services, eligible regions, and billing account/project association.
- [ ] Verify whether Vertex AI Gemini requests are covered by those credits. Do not infer this from the presence of a Gemini API key or the existence of credits.
- [ ] Verify quotas and API enablement for each planned service before building against it.
- [ ] Set budget alerts/usage monitoring where available. A budget alert is not a hard spending cap.
- [ ] Do not enable paid services or add a payment method without understanding the billing implications and obtaining the account holder's approval where required.

## Evidence and setup record
Record the following in `docs/cloud-setup.md` (do not include secrets): project ID, region, credit redemption date, displayed balance/expiry, eligible services, verified Vertex AI coverage, enabled APIs, quotas checked, and screenshot filename/location.
