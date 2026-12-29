"""CLI. Generates drafts only; never sends."""
from __future__ import annotations
import argparse,json,sys
from datetime import date
from pathlib import Path
from .core import GUIDANCE,REGISTRY,BrokerBanishError,Tracker,get_broker,ico_pack,render_letter,validate_registry
def main(argv=None)->int:
    p=argparse.ArgumentParser(prog="brokerbanish",description="Make UK data brokers delete you — and prove what happened.")
    sub=p.add_subparsers(dest="cmd",required=True)
    lst=sub.add_parser("list"); lst.add_argument("--search",default=""); lst.add_argument("--json",action="store_true")
    sub.add_parser("demo")
    let=sub.add_parser("letter"); let.add_argument("broker"); let.add_argument("--name",required=True); let.add_argument("--email",default=""); let.add_argument("--address",default=""); let.add_argument("--request",choices=["erasure","marketing","both"],default="both"); let.add_argument("--out")
    tr=sub.add_parser("track"); trs=tr.add_subparsers(dest="track_cmd",required=True)
    add=trs.add_parser("add"); add.add_argument("broker"); add.add_argument("--sent",required=True); add.add_argument("--file",default="brokerbanish-tracker.json"); add.add_argument("--extended",action="store_true")
    due=trs.add_parser("due"); due.add_argument("--file",default="brokerbanish-tracker.json"); due.add_argument("--json",action="store_true")
    out=trs.add_parser("outcome"); out.add_argument("broker"); out.add_argument("outcome",choices=["erased","suppressed","no-data","partly-refused","refused","ignored","replied","done"]); out.add_argument("--file",default="brokerbanish-tracker.json")
    ico=sub.add_parser("ico-pack"); ico.add_argument("broker"); ico.add_argument("--file",default="brokerbanish-tracker.json")
    sub.add_parser("validate-registry")
    args=p.parse_args(argv)
    try:
        if args.cmd=="list":
            rows=[e for e in REGISTRY if args.search.lower() in (e["id"]+" "+e["name"]+" "+e["category"]).lower()]
            print(json.dumps(rows,indent=2) if args.json else "\n".join(f"{e['id']:<28} {e['category']:<18} {e['name']} (verified {e['last_verified']})" for e in rows)); return 0
        if args.cmd=="demo":
            print(render_letter(get_broker("acxiom-uk"),name="Alex Example",email="alex@example.invalid",demo=True)); return 0
        if args.cmd=="letter":
            text=render_letter(get_broker(args.broker),name=args.name,email=args.email,address=args.address,request=args.request)
            if args.out:
                path=Path(args.out)
                if path.exists(): raise BrokerBanishError(f"refusing to overwrite {path}")
                path.write_text(text,encoding="utf-8"); path.chmod(0o600); print(f"Wrote {path}. Review it before sending; nothing has been sent.")
            else: print(text)
            print(GUIDANCE,file=sys.stderr)
            return 0
        if args.cmd=="track" and args.track_cmd=="add":
            row=Tracker(Path(args.file)).add(args.broker,date.fromisoformat(args.sent),extended=args.extended)
            print(json.dumps(row,indent=2)); return 0
        if args.cmd=="track" and args.track_cmd=="due":
            rows=Tracker(Path(args.file)).due()
            print(json.dumps(rows,indent=2) if args.json else "\n".join(f"{r['broker']}: deadline {r['deadline']} ({r['days_left']} days left{', OVERDUE — check inbox/spam' if r['overdue'] else ''})" for r in rows) or "Nothing due."); return 0
        if args.cmd=="track" and args.track_cmd=="outcome":
            print(json.dumps(Tracker(Path(args.file)).update_outcome(args.broker,args.outcome),indent=2)); return 0
        if args.cmd=="ico-pack":
            rows=[r for r in Tracker(Path(args.file)).load() if r["broker"]==args.broker]
            if not rows: raise BrokerBanishError("no tracker entry for that broker")
            print(ico_pack(rows[-1])); return 0
        if args.cmd=="validate-registry":
            errors=validate_registry(); print("\n".join(errors) if errors else f"Registry OK: {len(REGISTRY)} entries"); return 1 if errors else 0
    except (BrokerBanishError,ValueError,KeyError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2
    return 2
if __name__=="__main__": raise SystemExit(main())
