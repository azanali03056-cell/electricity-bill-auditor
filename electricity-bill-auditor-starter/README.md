# Electricity Bill Auditor & Complaint Agent

An AI-assisted electricity bill auditing project for DevFest Pakistan 2026 — Agents of Change.

**Current state:** specification and project setup only. No application functionality is implemented yet.

## Start here
1. Read `SPEC.md` and `AGENTS.md`.
2. Resolve the open decisions in Section 14 of `SPEC.md` using verified bill samples and official documents.
3. Complete `docs/setup-checklist.md`, including evidence that the buildathon credits are redeemed and the intended Google Cloud services are covered.
4. Do not implement Gemini extraction or frontend screens before the supported bill scope and deterministic audit rules are documented.

## Proposed stack
Next.js + TypeScript, FastAPI + Python, Gemini through Vertex AI (only after credit coverage is verified), Firestore, Firebase Auth/Storage where required, and Cloud Run.

## Current limitations
No tariff has been approved or loaded. No utility/provider or bill layout is yet confirmed. This repository must not be represented as a working auditor until the implementation and acceptance tests in `SPEC.md` are complete.
