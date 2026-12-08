"""Verify the released v0 scoring scopes and optionally replay saved predictions."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

from .public_results import approved_set, registered_public_split
from .validate import Refused

BOARD_COMMIT = "0f5a22423a68efb750be18d79c2da76e20a23a69"
BOARD_SHA256 = "b123b06e844b8bd2e1f6e83ec149969b3c5bb6d56dd9ef1a95b9cf1d736158e5"
BOARD_URL = f"https://raw.githubusercontent.com/HeOCR/hebrew-ocr-leaderboard/{BOARD_COMMIT}/results.json"


def released_board(pin):
    with urlopen(Request(BOARD_URL, headers={"User-Agent": "research-crawler/1.0"}), timeout=30) as download:
        raw = download.read()
    if hashlib.sha256(raw).hexdigest() != BOARD_SHA256:
        raise Refused("Released board SHA-256 mismatch")
    board = json.loads(raw)
    if (board["benchmark"]["dataset"] != pin["dataset"]
            or board["benchmark"]["manifest_sha256"] != pin["manifest_sha256"]
            or board["document_types"]["manifest_sha256"] != pin["manifest_sha256"]):
        raise Refused("Released board disagrees with the approved v0 manifest")
    return board


def counts(views, keys):
    return {view: {group: {key: cell.get(key, 0) for key in keys}
                   for group, cell in groups.items()}
            for view, groups in views.items()}


def verify_v0(predictions):
    pin = approved_set("p-mod-open-v0")
    desc = registered_public_split(pin)
    board = released_board(pin)

    from heocr_bench.data import load_carriers, load_submission, read_asset
    from heocr_bench.scoring import score_submission

    manifest = json.loads(read_asset(desc, None, "manifest.json", pin["manifest_sha256"]))
    originals = load_carriers(desc)
    matched = {item["id"] for page in manifest["pages"] for item in page["carriers"]
               if item.get("release_transform") is None}
    scopes = {"original": originals, "matched": {key: originals[key] for key in matched}}
    denominators = {}
    for name, carriers in scopes.items():
        if len(carriers) != board["document_types"]["scope_carriers"][name]:
            raise Refused("Released board carrier scope changed")
        # Blank predictions exercise the real scorer's reference masks and counts.
        # They are a denominator check and are never reported as reader results.
        empty = ({"text_format": "plain"}, dict.fromkeys(carriers, ""))
        denominators[name] = counts(score_submission(carriers, empty)["views"], ("chars",))

    for row in board["rows"]:
        expected = row["views"]
        reference = counts(expected, ("chars",))
        matching = [name for name, calculated in denominators.items() if calculated == reference]
        if len(matching) != 1:
            raise Refused("Released board row disagrees with the scorer's reference scope")
        for groups in expected.values():
            for key in ("chars", "edits"):
                if groups["pooled"][key] != sum(cell[key] for group, cell in groups.items() if group != "pooled"):
                    raise Refused("Released board pooled figure disagrees with its stratum counts")
        if predictions is not None:
            carriers = scopes[matching[0]]
            submission = load_submission(predictions / row["id"], carriers)
            measured = score_submission(carriers, submission)["views"]
            if counts(measured, ("chars", "edits")) != expected:
                raise Refused("Saved predictions do not reproduce a released row")

    count = len(board["rows"])
    if predictions is None:
        print(f"Verified scorer denominators and released pooled counts for {count} v0 rows.")
    else:
        print(f"Reproduced all released page-CER counts from saved predictions for {count} v0 rows.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, help="Directory of released prediction folders, one per board row")
    args = parser.parse_args()
    try:
        if args.predictions and args.predictions.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise Refused("Keep saved predictions outside the repository")
        verify_v0(args.predictions)
    except Refused as exc:
        parser.exit(1, f"{exc}\n")
    except (OSError, ValueError, KeyError):
        parser.exit(1, "The v0 check could not read or score the pinned inputs.\n")


if __name__ == "__main__":
    main()
