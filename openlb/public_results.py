"""Score a public set locally and prepare or validate one aggregate PR submission."""

import argparse
import hashlib
import json
import re
from importlib import metadata
from pathlib import Path

from . import config
from .validate import Refused, check_form, system_id

SCHEMA = "heocr-open-result-v1"
METRIC = "micro_page_cer"   # P-mod-open v0: heocr-bench's registered page-CER path
# Each approved set names its metric (default METRIC). The CER metrics pool edits over reference characters; test_pass
# counts the set's own pass/fail tests (OmniParseBench). The score fields after "metric" and "view" follow the metric.
METRICS = {
    "micro_page_cer": ("carriers", "chars", "edits"),
    "micro_cer": ("carriers", "chars", "edits"),
    "test_pass": ("carriers", "tests", "passed"),
}
MAX_RESULT_BYTES = 8192
SCORER_REPO = "https://github.com/HeOCR/heocr-bench"
SYSTEM_FIELDS = ("name", "version", "type", "run", "settings", "by", "params")
PROVENANCE_FIELDS = ("dataset_revision", "manifest_sha256", "bench_commit", "scorer_version")
SCORE_FIELDS = ("metric", "view", "carriers", "chars", "edits")   # P-mod-open v0; see score_fields()
RESULT_FIELDS = ("schema", "set", "system", "training_declaration", "consent_cc0",
                 "provenance", "score", "result_sha256")


def metric_of(pin):
    return pin.get("metric", METRIC)


def score_fields(pin):
    """The exact score fields for a set: metric, view, the metric's counts and, where the set has one, its owner's metric."""
    fields = ("metric", "view") + METRICS[metric_of(pin)]
    return fields + ("owner_metric",) if pin.get("owner_metric") else fields


def approved_set(set_key):
    if not isinstance(set_key, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", set_key):
        raise Refused("Invalid public set key")
    pin = config.PUBLIC_PR_SETS.get(set_key)
    if pin is None:
        raise Refused("Unknown public set. See PUBLIC_PR_SETS in openlb/config.py.")
    if pin.get("approved") is not True:
        raise Refused("This set is pending approval. Results are closed until eval approves the set.")
    if metric_of(pin) not in METRICS:
        raise Refused("The public set names an unknown metric")
    for key, length in (("dataset_revision", 40), ("bench_commit", 40), ("manifest_sha256", 64)):
        if not re.fullmatch(rf"[0-9a-f]{{{length}}}", pin.get(key, "")):
            raise Refused(f"The public set needs a complete {key} pin")
    return pin


def exact_fields(value, fields, label):
    if not isinstance(value, dict) or value.keys() != set(fields):
        raise Refused(f"{label} must have exactly these fields: {', '.join(fields)}")


def decode_result(raw):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise Refused("Duplicate JSON keys are not accepted")
        return obj

    if len(raw) > MAX_RESULT_BYTES:
        raise Refused(f"Results JSON is larger than {MAX_RESULT_BYTES} bytes")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise Refused("Results must be a UTF-8 JSON object") from None


def result_digest(result):
    fields = {key: value for key, value in result.items() if key != "result_sha256"}
    canonical = json.dumps(fields, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def result_path(result):
    return f"submissions/{result['set']}/{system_id(result['system'])}.json"


def normalized_system(system, set_key, trained, consent):
    exact_fields(system, SYSTEM_FIELDS, "System")
    for key in SYSTEM_FIELDS[:-1]:
        if not isinstance(system[key], str):
            raise Refused(f"{key} must be text")
        try:
            system[key].encode("utf-8")
        except UnicodeEncodeError:
            raise Refused(f"{key} must contain valid Unicode") from None
    if system["params"] is not None and type(system["params"]) is not int:
        raise Refused("params must be an integer or null")
    form = check_form({**system, "trained": {set_key: trained}, "consent": consent}, [set_key])
    return {key: form[key] for key in SYSTEM_FIELDS}


def validate_result(raw, path=None):
    result = decode_result(raw)
    exact_fields(result, RESULT_FIELDS, "Result")
    if result["schema"] != SCHEMA:
        raise Refused(f"schema must be {SCHEMA}")
    set_key = result["set"]
    pin = approved_set(set_key)
    clean = normalized_system(result["system"], set_key, result["training_declaration"], result["consent_cc0"])
    if result["system"] != clean:
        raise Refused("System text must match the normalized output of the score command")

    provenance = result["provenance"]
    exact_fields(provenance, PROVENANCE_FIELDS, "Provenance")
    for key in PROVENANCE_FIELDS:
        if provenance[key] != pin[key]:
            raise Refused(f"{key} does not match the approved public set")

    score = result["score"]
    exact_fields(score, score_fields(pin), "Score")
    if score["metric"] != metric_of(pin) or score["view"] != pin["headline_view"]:
        raise Refused("Score metric or view does not match the approved public set")
    counts = METRICS[metric_of(pin)]
    for key, minimum in zip(counts, (1, 1, 0)):
        if type(score[key]) is not int or not minimum <= score[key] < 2**53:
            raise Refused(f"{key} must be an integer in range")
    for key in ("carriers", "chars", "tests"):
        if key in pin and score.get(key) != pin[key]:
            raise Refused(f"{key} must match the registered count for this set")
    if metric_of(pin) == "test_pass":
        if score["passed"] > score["tests"] or score["carriers"] > score["tests"]:
            raise Refused("Expected passed <= tests and at least one test per carrier")
    elif score["carriers"] > score["chars"]:
        raise Refused("Expected at least one counted character per carrier")
    if "owner_metric" in score:
        owner = score["owner_metric"]
        exact_fields(owner, ("name", "value"), "Owner metric")
        limit = 1 if owner["name"] in ("churro_nls_mean", "glotocr_cer_mean") else 2**53 - 1
        if owner["name"] != pin["owner_metric"] or type(owner["value"]) not in (int, float) or not 0 <= owner["value"] <= limit:
            raise Refused("Owner metric does not match the approved public set")

    if result["result_sha256"] != result_digest(result):
        raise Refused("Result SHA-256 does not match the contents")
    if path is not None and result_path(result) != path:
        raise Refused("Submission filename must match the path produced by the score command")
    return result


def encode_result(result):
    return (json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def registered_public_split(pin):
    """Resolve the scorer's registry entry only after checking its release pins."""
    try:
        dist = metadata.distribution("heocr-bench")
    except metadata.PackageNotFoundError:
        raise Refused("Install heocr-bench from the approved commit before scoring") from None
    source = json.loads(dist.read_text("direct_url.json") or "{}")
    vcs = source.get("vcs_info", {})
    if (source.get("url", "").removesuffix(".git") != SCORER_REPO
            or vcs.get("vcs") != "git" or vcs.get("commit_id") != pin["bench_commit"]
            or dist.version != pin["scorer_version"]):
        raise Refused("Install heocr-bench from the approved commit before scoring")

    from heocr_bench.data import split_descriptor

    desc = split_descriptor(pin["bench_id"], pin["split"])
    if pin.get("family") == "external":   # an upstream set, fetched by the scorer from its own source at a pinned revision
        expected = {"reference_access": "public", "source": pin["dataset"], "revision": pin["dataset_revision"],
                    "manifest_sha256": pin["manifest_sha256"], "headline_view": pin["headline_view"],
                    "metric": metric_of(pin), "units": pin["carriers"]}
        if "tests" in pin:
            expected["tests"] = pin["tests"]
        if (desc.get("owner_metric") or {}).get("name") != pin.get("owner_metric"):
            raise Refused("Scorer registry does not match the approved owner metric")
    else:
        expected = {"reference_access": "public", "dataset": pin["dataset"], "revision": pin["dataset_revision"],
                    "manifest_sha256": pin["manifest_sha256"], "headline_view": pin["headline_view"]}
    if any(desc.get(key) != value for key, value in expected.items()):
        raise Refused("Scorer registry does not match the approved public dataset")
    return desc


def score_open_set(pin, preds, data):
    """Run the public scorer's registered page-CER path with exact release pins."""
    desc = registered_public_split(pin)
    if pin.get("family") == "external":
        from heocr_bench.open_sets import score_set

        details, counts = score_set(pin["bench_id"], preds, data)
        if counts.get("metric") != metric_of(pin) or counts.get("view") != pin["headline_view"]:
            raise Refused("The scorer's metric or view does not match the approved public set")
        return details, counts
    from heocr_bench.data import load_carriers, load_submission
    from heocr_bench.scoring import score_submission

    carriers = load_carriers(desc, data)
    submission = load_submission(preds, carriers)
    return submission[0], score_submission(carriers, submission)["views"][pin["headline_view"]]["pooled"]


def build_result(args, *, root=None):
    pin = approved_set(args.set)
    root = root or Path(__file__).resolve().parents[1]
    if pin.get("access") in {"gated", "user-download"} and args.data is None:
        raise Refused("This set requires a user-obtained local copy via --data")
    for path in (args.preds, args.data):
        if path and path.resolve().is_relative_to(root):
            raise Refused("Keep predictions and dataset files outside this repository")

    details, counts = score_open_set(pin, args.preds, args.data)
    system = normalized_system(
        {"name": details["reader"], "version": details["version"], "params": args.params,
         "type": args.type, "run": args.run, "settings": args.settings, "by": args.by},
        args.set, args.trained, args.cc0,
    )
    result = {
        "schema": SCHEMA,
        "set": args.set,
        "system": system,
        "training_declaration": args.trained,
        "consent_cc0": args.cc0,
        "provenance": {key: pin[key] for key in PROVENANCE_FIELDS},
        "score": {"metric": metric_of(pin), "view": pin["headline_view"],
                  **{key: counts[key] for key in METRICS[metric_of(pin)]}},
    }
    if pin.get("owner_metric"):
        owner = counts.get("owner_metric") or {}
        if owner.get("name") != pin["owner_metric"]:
            raise Refused("The scorer did not report the set's owner metric")
        result["score"]["owner_metric"] = {"name": owner["name"], "value": owner["value"]}
    result["result_sha256"] = result_digest(result)
    content = encode_result(result)
    relative = result_path(result)
    validate_result(content, relative)
    output = root / relative
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as handle:
        handle.write(content)
    return relative


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    score = commands.add_parser("score", help="Score local predictions and write the PR result")
    score.add_argument("--set", required=True, help="Approved versioned set key")
    score.add_argument("--preds", type=Path, required=True, help="Prediction directory outside this repo")
    score.add_argument("--data", type=Path, help="Offline copy of the pinned public bundle outside this repo")
    score.add_argument("--type", choices=config.TYPES, required=True)
    score.add_argument("--run", choices=config.RUNS, required=True)
    score.add_argument("--trained", choices=config.TRAINED, required=True)
    score.add_argument("--settings", required=True, help="Public reproduction command or container and settings")
    score.add_argument("--by", required=True, help="Submitter name to display")
    score.add_argument("--params", type=int, help="Model parameter count")
    score.add_argument("--cc0", action="store_true", required=True, help="Consent to CC0 for the submitted aggregate")
    check = commands.add_parser("check", help="Validate a generated results JSON")
    check.add_argument("path", type=Path)

    args = parser.parse_args(argv)
    try:
        if args.command == "score":
            print(build_result(args))
        else:
            with args.path.open("rb") as handle:
                validate_result(handle.read(MAX_RESULT_BYTES + 1), args.path.as_posix())
            print("Valid open-set result")
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
