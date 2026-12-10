"""Submission, Worker and publication configuration."""
import os

# Default set metadata for the disabled Worker intake.
SETS = {
    "modern": {"bench_id": "p-mod-open-v0", "split": "test", "he": "מסמכים מודרניים", "en": "Modern documents", "id": "P-mod-open"},
}
BENCH_COMMIT = "18a0f5f966be29241407c52ff7dd5818cea5735d"   # heocr-bench pinned; bumped only with eval's OK

# Worker scoring and publication are separate from results-only PR intake.
LAUNCH_SCORER_ACCEPTED = False
PUBLICATION_APPROVED = True  # Eval signed off on 2026-12-09 (results.json 444016a1, seven P-mod-open v0 rows).

# The results-only PR intake has its own allowlist. See SUBMITTING.md for the
# required pins. The SETS placeholder above plays no part in it.
PUBLIC_PR_SETS = {
    # Approved public release for results-only PRs.
    "p-mod-open-v0": {
        "bench_id": "p-mod-open-v0",
        "display_id": "P-mod-open v0",
        "split": "test",
        "dataset": "HeOCR/p-mod-open-v0",
        "dataset_revision": "8a333595aa86eada04af089845347b28134fd31b",
        "manifest_sha256": "f173417a49f960f8bdd2bf9950a9e676d2070aeb6d6a6a3b0066887af6a11190",
        "headline_view": "filtered",
        "bench_commit": "830bd1e314f165cf034db15871a39c61db5e52f5",
        "scorer_version": "0.1.0",
    },
}

# Proposed public sets: external benchmarks whose references are public, scored by heocr-bench's open_sets at a pinned
# upstream revision (family "external"). A set moves into PUBLIC_PR_SETS, with its pins filled in from the heocr-bench
# release, only with eval's OK; until then a result for it is refused. HeOCR's own sets' open DEV parts join the same way.
# The pins are left empty here on purpose: they come from heocr-bench's registry.json at the approved bench_commit.
def _external(bench_id, display_id, he, en, metric="micro_cer", view="all", owner_metric=None, script_type="printed"):
    return {"bench_id": bench_id, "display_id": display_id, "he": he, "en": en, "family": "external", "split": "test",
            "dataset": None, "dataset_revision": None, "manifest_sha256": None, "headline_view": view,
            "metric": metric, "owner_metric": owner_metric, "script_type": script_type, "bench_commit": None, "scorer_version": None}


PROPOSED_PR_SETS = {
    "dictarashi-test": _external("dictarashi-test", "DictaRashi", "כתב רש\"י (DictaRashi)", "Rashi script (DictaRashi)",
                                 owner_metric="dictarashi_letters_cer"),
    "glotocr-heb": _external("glotocr-heb", "GlotOCR Bench (Hebrew script)", "GlotOCR (כתב עברי)", "GlotOCR (Hebrew script)",
                             owner_metric="glotocr_cer_mean"),
    "rivok-v1-oldbooks": _external("rivok-v1-oldbooks", "Rivok set-v1, old books", "Rivok: ספרים ישנים", "Rivok: old books",
                                   owner_metric="rivok_oldbooks_cer"),
    "rivok-v1-mixed-he": _external("rivok-v1-mixed-he", "Rivok set-v1, mixed lines", "Rivok: שורות מעורבות", "Rivok: mixed lines",
                                   owner_metric="rivok_mixed_cer"),
    "rivok-v1-pages": _external("rivok-v1-pages", "Rivok set-v1, pages", "Rivok: עמודים", "Rivok: pages", owner_metric="rivok_page_cer"),
    "omniparse-heb": _external("omniparse-heb", "OmniParseBench (Hebrew script)", "OmniParseBench (כתב עברי)",
                               "OmniParseBench (Hebrew script)", metric="test_pass"),
    "churro-ds-heb": _external("churro-ds-heb", "CHURRO-DS (Hebrew)", "CHURRO-DS (עברית)", "CHURRO-DS (Hebrew)",
                               owner_metric="churro_nls_mean", script_type="handwritten"),
    "metatr": _external("metatr", "METATR (Hebrew)", "METATR (עברית)", "METATR (Hebrew)", script_type="handwritten"),
}

PUBLIC_REPO = os.environ.get("RESULTS_REPO", "HeOCR/open-leaderboard-results")           # public, CC0

# upload limits (eval to confirm against real carrier counts and sizes)
MAX_UPLOAD_BYTES = 20 * 1024 * 1024          # per set, the zip as uploaded (eval's rule)
MAX_UNZIPPED_BYTES = 60 * 1024 * 1024        # sum of members once unpacked
MAX_MEMBER_BYTES = 8 * 1024 * 1024           # one carrier's text
MAX_MEMBERS = 400                            # a roster has at most ~100 files; a margin for metadata only
# rate limits live in the Worker (worker/src/limits.js); hashed IPs are kept 30 days
IP_RETENTION_DAYS = 30
# form field limits
NAME_MAX, VERSION_MAX, SETTINGS_MAX, CONTACT_MAX, BY_MAX = 80, 40, 500, 200, 80
TYPES = ("open", "free-closed", "paid")
RUNS = ("local", "cloud")
TRAINED = ("no", "yes", "unknown")
