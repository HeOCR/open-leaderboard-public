"""Merge one results-only PR (maintainers only). The PR's own CI is not trusted: this reruns the validator.

    python -m openlb.merge_pr PR_NUMBER [--yes]

It fetches the PR head and the current main, runs this checkout's check_submission_pr (which refuses any PR
that changes anything besides one new submissions/SET/ID.json, .github/ included), and only then squash-merges
with gh, pinned to the exact head it checked. Without --yes it only prints the verdict.
Run it from a clean checkout of main: the validator used is the one in this working tree."""

import argparse
import json
import subprocess
from pathlib import Path

from .check_submission_pr import check_pr
from .validate import Refused

ROOT = Path(__file__).resolve().parents[1]


def run(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd).decode().strip()


def pr_info(number):
    raw = run("gh", "pr", "view", str(number), "--json", "headRefOid,baseRefName,state,files")
    return json.loads(raw)


def verdict(number, info, cwd=ROOT):
    if info["state"] != "OPEN" or info["baseRefName"] != "main":
        raise Refused("Only an open PR against main can be merged")
    files = [f["path"] for f in info["files"]]
    if len(files) != 1 or not files[0].startswith("submissions/"):
        raise Refused(f"A results PR changes exactly one file under submissions/, not: {', '.join(files)}")
    head = info["headRefOid"]
    run("git", "fetch", "--no-tags", "-q", "origin", "main:refs/remotes/origin/main", cwd=cwd)
    run("git", "fetch", "--no-tags", "-q", "origin", f"refs/pull/{number}/head", cwd=cwd)
    if run("git", "rev-parse", "FETCH_HEAD", cwd=cwd) != head:
        raise Refused("The PR head moved while checking")
    if run("git", "status", "--porcelain", "--untracked-files=no", cwd=cwd):
        raise Refused("Run from a clean checkout: the validator in this working tree is the one used")
    base = run("git", "rev-parse", "origin/main", cwd=cwd)
    if run("git", "rev-parse", "HEAD", cwd=cwd) != base:
        raise Refused("Check out the current origin/main first, so the validator is main's")
    check_pr(base, head, cwd=cwd)
    return base, head


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("number", type=int)
    parser.add_argument("--yes", action="store_true", help="merge after a passing check")
    args = parser.parse_args(argv)
    try:
        base, head = verdict(args.number, pr_info(args.number))
    except (Refused, subprocess.CalledProcessError, UnicodeError) as exc:
        parser.exit(1, f"Refused: {exc}\n")
    print(f"Validated PR {args.number} at {head} against main {base}")
    if args.yes:
        run("gh", "pr", "merge", str(args.number), "--squash", "--delete-branch", "--match-head-commit", head)
        print(f"Merged PR {args.number}")


if __name__ == "__main__":
    main()
