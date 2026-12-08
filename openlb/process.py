"""Check and score one stored upload. No web framework, no rate limiting (the Worker did that): used by the scoring job and the tests."""
import datetime as dt, tempfile
from pathlib import Path
from . import config
from . import score as scoring
from .store import get_json, put_json
from .validate import Refused, check_form, sha256_file, system_id, unpack, write_metadata


def dataset_revision(repo, cache={}):
    import time
    hit = cache.get(repo)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    from huggingface_hub import HfApi
    rev = HfApi().dataset_info(repo).sha
    cache[repo] = (time.time(), rev)
    return rev


def process(store, stored_form, uploads, now=None, data_dir=None, revision_lookup=dataset_revision):
    """stored_form: the Worker's form.json ({form, ip_hash, created, sets}); uploads: {set_key: ZIP path}.
    Scores, stores the upload and the records (status pending) under submissions/<system>/. Returns the results for the submitter.
    Raises Refused with a reason the submitter can read."""
    if not config.LAUNCH_SCORER_ACCEPTED:
        raise Refused("Scoring is closed pending the approved set release and scorer")
    unknown = set(uploads) - set(config.SETS)
    if unknown or not uploads:
        raise Refused("Unknown or missing set")
    form = check_form(stored_form["form"], uploads)
    ip_h = stored_form["ip_hash"]
    sid = system_id(form)
    now = now or dt.datetime.now(dt.timezone.utc)
    system_path = f"submissions/{sid}/system.json"
    system = get_json(store, system_path, None)
    for set_key in uploads:
        if store.get_bytes(f"submissions/{sid}/{set_key}.json") is not None:
            raise Refused(f"{form['name']} {form['version']} already has a result on {config.SETS[set_key]['en']}. A new version is a new row.")
    if system and not all(system["form"].get(k) == form[k] for k in ("name", "version", "type", "run", "params")):
        raise Refused("This name and version exist with other details. Use a new version string for a different system.")
    reports = {}
    with tempfile.TemporaryDirectory(prefix="olb-") as tmp:
        for set_key, path in uploads.items():
            missing = []
            folder = unpack(path, Path(tmp) / set_key, scoring.roster(set_key, data_dir), missing)
            write_metadata(folder, form)
            report = scoring.score_dir(set_key, folder, data_dir)
            report["missing_count"] = len(missing)
            reports[set_key] = (report, sha256_file(path), path)
        if not system:
            system = {"id": sid, "form": {k: form[k] for k in ("name", "version", "type", "run", "params", "settings", "by", "consent")},
                      "contact": form["contact"], "ip_hash": ip_h, "created": now.isoformat(timespec="seconds"), "status": "pending"}
            put_json(store, system_path, system)
        for set_key, (rep, digest, path) in reports.items():
            rev = revision_lookup(config.SETS[set_key].get("dataset", "HeOCR/p-mod-open-v0"))
            put_json(store, f"submissions/{sid}/{set_key}.json", {"system": sid, "set": set_key, "submitted": now.isoformat(timespec="seconds"),
                     "upload_sha256": digest, "dataset_revision": rev, **rep, "status": "pending", "ip_hash": ip_h,
                     "training_declaration": form["trained"][set_key]})
            store.put_file(f"submissions/{sid}/{set_key}.zip", path)
    return [{"set": config.SETS[k]["en"], "cer_percent": r["cer_percent"], "view": r["headline_view"], "scorer_version": r["scorer_version"]} for k, (r, _, _) in reports.items()]
