"""Submission, Worker and publication configuration."""
import json
import os
from pathlib import Path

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
        "approved": True,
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
    # Eval approval is recorded per set in this catalog. All pins are populated before opening intake.
    **json.loads(Path(__file__).with_name("external_sets.json").read_text(encoding="utf-8")),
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
