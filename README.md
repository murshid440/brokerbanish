# BrokerBanish

**Send UK data brokers deletion requests — and track what happened.**

BrokerBanish is an open, UK-first data-broker removal kit: a curated UK
registry, ready-to-send UK GDPR requests, deadline tracking, and an ICO
escalation pack. Local-first, free, no account, and honest about what cannot
be erased. Proof, not promises.

```bash
# Not yet on PyPI. From a checkout: pip install .  (PyPI name brokerbanish to be claimed at publish)
brokerbanish demo
brokerbanish list
brokerbanish letter acxiom-uk   # prompts for details, keeping them out of shell history
brokerbanish track add acxiom-uk --sent 2026-12-29
brokerbanish track due
brokerbanish ico-pack <case-id>
```

Registry: 17 UK-relevant seed entries, each with a source. Entries are seeded and not yet individually verified against each firm's privacy page — always check the contact route there before sending. Quality over count.

## How it works

1. Pick a firm from the registry. Check its contact route on its own
   privacy page before sending — seed registry entries are not yet
   individually verified.
2. Generate a letter. Include only identifiers the firm plausibly already
   holds. Contacting a firm can confirm your details to it; consider a
   dedicated email alias. Do not send passport/ID copies unless genuinely
   proportionate — ask why first.
3. Send it yourself. BrokerBanish never sends anything and has no account,
   telemetry, or network calls.
4. Track each case by its case ID. The one-calendar-month clock runs from
   receipt (or later identity confirmation) — record those dates with
   `track update <case-id> --received ...`; until then the deadline is
   labelled provisional. Record the outcome against the case ID: erased,
   marketing suppressed, no data held, partly refused, refused, or ignored.

## Honest limits

- Article 21(2) objection to direct marketing is absolute; firms may keep a
  minimal suppression record to honour it. That is suppression, not erasure.
- Article 17 erasure is conditional, with exemptions.
- Accurate credit-reference data generally cannot be erased. Marketing arms
  of Experian/Equifax/TransUnion are a separate matter.
- Data already sold cannot be recalled, lawful public records remain, and
  brokers can re-collect data. Re-check periodically, and cut sources:
  open electoral register opt-out, TPS, and MPS are in the registry.
- General information only — not legal advice.

## Development

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
brokerbanish validate-registry
```

MIT licensed.
