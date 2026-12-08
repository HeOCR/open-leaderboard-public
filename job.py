"""Scoring job: take uploads from the Worker's inbox, check, score, write status and pending records.
Env: OLB_BASE (the Worker's URL), OLB_JOB_TOKEN. Run by .github/workflows/score.yml every 5 minutes, or by hand."""
import json, os, sys, tempfile, traceback
from pathlib import Path
from openlb.process import process
from openlb.store import HttpStore, get_json, put_json
from openlb.validate import Refused


def run(store, data_dir=None, revision_lookup=None):
    kw = {"data_dir": data_dir}
    if revision_lookup: kw["revision_lookup"] = revision_lookup
    tokens = sorted({k.split("/")[1] for k in store.list("inbox/") if k.count("/") >= 2})
    done = 0
    for token in tokens:
        keys = [k for k in store.list(f"inbox/{token}/")]
        stored = get_json(store, f"inbox/{token}/form.json", None)
        if not stored:
            continue   # the Worker is still writing it
        status_path = f"status/{token}.json"
        created = stored.get("created")
        try:
            with tempfile.TemporaryDirectory(prefix="olb-job-") as tmp:
                uploads = {}
                for k in keys:
                    if k.endswith(".zip"):
                        set_key = Path(k).stem
                        p = Path(tmp) / f"{set_key}.zip"; p.write_bytes(store.get_bytes(k)); uploads[set_key] = p
                results = process(store, stored, uploads, **kw)
            put_json(store, status_path, {"state": "scored", "created": created, "message": "Scored. A row shows on the board after our review.", "results": results})
        except Refused as exc:
            put_json(store, status_path, {"state": "refused", "created": created, "message": f"Not accepted: {exc}"})
        except Exception:
            traceback.print_exc(file=sys.stderr)   # no submitter data in the log: only the trace
            put_json(store, status_path, {"state": "refused", "created": created, "message": "Something went wrong on our side while scoring. Try again later."})
        for k in keys:
            store.delete(k)
        done += 1
    return done


if __name__ == "__main__":
    n = run(HttpStore(os.environ["OLB_BASE"], os.environ["OLB_JOB_TOKEN"]))
    print(f"processed {n} upload(s)")
