# Privacy Notes

## Data Processed

The linter may process draft white paper text, issuer descriptions, token descriptions, risk disclosures, reserve details, redemption procedures, file hashes and generated review artifacts.

## Demo Boundary

The bundled examples are fictional synthetic fixtures. Do not use real issuer names, authority correspondence, launch dates, token economics or confidential legal comments in public demos.

## Local Processing

The core linter runs locally and does not require external LLM or network processing.

## Hosted checker

The app in `web/` sends a JSON or XHTML draft to its own server so the same linter can run there. A Word (`.docx`) draft is checked in the browser and is not uploaded. The check does not call a language model, and the draft is not sent to another service. An anonymous check is not stored. A signed-in viewer's JSON or XHTML check is stored in that app's database for that viewer. A Word check is not stored. The GitHub Pages playground is separate and still runs in the browser.

## Generated Artifacts

Audit logs, remediation reports, coverage matrices, batch packs and manifests can reveal sensitive draft content or file provenance. Keep artifacts from real documents outside the repository.

## Human Review

The tool produces first-pass review artifacts. It does not certify a white paper, approve a notification or replace lawyer review.
