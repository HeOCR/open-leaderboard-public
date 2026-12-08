"""Validate a results-only PR from Git objects without checking out the PR."""

import argparse
import re
import subprocess

from .public_results import MAX_RESULT_BYTES, validate_result
from .validate import Refused


def git(*args, cwd=None):
    return subprocess.check_output(("git", *args), cwd=cwd)


def check_pr(base, head, *, cwd=None):
    if any(not re.fullmatch(r"[0-9a-f]{40}", commit) for commit in (base, head)):
        raise Refused("Expected the base and head commit IDs")
    changes = git("diff", "--no-ext-diff", "--name-status", "--no-renames", "-z",
                  f"{base}...{head}", "--", cwd=cwd).split(b"\0")
    if len(changes) != 3 or changes[0] != b"A":
        raise Refused("A results PR must add exactly one JSON file and cannot change other files")
    relative = changes[1].decode("utf-8")
    if not re.fullmatch(r"submissions/[a-z0-9-]+/[a-z0-9א-ת-]+\.json", relative):
        raise Refused("Expected the generated JSON path under submissions/")
    if git("ls-tree", base, "--", relative, cwd=cwd):
        raise Refused("A result for this system version and set already exists on the base branch")
    entry = git("ls-tree", head, "--", relative, cwd=cwd)
    if not entry.startswith(b"100644 blob "):
        raise Refused("The result must be a regular, non-executable JSON file")
    obj = f"{head}:{relative}"
    if int(git("cat-file", "-s", obj, cwd=cwd)) > MAX_RESULT_BYTES:
        raise Refused(f"Results JSON is larger than {MAX_RESULT_BYTES} bytes")
    validate_result(git("cat-file", "blob", obj, cwd=cwd), relative)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    try:
        check_pr(args.base, args.head)
    except (Refused, UnicodeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Validated one open-set result at {args.head}")


if __name__ == "__main__":
    main()
