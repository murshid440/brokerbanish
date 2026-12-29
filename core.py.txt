"""BrokerBanish core. Local-first, offline, never sends anything."""
from __future__ import annotations

import calendar
import csv
import io
import json
import os
import re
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
                           "expected", "source_url", "last_verified", "status"):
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
        if entry.get("last_verified") != "seeded-unverified":
            try:
                verified = date.fromisoformat(str(entry.get("last_verified")))
                if verified > date.today():
                    errors.append(f"{slug}: last_verified in future")
            except ValueError:
                errors.append(f"{slug}: bad last_verified")
    return errors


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


def render_letter(broker: dict[str, Any], *, name: str, email: str = "",
                  address: str = "", request: str = "both",
                  today: date | None = None, demo: bool = False) -> str:
    if broker.get("category") == "source-control":
        raise BrokerBanishError(
            f"{broker['name']} is a source-control step, not a letter recipient. "
            f"Use its own route: {broker['url']}")
    if request not in ("erasure", "marketing", "both"):
        raise BrokerBanishError("request must be erasure, marketing or both")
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
            "I ask you to erase my personal data under Article 17 UK GDPR where "
            "a ground applies, and to confirm what has been erased. If you rely "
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
            extended: bool = False) -> dict[str, Any]:
        get_broker(broker_id)
        if status not in ("draft", "sent", "acknowledged", "extended",
                          "replied", "refused", "done", "erased", "suppressed",
                          "no-data", "partly-refused", "ignored"):
            raise BrokerBanishError(f"unknown status: {status}")
        rows = self.load()
        row = {"broker": broker_id, "sent": sent.isoformat(), "status": status,
               "extended": extended,
               "deadline": response_deadline(sent, extended=extended).isoformat()}
        rows.append(row)
        self.save(rows)
        return row

    def update_outcome(self, broker_id: str, outcome: str) -> dict[str, Any]:
        if outcome not in ("erased", "suppressed", "no-data", "partly-refused",
                           "refused", "ignored", "replied", "done"):
            raise BrokerBanishError(f"unknown outcome: {outcome}")
        rows = self.load()
        for row in reversed(rows):
            if row.get("broker") == broker_id:
                row["status"] = outcome
                row["outcome"] = outcome
                self.save(rows)
                return row
        raise BrokerBanishError(f"no tracker entry for {broker_id}")

    def due(self, today: date | None = None) -> list[dict[str, Any]]:
        today = today or date.today()
        out = []
        for row in self.load():
            if row.get("status") in ("done", "refused", "replied", "erased", "suppressed", "no-data", "partly-refused"):
                continue
            deadline = date.fromisoformat(row["deadline"])
            out.append({**row, "overdue": today > deadline,
                        "days_left": (deadline - today).days})
        return sorted(out, key=lambda r: r["deadline"])


def tracker_csv(rows: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["broker", "sent", "status", "extended", "deadline"])
    for row in rows:
        values = []
        for key in ("broker", "sent", "status", "extended", "deadline"):
            value = str(row.get(key, ""))
            if value[:1] in ("=", "+", "-", "@"):
                value = "'" + value  # CSV formula-injection guard
            values.append(value)
        writer.writerow(values)
    return buffer.getvalue()


def ico_pack(row: dict[str, Any], *, today: date | None = None) -> str:
    today = today or date.today()
    broker = get_broker(row["broker"])
    return "\n".join([
        f"ICO complaint pack — {broker['name']}", "",
        f"Request sent: {row['sent']}",
        f"Response deadline (assumed from sent date): {row['deadline']}",
        f"Status recorded: {row['status']}",
        f"Pack generated: {today.isoformat()}", "",
        "Chronology to complete before submitting:",
        "1. Date and method the request was sent, with proof.",
        "2. Any acknowledgement, identity request, or extension notice.",
        "3. Reply received, or confirm no reply by the deadline.",
        "4. Complaint already made to the organisation and its outcome.",
        "5. Outcome you want from the ICO.", "",
        "Attach: copy of request, proof of sending, replies. Remove anything "
        "not relevant. Review every file before submitting; this tool never "
        "submits anything for you.", "", DISCLAIMER]) + "\n"
