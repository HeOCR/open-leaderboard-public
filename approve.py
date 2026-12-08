"""Manual review and publication for maintainers.
   approve.py list | show ID | approve ID | reject ID REASON | takedown ID REASON | verify ID YYYY-MM-DD
Set OLB_BASE and OLB_ADMIN_TOKEN for the Worker admin API, and HF_TOKEN for publication.
For local storage, set LOCAL_PRIVATE and LOCAL_PUBLIC to directory paths."""
import datetime as dt, json, os, sys
from openlb import config
from openlb.store import HttpStore, HubStore, LocalStore, get_json, put_json


def env_value(name):
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Set {name} in the environment")
    return value


def stores():
    if os.environ.get("LOCAL_PRIVATE"):
        return LocalStore(os.environ["LOCAL_PRIVATE"]), LocalStore(os.environ["LOCAL_PUBLIC"])
    admin = env_value("OLB_ADMIN_TOKEN")
    base = env_value("OLB_BASE")
    public = LocalStore(os.environ["LOCAL_PUBLIC"]) if os.environ.get("LOCAL_PUBLIC") else HubStore(config.PUBLIC_REPO, env_value("HF_TOKEN"))
    return HttpStore(base, admin), public


def systems(private):
    ids = sorted({f.split("/")[1] for f in private.list("submissions/") if f.count("/") == 2})
    return ids


def load(private, sid):
    system = get_json(private, f"submissions/{sid}/system.json", None)
    recs = {}
    for f in private.list(f"submissions/{sid}/"):
        if f.endswith(".json") and not f.endswith("system.json"):
            r = get_json(private, f, None); recs[r["set"]] = r
    return system, recs


def public_results(public):
    res = get_json(public, "results.json", None)
    if res is None:
        res = {"example": False, "updated": None, "sets": [{"k": k, "id": v["id"], "he": v["he"], "en": v["en"]} for k, v in config.SETS.items()], "systems": []}
    return res


def row(system, recs):
    f = system["form"]
    trained = {}
    for key, record in recs.items():
        declaration = record.get("training_declaration")
        if declaration not in config.TRAINED:
            raise SystemExit(f"Missing or invalid training declaration for {key}")
        trained[key] = declaration
    return {"id": system["id"], "name": f["name"], "version": f["version"], "type": f["type"], "run": f["run"], "params": f["params"],
            "date": system["created"][:10], "verified": None, "by": f["by"] or None, "trained": trained, "settings": f["settings"],
            "scores": {k: r["cer_percent"] for k, r in recs.items()},
            "provenance": {k: {"scorer_version": r["scorer_version"], "bench_commit": r["bench_commit"], "dataset_revision": r["dataset_revision"],
                               "manifest_sha256": r["manifest_sha256"], "headline_view": r["headline_view"]} for k, r in recs.items()}}


def main(argv):
    cmd = argv[0] if argv else "list"
    if cmd in ("approve", "verify", "takedown") and not config.PUBLICATION_APPROVED:
        raise SystemExit("Publication is closed pending eval sign-off")
    private, public = stores()
    now = dt.datetime.now(dt.timezone.utc)
    if cmd == "list":
        for sid in systems(private):
            system, recs = load(private, sid)
            print(f"{sid:40} {system['status']:9} {system['created'][:16]} sets={sorted(recs)} cer={ {k: r['cer_percent'] for k, r in recs.items()} }")
        return
    sid = argv[1]
    system, recs = load(private, sid)
    if not system:
        raise SystemExit("unknown system")
    if cmd == "show":
        print(json.dumps({"system": {k: v for k, v in system.items() if k != "contact"}, "contact_given": bool(system["contact"]), "records": {k: {x: y for x, y in r.items() if x != "report"} for k, r in recs.items()}}, ensure_ascii=False, indent=1))
    elif cmd == "approve":
        # the reviewer has looked at: settings text, name, scores plausible for the declared system, same ip_hash on all sets
        res = public_results(public)
        r = row(system, recs)
        res["systems"] = [s for s in res["systems"] if s["id"] != sid] + [r]
        res["updated"] = now.date().isoformat()
        for set_key, rec in recs.items():
            public.put_bytes(f"outputs/{sid}/{set_key}.zip", private.get_bytes(f"submissions/{sid}/{set_key}.zip"))
            put_json(public, f"reports/{sid}/{set_key}.json", {k: v for k, v in rec.items() if k not in ("ip_hash", "status")})
            rec["status"] = "approved"; put_json(private, f"submissions/{sid}/{set_key}.json", rec)
        put_json(public, "results.json", res)
        system["status"] = "approved"; put_json(private, f"submissions/{sid}/system.json", system)
        print("published", sid)
    elif cmd in ("reject", "takedown"):
        reason = " ".join(argv[2:]).strip()
        if not reason:
            raise SystemExit("a reason is required")
        if cmd == "takedown":
            res = public_results(public)
            res["systems"] = [s for s in res["systems"] if s["id"] != sid]; res["updated"] = now.date().isoformat()
            put_json(public, "results.json", res)
            hist = get_json(public, "history.json", [])
            hist.append({"date": now.date().isoformat(), "id": sid, "action": "taken down", "reason": reason})
            put_json(public, "history.json", hist)
            for set_key in recs:
                public.delete(f"outputs/{sid}/{set_key}.zip") if public.get_bytes(f"outputs/{sid}/{set_key}.zip") is not None else None
        system["status"] = "rejected" if cmd == "reject" else "taken-down"; system["reason"] = reason
        put_json(private, f"submissions/{sid}/system.json", system)
        print(cmd, sid)
    elif cmd == "verify":
        res = public_results(public)
        for s in res["systems"]:
            if s["id"] == sid:
                s["verified"] = argv[2]
        res["updated"] = now.date().isoformat(); put_json(public, "results.json", res); print("verified", sid, argv[2])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
