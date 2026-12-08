"""Scoring with the pinned heocr-bench: the same reader and metrics as `heocr-bench score`."""
import threading
from importlib.metadata import version
from pathlib import Path
from heocr_bench.data import load_carriers, load_submission, split_descriptor
from heocr_bench.scoring import score_submission
from . import config
from .validate import Refused

_cache, _lock = {}, threading.Lock()


def carriers_for(set_key, data_dir=None):
    with _lock:
        if set_key not in _cache:
            spec = config.SETS[set_key]
            desc = split_descriptor(spec["bench_id"], spec["split"])
            _cache[set_key] = (desc, load_carriers(desc, Path(data_dir) if data_dir else None))
        return _cache[set_key]


def roster(set_key, data_dir=None):
    return [f"{k}.txt" for k in carriers_for(set_key, data_dir)[1]]


def score_dir(set_key, directory, data_dir=None):
    desc, carriers = carriers_for(set_key, data_dir)
    try:
        sub = load_submission(Path(directory), carriers)
        result = score_submission(carriers, sub)
    except (ValueError, KeyError, UnicodeError, OSError) as exc:
        raise Refused(f"Checks failed: {exc}") from None
    view = desc["headline_view"]
    pooled = result["views"][view]["pooled"]
    report = {g: {k: v.get(k) for k in ("page_cer", "wer", "chars", "edits", "carriers")} for g, v in result["views"][view].items()}
    other = "all" if view == "filtered" else "filtered"
    report_other = {g: {k: v.get(k) for k in ("page_cer", "wer", "chars", "edits", "carriers")} for g, v in result["views"][other].items()}
    return {"set": set_key, "bench_set": config.SETS[set_key]["bench_id"], "headline_view": view,
            "cer_percent": round(100 * pooled["page_cer"], 2), "report": report, "report_other_view": {"view": other, **report_other},
            "manifest_sha256": desc["manifest_sha256"], "scorer_version": version("heocr-bench"), "bench_commit": config.BENCH_COMMIT}
