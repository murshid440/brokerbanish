# Changelog

## 0.1.1 — Unreleased

- Every tracked request gets a case ID; outcomes and ICO packs address a
  case, never "the latest for this broker". Terminal outcomes need an
  explicit correction with a reason; history is append-only.
- Deadlines run from receipt / identity-confirmation dates, are labelled
  provisional until receipt is recorded, and extension notices are
  validated as notified within the first month.
- `letter` prompts for personal details by default so they stay out of
  shell history; optional Article 17 ground; letter files are created
  `0600` and refuse symlinks.
- Registry honesty: entries list as UNVERIFIED seeds and
  `validate-registry` reports the unverified count.
- ICO pack renders the recorded chronology, missing-evidence list, and
  premature-complaint warnings.

## 0.1.0 — Unreleased

- Initial release candidate.
