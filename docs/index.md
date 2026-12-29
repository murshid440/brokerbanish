# BrokerBanish

**Make UK data brokers delete you — and prove what happened.**

BrokerBanish is an open, UK-first data-broker removal kit: a curated UK
registry, ready-to-send UK GDPR requests, deadline tracking, and an ICO
escalation pack. Local-first, free, no account, and honest about what cannot
be erased. Proof, not promises.

> Renamed from the working title "brokerbye": brokerbye.com was already
> registered/parked, so the project uses a clear name instead.

```bash
pip install brokerbanish
brokerbanish demo
brokerbanish list
brokerbanish letter acxiom-uk --name "Your Name" --email you@example.co.uk
brokerbanish track add acxiom-uk --sent 2026-12-29
brokerbanish track due
brokerbanish ico-pack acxiom-uk
```

## How it works

1. Pick a firm from the registry. Check its contact route on its own
   privacy page before sending — registry entries carry a source and
   last-verified date.
2. Generate a letter. Include only identifiers the firm plausibly already
   holds. Contacting a firm can confirm your details to it; consider a
   dedicated email alias. Do not send passport/ID copies unless genuinely
   proportionate — ask why first.
3. Send it yourself. BrokerBanish never sends anything and has no account,
   telemetry, or network calls.
4. Track the one-calendar-month deadline and record the outcome: erased,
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
