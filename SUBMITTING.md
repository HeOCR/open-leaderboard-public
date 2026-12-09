# Submit an open-set result

The approved sets are listed in
`PUBLIC_PR_SETS` in [`openlb/config.py`](openlb/config.py). Today that is
`p-mod-open-v0`. It is version 0: its figures are not comparable with P-mod-open
v0.1 on the benchmarks page. Its public images have the State emblem masked,
while the released v0 scores were run on the unmasked originals.

## Run the evaluation locally

1. Pick a versioned set from the allowlist. Get the exact public dataset at
   its `dataset_revision` and use the `bench_commit` from that same entry.
   Create a Python 3.11+ environment and install the public scorer at that
   commit, replacing `BENCH_COMMIT` below with the full hex commit ID.

   ```sh
   python -m pip install 'heocr-bench @ git+https://github.com/HeOCR/heocr-bench.git@BENCH_COMMIT'
   ```

2. Run your system on the release images. Put its outputs in a directory
   outside this checkout. Use one UTF-8 `<carrier-id>.txt` per image, in
   logical reading order. Use an empty file when the system returns no text.
   Include `metadata.json` as described in the
   [public scorer instructions](https://github.com/HeOCR/heocr-bench#install-and-score).
   The PR uses the reader name and version from this file.
3. From the leaderboard checkout, run the submission command. It calls the
   same public scorer as `heocr-bench score`, checks the release pins, and
   prints the generated JSON path. Omit `--data` to let the scorer load the
   exact public revision itself. Use `--trained yes`, `no` or `unknown`
   for the system's training exposure to this set's images or references.

   ```sh
   python -m openlb.public_results score \
     --set APPROVED_SET_KEY \
     --preds ../reader-output \
     --data ../open-dataset \
     --type open --run local --trained unknown \
     --settings 'Reproduction command and settings go here' \
     --by 'Name to display' --cc0
   ```

   The `--cc0` flag consents to publication of the submitted aggregate and
   public attribution under CC0. Provide enough public settings for a
   reviewer to rerun the system. Keep contact details, credentials, images,
   predictions, and reference text outside Git. Held-out sets are handled
   by eval.

## Open a results-only PR

Run `python -m openlb.public_results check submissions/SET/SYSTEM-VERSION.json`
on the generated path. Add that one file and open a PR against `main`. Use a
separate PR for each set. Existing system-version results stay in history;
ask maintainers to review any correction.

The JSON contains the system identity and reproducibility settings, the
training declaration, the exact dataset revision and manifest SHA-256, the
scorer commit and version, and the headline view's aggregate carrier,
character and edit counts. Micro page CER is edits divided by reference
characters. The digest covers all fields except `result_sha256`, serialized
with sorted keys, compact separators and UTF-8.

The **Validate open leaderboard result** workflow uses the base branch's
validator and pins. It checks the added file, schema, provenance and digest
at the PR head. It does not run the submitted system or fetch benchmark data.
A green check means the JSON passed these checks. Reviewers examine
provenance and can reproduce the run separately. Maintainers merge only with
`python -m openlb.merge_pr PR_NUMBER`, which reruns main's validator and
refuses a PR that changes anything besides its one result file, so a PR that
edits CI cannot be merged as a result. Eval approval is required before any
result is published to the leaderboard.

## Register a public release

Maintainers add a versioned set key to `PUBLIC_PR_SETS` in a reviewed code PR
after eval approves the public release and scorer. Each entry has
`bench_id`, `split`, `dataset` (the public Hugging Face dataset ID),
`dataset_revision` (the exact 40-character commit), `manifest_sha256`,
`headline_view`, `bench_commit` and `scorer_version`. The scorer's registry
must designate that split public and carry the same dataset, revision,
manifest and headline view. The Worker’s private-test placeholder is outside
this allowlist.
