# Submit an open-set result

Use the sets with `approved: true` in [the set configuration](openlb/config.py) and [external catalog](openlb/external_sets.json). Pending sets can be scored locally but cannot accept results PRs. For P-mod-open v0, its figures are not comparable with P-mod-open
v0.1 on the benchmarks page. Its public images have the State emblem masked,
while the released v0 scores were run on the unmasked originals.

## Run the evaluation locally

1. Pick a versioned set from the allowlist. Get the exact public dataset at
   its `dataset_revision` and use the `bench_commit` from that same entry.
   Create a Python 3.11+ environment and install the public scorer at that
   commit, replacing `BENCH_COMMIT` below with the full hex commit ID. Use
   `heocr-bench[external]` for the external sets and `heocr-bench[external,omni]`
   for OmniParseBench, which needs Python 3.12 or later. The OmniParse extra installs the owner wheel by SHA-256.

   ```sh
   python -m pip install 'heocr-bench @ git+https://github.com/HeOCR/heocr-bench.git@BENCH_COMMIT'
   ```

2. Run your system on the release inputs. For an external set, run
   `heocr-bench units --set SET_KEY` for the expected IDs and input locations.
   Save one UTF-8 `<unit-id>.txt` per unit outside this checkout, in logical
   reading order. For OmniParseBench, save page HTML in the same `.txt` files.
   Use an empty file when the system returns no output. The scorer rejects
   missing IDs, extra files, symlinks and invalid UTF-8.
   Include `metadata.json` as described in the
   [public scorer instructions](https://github.com/HeOCR/heocr-bench#install-and-score).
   The PR uses the reader name and version from this file.
3. From the leaderboard checkout, run the submission command. It calls the
   same public scorer as `heocr-bench score`, checks the release pins, and
   prints the generated JSON path. For unrestricted sets, omit `--data` to let the scorer load the
   exact public revision itself. For GlotOCR, CHURRO-DS and METATR, obtain
   your own authorized copy and pass `--data`. Use `--trained yes`, `no` or `unknown`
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

Maintain the external catalog in [`openlb/external_sets.json`](openlb/external_sets.json).
Add new entries with `approved: false`, their dataset revision, manifest SHA-256,
scorer Git commit, metric, view and denominators. When eval approves the pins,
terms and metric, flip that entry to `approved: true` in a reviewed code PR.
The site consumes the same catalog. Refresh its copy and regenerate both
languages after the approval PR merges.

## External sets

The [catalog](openlb/external_sets.json) records the current approval flags and
full scorer and dataset pins. Pending sets can be scored with the pinned scorer
using `heocr-bench score --set SET_KEY --preds ../reader-output`. Add `--data DIR`
for a local copy. GlotOCR, CHURRO-DS and METATR require this option. HeOCR does
not redistribute images, references or predictions. METATR is drawn from
CHURRO’s test set. The scores are reported separately and never pooled.

| Key | Script type | Units | Licence and access | Headline metric |
| --- | --- | --- | --- | --- |
| `dictarashi-test` | printed | 1,120 lines | CC BY-NC 4.0, fetch upstream | pooled CER |
| `glotocr-heb` | printed | 200 images | Evaluation only, no training or redistribution. Request access and download from Hugging Face. | pooled CER |
| `rivok-v1-oldbooks` | printed | 1,087 lines | CC BY-SA 4.0 data, Apache-2.0 scorer, fetch upstream | pooled CER |
| `rivok-v1-mixed-he` | printed | 180 lines | CC BY-SA 4.0 data, Apache-2.0 scorer, fetch upstream | pooled CER |
| `rivok-v1-pages` | printed | 9 pages | CC BY-SA 4.0 data, Apache-2.0 scorer, fetch upstream | pooled CER |
| `omniparse-heb` | printed | 9 pages, 30 tests | Tests CC BY 4.0, FinePDFs ODC-BY, other document rights vary by source. Fetch upstream. | failure share |
| `churro-ds-heb` | handwritten | 30 pages | Research purposes only. Download your own copy. | pooled CER |
| `metatr` | handwritten | 10 pages | No stated licence. Download your own copy for local scoring. | pooled CER |

HebOCRBench v1 withholds references. CC-OCR, MTVQA and RRC-MLT have no Hebrew subset.

A result for one of these sets has the same fields as a P-mod-open result. Its `score` follows the set's metric:

- micro CER sets: `metric`, `view`, `carriers`, `chars`, `edits`, and `owner_metric` (`name`, `value`) where the set has one;
- `omniparse-heb`: `metric` `test_pass`, `view`, `carriers`, `tests`, `passed`.

For OmniParseBench, display and rank failure share `(tests - passed) / tests` (lower is better). For CER sets the board ranks by our pooled CER: edits over reference characters after NFKC and the pinned `line_fold_v1`
folds, the same normalisation on every set. The owner's metric is shown beside it, so a row can be compared
with the owner's paper. HeOCR's own sets join this list as their open DEV parts are published.

## Contributing

Discuss proposed sets and scoring changes in an issue, then open a code PR with tests and documentation. Never commit benchmark images, references, predictions or credentials. Maintainers require eval approval for each set, metric, access terms and exact pins before accepting results. See the scorer’s registry and documentation for reproducibility; report licensing uncertainties rather than assuming permission.
