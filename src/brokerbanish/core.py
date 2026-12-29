"""BrokerBanish core. Local-first, offline, never sends anything."""
from __future__ import annotations

import calendar
import csv
import io
import json
import os
import re
import secrets
import tempfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

DISCLAIMER = ("General information and templates only — not legal advice. "
              "Rights and exemptions vary; check ICO guidance for your situation.")
REGISTRY_VERSION = "2026-12-29"

# England & Wales bank holidays (offline table; extend yearly).
BANK_HOLIDAYS = {
    date(2026, 1, 1), date(2026, 4, 3), date(2026, 4, 6), date(2026, 5, 4),
    date(2026, 5, 25), date(2026, 8, 31), date(2026, 12, 25), date(2026, 12, 28),
    date(2027, 1, 1), date(2027, 3, 26), date(2027, 3, 29), date(2027, 5, 3),
    date(2027, 5, 31), date(2027, 8, 30), date(2027, 12, 27), date(2027, 12, 28),
}

# Curated UK-relevant seed registry. Contact routes must be re-checked on the
# firm's own privacy pages before sending; entries carry source + verified
# date for that reason. No email addresses are guessed.
_SOURCE = "https://dontsellmydata.co.uk/guides/remove-personal-data-from-data-brokers-uk"
REGISTRY: list[dict[str, Any]] = [
    {"id": "experian-marketing", "name": "Experian Marketing Services", "category": "marketing",
     "route": "form", "url": "https://www.experian.co.uk", "expected": "suppression",
     "note": "Marketing arm only. Accurate credit-file data generally cannot be erased."},
    {"id": "equifax-marketing", "name": "Equifax Marketing Services", "category": "marketing",
     "route": "form", "url": "https://www.equifax.co.uk", "expected": "suppression",
     "note": "Marketing arm only; credit file is separate."},
    {"id": "transunion-marketing", "name": "TransUnion UK Marketing Services", "category": "marketing",
     "route": "form", "url": "https://www.transunion.co.uk", "expected": "suppression",
     "note": "Marketing arm only; credit file is separate."},
    {"id": "acxiom-uk", "name": "Acxiom UK", "category": "marketing",
     "route": "form", "url": "https://www.acxiom.co.uk", "expected": "erasure-or-suppression",
     "note": "Consumer marketing data compiler."},
    {"id": "lexisnexis-tracesmart", "name": "LexisNexis Risk Solutions UK (Tracesmart)",
     "category": "identity-tracing", "route": "form", "url": "https://www.lexisnexis.co.uk",
     "expected": "erasure-or-refusal", "note": "Identity/tracing data; exemptions may apply."},
    {"id": "192-com", "name": "192.com", "category": "people-search", "route": "form",
     "url": "https://www.192.com", "expected": "removal",
     "note": "People-search listings from open electoral register and other sources."},
    {"id": "caci", "name": "CACI (Acorn/Ocean)", "category": "marketing", "route": "form",
     "url": "https://www.caci.co.uk", "expected": "suppression",
     "note": "Demographic segmentation and marketing data."},
    {"id": "data8", "name": "Data8", "category": "marketing", "route": "form",
     "url": "https://www.data-8.co.uk", "expected": "suppression",
     "note": "Data cleansing and marketing lists."},
    {"id": "creditsafe", "name": "Creditsafe", "category": "b2b", "route": "form",
     "url": "https://www.creditsafe.com", "expected": "erasure-or-refusal",
     "note": "Business/contact data; directors' data may have legal bases."},
    {"id": "dun-bradstreet-uk", "name": "Dun & Bradstreet UK", "category": "b2b", "route": "form",
     "url": "https://www.dnb.co.uk", "expected": "erasure-or-suppression",
     "note": "B2B contact and company data."},
    {"id": "gbg", "name": "GBG (GB Group)", "category": "identity-tracing", "route": "form",
     "url": "https://www.gbgplc.com", "expected": "erasure-or-refusal",
     "note": "Identity verification data; fraud-prevention exemptions may apply."},
    {"id": "lead-forensics", "name": "Lead Forensics", "category": "b2b", "route": "form",
     "url": "https://www.leadforensics.com", "expected": "erasure-or-suppression",
     "note": "Website-visitor identification and B2B data."},
    {"id": "yasni-uk", "name": "Yasni UK", "category": "people-search", "route": "form",
     "url": "https://www.yasni.co.uk", "expected": "removal",
     "note": "People-search aggregation."},
    {"id": "yell", "name": "Yell", "category": "people-search", "route": "form",
     "url": "https://www.yell.com", "expected": "removal-or-suppression",
     "note": "Directory listings."},
    {"id": "tps", "name": "Telephone Preference Service", "category": "source-control",
     "route": "form", "url": "https://www.tpsonline.org.uk", "expected": "suppression",
     "note": "Register your number to reduce marketing calls."},
    {"id": "mps", "name": "Mailing Preference Service", "category": "source-control",
     "route": "form", "url": "https://www.mpsonline.org.uk", "expected": "suppression",
     "note": "Reduce addressed advertising mail."},
    {"id": "open-electoral-register", "name": "Open electoral register (your council)",
     "category": "source-control", "route": "council", "url": "https://www.gov.uk/electoral-register",
     "expected": "source-control",
     "note": "Opt out via your local council to cut a major data source."},
]
for _entry in REGISTRY:
    _entry.setdefault("source_url", _SOURCE)
    _entry.setdefault("last_verified", "seeded-unverified")
    _entry.setdefault("status", "active")


class BrokerBanishError(Exception):
    pass


def validate_registry(entries: list[dict[str, Any]] = REGISTRY) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        for field_name in ("id", "name", "category", "route", "url",
                           "expected", "source_url", "last_verified", "status",
                           "note"):
            if not entry.get(field_name):
                errors.append(f"{entry.get('id', '?')}: missing {field_name}")
        slug = str(entry.get("id", ""))
        if slug in seen:
            errors.append(f"duplicate id: {slug}")
        seen.add(slug)
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            errors.append(f"bad slug: {slug}")
        for url_field in ("url", "source_url"):
            url = str(entry.get(url_field, ""))
            if not url.startswith("https://") or "@" in url.split("/")[2]:
                errors.append(f"{slug}: {url_field} must be clean https URL")
        if entry.get("category") not in ("marketing", "identity-tracing",
                                         "people-search", "b2b", "source-control"):
            errors.append(f"{slug}: bad category")
        if entry.get("route") not in ("form", "email", "post", "council", "phone"):
            errors.append(f"{slug}: bad route")
        if entry.get("status") not in ("active", "retired"):
            errors.append(f"{slug}: bad status")
        if entry.get("last_verified") != "seeded-unverified":
            try:
                verified = date.fromisoformat(str(entry.get("last_verified")))
                if verified > date.today():
                    errors.append(f"{slug}: last_verified in future")
            except ValueError:
                errors.append(f"{slug}: bad last_verified")
    return errors


def registry_warnings(entries: list[dict[str, Any]] = REGISTRY,
                      *, today: date | None = None) -> list[str]:
    """Honesty warnings that are not structural errors."""
    today = today or date.today()
    warnings = []
    unverified = [e["id"] for e in entries
                  if e.get("last_verified") == "seeded-unverified"]
    if unverified:
        warnings.append(
            f"{len(unverified)} of {len(entries)} entries are seeded and not "
            "yet individually verified against each firm's privacy page")
    for entry in entries:
        verified = entry.get("last_verified")
        if verified and verified != "seeded-unverified":
            try:
                age = (today - date.fromisoformat(str(verified))).days
            except ValueError:
                continue
            if age > 90:
                warnings.append(f"{entry['id']}: last verified {age} days ago; re-check")
    return warnings


def add_months(start: date, months: int, *, roll_forward: bool = True) -> date:
    """Calendar-month deadline: corresponding date, clamped, rolled forward
    over weekends and England & Wales bank holidays."""
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    result = date(year, month, day)
    if roll_forward:
        while result.weekday() >= 5 or result in BANK_HOLIDAYS:
            result += timedelta(days=1)
    return result


def response_deadline(relevant_time: date, *, extended: bool = False) -> date:
    """One calendar month, or three months total if validly extended."""
    return add_months(relevant_time, 3 if extended else 1)


def _clean(value: str) -> str:
    value = re.sub(r"[\r\n]+", " ", str(value))
    value = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", value)
    value = re.sub(r"[\x00-\x1f\x7f]", " ", value)
    return value.strip()


def get_broker(slug: str) -> dict[str, Any]:
    for entry in REGISTRY:
        if entry["id"] == slug:
            return entry
    raise BrokerBanishError(f"unknown broker: {slug}. Run 'brokerbanish list'.")


GUIDANCE = ("Before sending: check the recipient on the firm's own privacy page, "
            "include only identifiers they plausibly already hold, keep a copy, "
            "and record the date sent. Contacting a firm can confirm your details "
            "to it; consider a dedicated email alias. " + DISCLAIMER)


GROUNDS = {
    "no-longer-necessary": "the data is no longer necessary for the purpose "
                           "it was collected for",
    "withdrawn-consent": "I withdraw any consent relied on for this processing",
    "objection": "I object to this processing and there are no overriding "
                 "legitimate grounds",
    "unlawful": "the processing is unlawful",
}


def render_letter(broker: dict[str, Any], *, name: str, email: str = "",
                  address: str = "", request: str = "both",
                  ground: str = "", today: date | None = None,
                  demo: bool = False) -> str:
    if broker.get("category") == "source-control":
        raise BrokerBanishError(
            f"{broker['name']} is a source-control step, not a letter recipient. "
            f"Use its own route: {broker['url']}")
    if request not in ("erasure", "marketing", "both"):
        raise BrokerBanishError("request must be erasure, marketing or both")
    if ground and ground not in GROUNDS:
        raise BrokerBanishError(
            f"ground must be one of: {', '.join(sorted(GROUNDS))}")
    name, email, address = _clean(name), _clean(email), _clean(address)
    if not name:
        raise BrokerBanishError("name is required")
    today = today or date.today()
    lines = []
    if demo:
        lines += ["DEMO — DO NOT SEND", ""]
    lines += [f"To: {broker['name']}",
              f"Date: {today.strftime('%d %B %Y')}",
              f"Subject: UK GDPR request — {'erasure' if request=='erasure' else 'objection to direct marketing' if request=='marketing' else 'erasure and objection to direct marketing'}",
              "", "Dear Data Protection team,", "",
              f"My name is {name}."]
    if email:
        lines.append(f"Email: {email}")
    if address:
        lines.append(f"Address: {address}")
    lines.append("")
    if request in ("erasure", "both"):
        lines += [
            "I ask you to erase my personal data under Article 17 UK GDPR"
            + (f" because {GROUNDS[ground]}" if ground else
               " where a ground applies")
            + ", and to confirm what has been erased. If you rely "
            "on an exemption or another legal basis to retain any data, please "
            "identify the data, the basis, and the retention period.",
            "Please also notify recipients to whom the data has been disclosed, "
            "as required by Article 19, unless that proves impossible or "
            "disproportionate, and tell me who those recipients are.", ""]
    if request in ("marketing", "both"):
        lines += [
            "I object under Article 21(2) UK GDPR to processing of my personal "
            "data for direct marketing, including profiling for that purpose. "
            "Please suppress my details for marketing and confirm this has "
            "been done. I understand a minimal suppression record may be kept "
            "to honour this objection.", ""]
    if broker["category"] == "marketing" and "credit" in broker["note"].lower():
        lines += ["This request concerns your marketing services. I am not "
                  "asking you to erase an accurate credit file.", ""]
    lines += [
        "Please respond within one month of receipt. If you need further "
        "information to identify me, please explain exactly why each item is "
        "necessary. I will not send copies of identity documents unless that "
        "is genuinely proportionate.",
        "", "Yours faithfully,", name]
    return "\n".join(lines) + "\n"


TERMINAL_STATUSES = ("done", "refused", "replied", "erased", "suppressed",
                     "no-data", "partly-refused")
OUTCOMES = ("erased", "suppressed", "no-data", "partly-refused", "refused",
            "ignored", "replied", "done")
HOLIDAY_TABLE_END_YEAR = 2027


def _relevant_date(row: dict[str, Any]) -> date:
    """Legal clock start: receipt, or later identity-information receipt."""
    candidates = [date.fromisoformat(row["sent"])]
    for field_name in ("received", "identity_received"):
        if row.get(field_name):
            candidates.append(date.fromisoformat(row[field_name]))
    return max(candidates)


def _compute_deadline(row: dict[str, Any]) -> None:
    relevant = _relevant_date(row)
    row["relevant_date"] = relevant.isoformat()
    row["deadline_basis"] = (
        "receipt/identity date" if row.get("received") or row.get("identity_received")
        else "provisional — assumed from sent date; the legal clock starts "
             "on receipt (or later identity confirmation)")
    extended = bool(row.get("extension_notice"))
    if extended:
        notice = date.fromisoformat(row["extension_notice"])
        if notice > response_deadline(relevant):
            raise BrokerBanishError(
                "extension notice date is after the initial one-month "
                "deadline; a valid extension must be notified within the "
                "first month — record what actually happened in history")
    row["extended"] = extended
    deadline = response_deadline(relevant, extended=extended)
    row["deadline"] = deadline.isoformat()
    if deadline.year > HOLIDAY_TABLE_END_YEAR:
        row["deadline_warning"] = (
            f"bank-holiday table ends {HOLIDAY_TABLE_END_YEAR} "
            "(England & Wales); check public holidays for this deadline")
    else:
        row.pop("deadline_warning", None)


@dataclass
class Tracker:
    path: Path

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise BrokerBanishError(f"tracker file is corrupt: {self.path}") from exc
        if not isinstance(data, list):
            raise BrokerBanishError("tracker file must contain a list")
        migrated = False
        for row in data:
            if not isinstance(row, dict) or not row.get("broker") or not row.get("sent"):
                raise BrokerBanishError(
                    "tracker file contains a malformed case row; fix or "
                    "remove it before continuing")
            try:
                date.fromisoformat(row["sent"])
            except (TypeError, ValueError) as exc:
                raise BrokerBanishError("tracker case has a bad sent date") from exc
            if not row.get("case_id"):
                row["case_id"] = "case-" + secrets.token_hex(6)
                migrated = True
            row.setdefault("history", [])
            if not row.get("deadline"):
                _compute_deadline(row)
                migrated = True
        if migrated:
            self.save(data)
        return data

    def save(self, rows: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".tracker-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, indent=2)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def add(self, broker_id: str, sent: date, *, status: str = "sent",
            extended: bool = False, received: date | None = None,
            identity_received: date | None = None,
            extension_notice: date | None = None, request: str = "both",
            method: str = "", reference: str = "",
            today: date | None = None) -> dict[str, Any]:
        broker = get_broker(broker_id)
        if broker.get("category") == "source-control":
            raise BrokerBanishError(
                f"{broker['name']} is a source-control step, not a tracked "
                "request; use its own route instead")
        if status not in ("draft", "sent", "acknowledged", "extended",
                          "replied", "refused", "done", "erased", "suppressed",
                          "no-data", "partly-refused", "ignored"):
            raise BrokerBanishError(f"unknown status: {status}")
        if request not in ("erasure", "marketing", "both"):
            raise BrokerBanishError("request must be erasure, marketing or both")
        if sent > (today or date.today()):
            raise BrokerBanishError("sent date is in the future")
        if received and received < sent:
            raise BrokerBanishError("received date is before sent date")
        if identity_received and received and identity_received < received:
            raise BrokerBanishError("identity date is before received date")
        if extended and not extension_notice:
            raise BrokerBanishError(
                "record the extension notice date; extensions must be "
                "notified within the first month")
        rows = self.load()
        row: dict[str, Any] = {
            "case_id": "case-" + secrets.token_hex(6),
            "broker": broker_id, "request": request,
            "sent": sent.isoformat(), "status": status,
            "received": received.isoformat() if received else None,
            "identity_received": (identity_received.isoformat()
                                  if identity_received else None),
            "extension_notice": (extension_notice.isoformat()
                                 if extension_notice else None),
            "method": _clean(method), "reference": _clean(reference),
            "history": [{"event": "added", "date": sent.isoformat(),
                         "detail": f"request sent ({request})"}],
        }
        _compute_deadline(row)
        rows.append(row)
        self.save(rows)
        return row

    def _find(self, rows: list[dict[str, Any]], *, case_id: str | None,
              broker_id: str | None, open_only: bool = False) -> dict[str, Any]:
        if case_id:
            for row in rows:
                if row.get("case_id") == case_id:
                    return row
            raise BrokerBanishError(f"no tracker case {case_id}")
        if not broker_id:
            raise BrokerBanishError("give a case_id (preferred) or broker")
        matches = [r for r in rows if r.get("broker") == broker_id and
                   (not open_only or r.get("status") not in TERMINAL_STATUSES)]
        if not matches:
            raise BrokerBanishError(f"no tracker entry for {broker_id}")
        if len(matches) > 1:
            listing = ", ".join(
                f"{r['case_id']} (sent {r['sent']}, {r['status']})" for r in matches)
            raise BrokerBanishError(
                f"several cases for {broker_id}; specify a case_id: {listing}")
        return matches[0]

    def update_case(self, case_id: str, *, received: date | None = None,
                    identity_received: date | None = None,
                    extension_notice: date | None = None,
                    reply_date: date | None = None,
                    org_complaint_date: date | None = None,
                    note: str = "") -> dict[str, Any]:
        rows = self.load()
        row = self._find(rows, case_id=case_id, broker_id=None)
        for field_name, value in (("received", received),
                                  ("identity_received", identity_received),
                                  ("extension_notice", extension_notice),
                                  ("reply_date", reply_date),
                                  ("org_complaint_date", org_complaint_date)):
            if value is not None:
                row[field_name] = value.isoformat()
                row.setdefault("history", []).append(
                    {"event": field_name, "date": value.isoformat(),
                     "detail": _clean(note)})
        _compute_deadline(row)
        self.save(rows)
        return row

    def update_outcome(self, outcome: str, *, case_id: str | None = None,
                       broker_id: str | None = None,
                       outcome_date: date | None = None,
                       correct: bool = False,
                       reason: str = "") -> dict[str, Any]:
        if outcome not in OUTCOMES:
            raise BrokerBanishError(f"unknown outcome: {outcome}")
        rows = self.load()
        row = self._find(rows, case_id=case_id, broker_id=broker_id,
                         open_only=not correct)
        if row.get("status") in TERMINAL_STATUSES and not correct:
            raise BrokerBanishError(
                f"case {row['case_id']} already has outcome "
                f"{row['status']}; use correction with a reason to change it")
        if correct and not reason.strip():
            raise BrokerBanishError("corrections require a reason for the audit trail")
        when = outcome_date or date.today()
        row.setdefault("history", []).append(
            {"event": "outcome_corrected" if correct else "outcome",
             "date": when.isoformat(),
             "detail": f"{row.get('status')} -> {outcome}"
                       + (f" ({_clean(reason)})" if reason.strip() else "")})
        row["status"] = outcome
        row["outcome"] = outcome
        row["outcome_date"] = when.isoformat()
        self.save(rows)
        return row

    def get_case(self, *, case_id: str | None = None,
                 broker_id: str | None = None) -> dict[str, Any]:
        return self._find(self.load(), case_id=case_id, broker_id=broker_id)

    def due(self, today: date | None = None) -> list[dict[str, Any]]:
        today = today or date.today()
        out = []
        for row in self.load():
            if row.get("status") in TERMINAL_STATUSES:
                continue
            deadline = date.fromisoformat(row["deadline"])
            out.append({**row, "overdue": today > deadline,
                        "provisional": not (row.get("received") or
                                            row.get("identity_received")),
                        "days_left": (deadline - today).days})
        return sorted(out, key=lambda r: r["deadline"])


def tracker_csv(rows: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    fields = ["case_id", "broker", "request", "sent", "received",
              "identity_received", "extension_notice", "status", "outcome",
              "outcome_date", "extended", "deadline", "deadline_basis"]
    writer.writerow(fields)
    for row in rows:
        values = []
        for key in fields:
            value = str(row.get(key, "") or "")
            if value.lstrip(" \t")[:1] in ("=", "+", "-", "@"):
                value = "'" + value  # CSV formula-injection guard
            values.append(value)
        writer.writerow(values)
    return buffer.getvalue()


def ico_pack(row: dict[str, Any], *, today: date | None = None) -> str:
    today = today or date.today()
    broker = get_broker(row["broker"])
    deadline = date.fromisoformat(row["deadline"]) if row.get("deadline") else None
    chronology = [f"- {row['sent']}: request sent"
                  + (f" by {row['method']}" if row.get("method") else "")
                  + (f" (reference {row['reference']})" if row.get("reference") else "")]
    for field_name, label in (("received", "request received by organisation"),
                              ("identity_received", "identity information received"),
                              ("extension_notice", "extension notified"),
                              ("reply_date", "reply received"),
                              ("org_complaint_date", "complaint made to organisation"),
                              ("outcome_date", "outcome recorded")):
        if row.get(field_name):
            chronology.append(f"- {row[field_name]}: {label}")
    missing = []
    if not row.get("received"):
        missing.append("proof/date of receipt (deadline is provisional)")
    if not row.get("method"):
        missing.append("method and proof of sending")
    if not row.get("reply_date") and row.get("status") not in TERMINAL_STATUSES:
        missing.append("reply, or confirmation of no reply by the deadline")
    if not row.get("org_complaint_date"):
        missing.append("complaint to the organisation first, with its outcome "
                       "(the ICO normally expects this)")
    warnings = []
    if deadline and today <= deadline:
        warnings.append(
            f"the response deadline ({deadline.isoformat()}) has not passed "
            "yet; an ICO complaint may be premature")
    if row.get("reply_date"):
        warnings.append(
            "complain to the ICO promptly — ideally within 3 months of the "
            "organisation's response")
    lines = [
        f"ICO complaint pack — {broker['name']}", "",
        f"Case: {row.get('case_id', 'legacy (no case id)')}",
        f"Request type: {row.get('request', 'not recorded')}",
        f"Response deadline: {row.get('deadline', 'unknown')} "
        f"({row.get('deadline_basis', 'basis not recorded')})",
        f"Status recorded: {row['status']}",
        f"Pack generated: {today.isoformat()}", "",
        "Chronology recorded:", *chronology, ""]
    if warnings:
        lines += ["Warnings:", *[f"- {w}" for w in warnings], ""]
    lines += ["Missing evidence to complete before submitting:",
              *([f"- {m}" for m in missing] or ["- none recorded as missing"]),
              "",
              "Attach: copy of request, proof of sending, replies, and your "
              "complaint to the organisation. Remove anything not relevant. "
              "Review every file before submitting; this tool never submits "
              "anything for you.", "", DISCLAIMER]
    return "\n".join(lines) + "\n"
