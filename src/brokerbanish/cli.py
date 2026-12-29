"""CLI. Generates drafts only; never sends anything."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from .core import (GUIDANCE, GROUNDS, REGISTRY, BrokerBanishError, Tracker,
                   get_broker, ico_pack, registry_warnings, render_letter,
                   tracker_csv, validate_registry)


def _date(value):
    return date.fromisoformat(value) if value else None


def _resolve_case(tracker, identifier):
    """Accept a case_id, or a broker slug only when it is unambiguous."""
    if identifier.startswith("case-"):
        return tracker.get_case(case_id=identifier)
    return tracker.get_case(broker_id=identifier)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    p = argparse.ArgumentParser(
        prog="brokerbanish",
        description="Make UK data brokers delete you — and track what happened.")
    sub = p.add_subparsers(dest="cmd", required=True)

    lst = sub.add_parser("list")
    lst.add_argument("--search", default="")
    lst.add_argument("--json", action="store_true")

    sub.add_parser("demo")

    let = sub.add_parser(
        "letter",
        help="generate a letter; omit --name to be prompted instead, so "
             "personal details stay out of your shell history")
    let.add_argument("broker")
    let.add_argument("--name", default="",
                     help="warning: values on the command line are saved in "
                          "shell history; omit to be prompted")
    let.add_argument("--email", default="")
    let.add_argument("--address", default="")
    let.add_argument("--request", choices=["erasure", "marketing", "both"],
                     default="both")
    let.add_argument("--ground", choices=sorted(GROUNDS), default="")
    let.add_argument("--out")

    tr = sub.add_parser("track")
    trs = tr.add_subparsers(dest="track_cmd", required=True)
    add = trs.add_parser("add")
    add.add_argument("broker")
    add.add_argument("--sent", required=True)
    add.add_argument("--received", help="date the organisation received it; "
                                        "the legal clock starts here")
    add.add_argument("--identity-received",
                     help="date identity information was received, if asked")
    add.add_argument("--extension-notice",
                     help="date a valid extension was notified (within month 1)")
    add.add_argument("--request", choices=["erasure", "marketing", "both"],
                     default="both")
    add.add_argument("--method", default="", help="e.g. email, post, web form")
    add.add_argument("--reference", default="")
    add.add_argument("--file", default="brokerbanish-tracker.json")

    upd = trs.add_parser("update", help="record receipt/identity/extension/reply dates")
    upd.add_argument("case_id")
    upd.add_argument("--received")
    upd.add_argument("--identity-received")
    upd.add_argument("--extension-notice")
    upd.add_argument("--reply-date")
    upd.add_argument("--org-complaint-date")
    upd.add_argument("--note", default="")
    upd.add_argument("--file", default="brokerbanish-tracker.json")

    due = trs.add_parser("due")
    due.add_argument("--file", default="brokerbanish-tracker.json")
    due.add_argument("--json", action="store_true")

    out = trs.add_parser("outcome")
    out.add_argument("case_id", help="case_id from 'track add' (broker slug "
                                     "only works when unambiguous)")
    out.add_argument("outcome", choices=["erased", "suppressed", "no-data",
                                        "partly-refused", "refused",
                                        "ignored", "replied", "done"])
    out.add_argument("--date", help="outcome date, default today")
    out.add_argument("--correct", action="store_true",
                     help="correct a recorded outcome (requires --reason)")
    out.add_argument("--reason", default="")
    out.add_argument("--file", default="brokerbanish-tracker.json")

    exp = trs.add_parser("export", help="print tracker as CSV")
    exp.add_argument("--file", default="brokerbanish-tracker.json")

    ico = sub.add_parser("ico-pack")
    ico.add_argument("case_id", help="case_id (broker slug only if unambiguous)")
    ico.add_argument("--file", default="brokerbanish-tracker.json")

    sub.add_parser("validate-registry")
    args = p.parse_args(argv)

    try:
        if args.cmd == "list":
            rows = [e for e in REGISTRY
                    if args.search.lower()
                    in (e["id"] + " " + e["name"] + " " + e["category"]).lower()]
            if args.json:
                print(json.dumps(rows, indent=2))
            else:
                for e in rows:
                    verified = ("UNVERIFIED seed — check route on firm's "
                                "privacy page"
                                if e["last_verified"] == "seeded-unverified"
                                else f"last verified {e['last_verified']}")
                    print(f"{e['id']:<28} {e['category']:<18} {e['name']} ({verified})")
            return 0

        if args.cmd == "demo":
            print(render_letter(get_broker("acxiom-uk"), name="Alex Example",
                                email="alex@example.invalid", demo=True))
            return 0

        if args.cmd == "letter":
            name, email, address = args.name, args.email, args.address
            if not name:
                # Prompted input is not saved in shell history.
                name = input("Your full name: ").strip()
                if not email:
                    email = input("Email (optional): ").strip()
                if not address:
                    address = input("Address (optional): ").strip()
            text = render_letter(get_broker(args.broker), name=name,
                                 email=email, address=address,
                                 request=args.request, ground=args.ground)
            if args.out:
                path = Path(args.out)
                if path.is_symlink():
                    raise BrokerBanishError(f"refusing to write through symlink {path}")
                # 0600 from creation; O_EXCL refuses existing files.
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(text)
                print(f"Wrote {path}. Review it before sending; nothing has been sent.")
            else:
                print(text)
            print(GUIDANCE, file=sys.stderr)
            return 0

        if args.cmd == "track" and args.track_cmd == "add":
            row = Tracker(Path(args.file)).add(
                args.broker, date.fromisoformat(args.sent),
                received=_date(args.received),
                identity_received=_date(args.identity_received),
                extension_notice=_date(args.extension_notice),
                request=args.request, method=args.method,
                reference=args.reference)
            print(json.dumps(row, indent=2))
            print(f"Case ID: {row['case_id']} — use it for outcome/ico-pack.",
                  file=sys.stderr)
            return 0

        if args.cmd == "track" and args.track_cmd == "update":
            row = Tracker(Path(args.file)).update_case(
                args.case_id, received=_date(args.received),
                identity_received=_date(args.identity_received),
                extension_notice=_date(args.extension_notice),
                reply_date=_date(args.reply_date),
                org_complaint_date=_date(args.org_complaint_date),
                note=args.note)
            print(json.dumps(row, indent=2))
            return 0

        if args.cmd == "track" and args.track_cmd == "due":
            rows = Tracker(Path(args.file)).due()
            if args.json:
                print(json.dumps(rows, indent=2))
            elif not rows:
                print("Nothing due.")
            else:
                for r in rows:
                    flag = ""
                    if r["overdue"]:
                        flag = (" — past assumed deadline (provisional; clock "
                                "starts on receipt)" if r["provisional"]
                                else " — OVERDUE, check inbox/spam")
                    print(f"{r['case_id']} {r['broker']}: deadline "
                          f"{r['deadline']} ({r['days_left']} days left{flag})")
                    if r.get("deadline_warning"):
                        print(f"  warning: {r['deadline_warning']}")
            return 0

        if args.cmd == "track" and args.track_cmd == "outcome":
            tracker = Tracker(Path(args.file))
            case = _resolve_case(tracker, args.case_id) \
                if not args.case_id.startswith("case-") else None
            row = tracker.update_outcome(
                args.outcome,
                case_id=args.case_id if args.case_id.startswith("case-")
                else case["case_id"],
                outcome_date=_date(args.date), correct=args.correct,
                reason=args.reason)
            print(json.dumps(row, indent=2))
            return 0

        if args.cmd == "track" and args.track_cmd == "export":
            print(tracker_csv(Tracker(Path(args.file)).load()), end="")
            return 0

        if args.cmd == "ico-pack":
            tracker = Tracker(Path(args.file))
            print(ico_pack(_resolve_case(tracker, args.case_id)))
            return 0

        if args.cmd == "validate-registry":
            errors = validate_registry()
            for warning in registry_warnings():
                print(f"warning: {warning}")
            if errors:
                print("\n".join(errors))
                return 1
            print(f"Registry structure OK: {len(REGISTRY)} entries "
                  "(see warnings above — structure is not verification)")
            return 0
    except (BrokerBanishError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
