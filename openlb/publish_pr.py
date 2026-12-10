"""Publish one merged results-only PR file to the public results.json (maintainers only).

    python -m openlb.publish_pr submissions/SET/SYSTEM-VERSION.json --approved-sha256 HEX [--ours | --run-by-heocr]

The file is read from the merged branch (default origin/main), never from the working tree, and checked again
with the same validator as the PR check. Its exact bytes must match the SHA-256 eval approved in writing.
Set HF_TOKEN for the public dataset, or LOCAL_PUBLIC to a directory for a dry run. A dry run writes only to that
directory and works while PUBLICATION_APPROVED is off, so eval can read the exact results.json before the switch."""

import argparse
import datetime as dt
import hashlib
import os
import subprocess
from pathlib import Path

from . import config
from .public_results import METRICS, approved_set, validate_result
from .store import HubStore, LocalStore, get_json, put_json
from .validate import Refused, system_id

ROOT = Path(__file__).resolve().parents[1]


def merged_bytes(path, ref, root=ROOT):
    if not path.startswith("submissions/") or ".." in path.split("/"):
        raise Refused("Give the file's path under submissions/")
    def git(*args):
        return subprocess.check_output(("git", *args), cwd=root, stderr=subprocess.DEVNULL)

    try:
        raw = git("show", f"{ref}:{path}")
    except subprocess.CalledProcessError:
        raise Refused(f"{path} is not on {ref}: merge the PR first") from None
    commits = git("log", "--diff-filter=A", "--format=%H", ref, "--", path).decode().split()
    if len(commits) != 1:
        raise Refused(f"{path} was added more than once on {ref}")
    touched = git("show", "--name-only", "--format=", "--no-renames", commits[0]).decode().split("\n")
    if [t for t in touched if t] != [path]:
        raise Refused(f"The merge that added {path} also changed other files: not a results-only PR")
    return raw


def set_entry(set_key, pin):
    if pin.get("family") == "external":
        return {"k": set_key, "id": pin["display_id"], "he": pin["he"], "en": pin["en"],
                "release": pin["dataset_revision"], "metric": pin["metric"], "script_type": pin["script_type"]}
    labels = [s for s in config.SETS.values() if s.get("bench_id") == pin["bench_id"]]
    if len(labels) != 1:
        raise Refused(f"No single display label for {set_key} in config.SETS")
    label = labels[0]
    return {"k": set_key, "id": pin.get("display_id", label["id"]), "he": label["he"], "en": label["en"], "release": pin["dataset_revision"]}


def score_percent(score):
    if score["metric"] == "test_pass":
        return 100 * (score["tests"] - score["passed"]) / score["tests"]
    value = 100 * score["edits"] / score["chars"]
    return round(value, 2) if score["metric"] == "micro_page_cer" else value


def publish(public, raw, path, approved_sha256, *, ours=False, run_by_heocr=False, today=None, dry_run=False, verified=None):
    if not config.PUBLICATION_APPROVED and not dry_run:
        raise Refused("Publication is closed pending eval sign-off")
    if ours and run_by_heocr:
        raise Refused("A row is either HeOCR's own system or a reader HeOCR ran, not both")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != approved_sha256:
        raise Refused("The merged file does not match the SHA-256 eval approved")
    result = validate_result(raw, path)
    set_key, system = result["set"], result["system"]
    pin = approved_set(set_key)
    sid = system_id(system)
    today = (today or dt.datetime.now(dt.timezone.utc).date()).isoformat()
    if verified is not None and dt.date.fromisoformat(verified).isoformat() != verified:
        raise Refused("--verified takes YYYY-MM-DD")

    res = get_json(public, "results.json", None) or {"example": False, "updated": None, "sets": [], "systems": []}
    entry = set_entry(set_key, pin)
    known = {s["k"]: s for s in res["sets"]}
    if set_key in known and known[set_key] != entry:
        raise Refused(f"{set_key} is already listed with other details")
    if set_key not in known:
        res["sets"].append(entry)

    row = next((s for s in res["systems"] if s["id"] == sid), None)
    fields = {"name": system["name"], "version": system["version"], "type": system["type"], "run": system["run"],
              "params": system["params"], "settings": system["settings"], "by": system["by"]}
    marks = {"ours": True} if ours else {"run_by": "heocr"} if run_by_heocr else {}
    if row is None:
        row = {"id": sid, **fields, **marks, "date": today, "verified": None, "trained": {}, "scores": {}, "provenance": {}}
        res["systems"].append(row)
    elif any(row.get(k) != v for k, v in fields.items()):
        raise Refused("This name and version exist with other details. A different system needs a new version string.")
    elif {k: row[k] for k in ("ours", "run_by") if k in row} != marks:
        raise Refused("This row is already published with another ours / run-by-HeOCR mark")
    old = row["provenance"].get(set_key)
    if old is not None:
        if old.get("result_sha256") == result["result_sha256"]:
            return sid, False
        raise Refused(f"{sid} already has a result on {set_key}: take it down before publishing a correction")
    row["trained"][set_key] = result["training_declaration"]
    score = result["score"]
    row["scores"][set_key] = score_percent(score)
    counts = {key: score[key] for key in METRICS[score["metric"]]}
    if pin.get("family") == "external":
        counts["verified"] = verified
        if "owner_metric" in score:
            counts["owner_metric"] = score["owner_metric"]
    row["provenance"][set_key] = {**result["provenance"], "headline_view": score["view"], **counts,
                                  "result_sha256": result["result_sha256"], "file_sha256": digest,
                                  "submission": path}
    if verified is not None and pin.get("family") != "external":
        row["verified"] = verified
    res["updated"] = today
    public.put_bytes(path, raw)
    put_json(public, "results.json", res)
    return sid, True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="submissions/SET/SYSTEM-VERSION.json as merged")
    parser.add_argument("--approved-sha256", required=True, help="SHA-256 of the file's bytes from eval's written approval")
    parser.add_argument("--ref", default="origin/main", help="merged branch to read the file from")
    parser.add_argument("--verified", help="YYYY-MM-DD on which eval reproduced the result (shown as verified)")
    who = parser.add_mutually_exclusive_group()
    who.add_argument("--ours", action="store_true", help="HeOCR's own system: shown as ours, never the best mark")
    who.add_argument("--run-by-heocr", action="store_true", help="another reader whose outputs HeOCR produced")
    args = parser.parse_args(argv)
    try:
        raw = merged_bytes(args.path, args.ref)
        dry_run = bool(os.environ.get("LOCAL_PUBLIC"))
        if dry_run:
            public = LocalStore(os.environ["LOCAL_PUBLIC"])
        elif os.environ.get("HF_TOKEN"):
            public = HubStore(config.PUBLIC_REPO, os.environ["HF_TOKEN"])
        else:
            raise Refused("Set HF_TOKEN, or LOCAL_PUBLIC for a dry run")
        sid, changed = publish(public, raw, args.path, args.approved_sha256,
                               ours=args.ours, run_by_heocr=args.run_by_heocr, dry_run=dry_run,
                               verified=args.verified)
        print(("published " if changed else "already published ") + sid)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
