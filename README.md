# HeOCR open leaderboard: submissions

The [open leaderboard](https://heocr.org/en/open-leaderboard.html) ranks Hebrew OCR systems on open sets, all scored
with the same public script. Anyone can add a system: researchers, companies, other projects. The submission is one
JSON file of aggregate counts in a pull request; your images, outputs and code stay with you.

## Submit your system in four steps

1. **Get the set and the scorer.** The approved sets are in `PUBLIC_PR_SETS` in [`openlb/config.py`](openlb/config.py).
   Today that is `p-mod-open-v0`: 65 page images of modern Hebrew documents at
   [HeOCR/p-mod-open-v0](https://huggingface.co/datasets/HeOCR/p-mod-open-v0) (revision `8a33359…`). Install the
   pinned scorer and this repository's tools:

   ```sh
   python -m pip install 'heocr-bench @ git+https://github.com/HeOCR/heocr-bench.git@830bd1e314f165cf034db15871a39c61db5e52f5'
   git clone https://github.com/HeOCR/open-leaderboard-public && cd open-leaderboard-public
   ```

2. **Run your system** on every image. Write one UTF-8 `<image-id>.txt` per image, in reading order (an empty file
   if it found no text), and a `metadata.json` with `reader`, `version`, `license`, `"weights": "open"` or
   `"closed"`, and a `params` object (it may be empty). Keep the outputs outside this checkout.

3. **Score and make the result file.** Replace the paths and the settings text:

   ```sh
   python -m openlb.public_results score --set p-mod-open-v0 --preds ../my-outputs \
     --type open --run local --trained unknown \
     --settings 'Exact command, model files and settings, so anyone can rerun it' \
     --by 'Name to display' --cc0
   python -m openlb.public_results check submissions/p-mod-open-v0/<generated-name>.json
   ```

   `--type` is `open` (open weights), `free-closed` (closed but free to use) or `paid`; `--run` is `local` or
   `cloud`; `--params` is the model's parameter count, if known; `--trained` is `yes`, `no` or `unknown` for whether
   the system saw this set's images or references in training. `--data DIR` uses a local copy of the set instead of
   downloading it. `--cc0` agrees to publish the aggregate counts and your attribution under CC0.

4. **Open a pull request** that adds only that one file. The **Validate open leaderboard result** check runs on it.
   A maintainer reviews it, HeOCR's evaluation team can rerun your system from the settings you gave, and the
   row then appears on the board. [The Surya 2.5 PR](https://github.com/HeOCR/open-leaderboard-public/pull/20)
   is a worked example, including how its outputs were turned into text files.

The [external catalog](openlb/external_sets.json) lists the pinned releases and approval flags for
DictaRashi, GlotOCR, Rivok, OmniParseBench, CHURRO-DS and METATR. Eval approves each set
before its flag is enabled for submissions.

[SUBMITTING.md](SUBMITTING.md) has the details: the JSON fields, the digest, and how maintainers merge and publish.
Questions go in an issue.

## How this repository works

An upload Worker (Cloudflare, private R2 bucket), a scoring job (GitHub Actions) and a review tool. Scores are computed with the pinned public scorer
([heocr-bench](https://github.com/HeOCR/heocr-bench), commit in `requirements.txt`; the board names the script version). Results are published under CC0
in https://huggingface.co/datasets/HeOCR/open-leaderboard-results.

- `worker/`: the upload page, the rate limits (hashed IP, kept 30 days), the narrow job API. No scoring here.
- `job.py`, `openlb/`: checks the ZIP (roster exactly the set's image ids, UTF-8, size, no path tricks, links, encrypted members or zip bombs), scores it, stores the pending row.
- `approve.py`: our manual review (list, show, approve, reject, takedown with a public history entry, verify), run by ops. Nothing shows on the board before it.
- [Results-only PRs](https://github.com/HeOCR/open-leaderboard-public/blob/main/SUBMITTING.md): submitters run the public scorer locally and propose one aggregate JSON result for an approved open set. CI checks it against the release pins on the base branch.
- `openlb/merge_pr.py`: the only way maintainers merge a results-only PR (`python -m openlb.merge_pr N`, then `--yes`). It reruns main's validator on the PR head and refuses any PR that changes more than one file under `submissions/`, `.github/` included, because the PR's own CI check runs the PR's copy of the workflow.
- `openlb/publish_pr.py`: after a results PR is merged and eval has approved the file's SHA-256 in writing, a maintainer publishes it to the public `results.json` (`python -m openlb.publish_pr submissions/SET/ID.json --approved-sha256 HEX`, with `--ours` for HeOCR's own system or `--run-by-heocr` for another reader whose outputs HeOCR produced). It reads the file from `origin/main` only, refuses it if the merge that added it changed any other file, validates it again, and is closed while `PUBLICATION_APPROVED` is off. `LOCAL_PUBLIC=DIR` gives a dry run, which also works while `PUBLICATION_APPROVED` is off, so eval can read the exact `results.json` before the switch.
- `.github/CODEOWNERS` names the reviewer for CI and the tools. It is advisory: this repository does not require code-owner review in branch protection, so it only requests a review. The enforced path for results is `openlb.merge_pr`.
- No secrets in this repository: the job holds one narrow bearer token for the Worker's job API, nothing else.

## הגשת תוצאות ל־P-mod-open v0

ההגשה היא ל־P-mod-open v0. אי אפשר להשוות את התוצאות שלו לתוצאות של v0.1 ב[עמוד מדדי הביצועים](https://heocr.org/benchmarks.html).

סמל המדינה מוסתר בתמונות הזמינות לציבור. התוצאות שפורסמו עבור v0 נמדדו על תמונות המקור, שבהן הסמל גלוי.

## Submissions for P-mod-open v0

Submissions use P-mod-open v0. Its figures are not comparable to the v0.1 figures on the [benchmarks page](https://heocr.org/en/benchmarks.html).

The public images have the State emblem masked. The released v0 scores were run on unmasked originals.

Worker scoring and publication are disabled by default. Configure a deployment’s
Worker route, storage and credentials before enabling it. The results-only PR flow
uses its own approved scorer and dataset pins. For each uploaded set the submitter declares
whether the system was trained on its images or references: yes, no, or not
known. A yes is displayed and excluded from that set's ranking and best-score
mark. Not known is displayed as such. Reviewers check available provenance and
reproduction evidence before accepting a row. Publication requires eval sign-off.

## Submission roadmap

**OLB-PR · Results-only PR intake.** The local scoring command and the JSON check
are ready for review. Outside submissions open once the repo is accessible to
submitters and eval accepts the scorer and public dataset pins. Accepted PRs
are review records. The Worker intake and ops publication flow use separate
launch approvals.

## Released v0 verification

CI uses the pinned public scorer to verify the reference character counts for
the full and pixel-matched scopes. It checks each released pooled count
against the published capture-stratum counts. For a replay from saved OCR
outputs, run `python -m openlb.verify_v0 --predictions ../saved-outputs` with
one submission directory per released board row. The inputs stay outside Git.
