import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from openlb import config, public_results as results
from openlb.check_submission_pr import check_pr
from openlb.validate import Refused


class PublicResultsTests(unittest.TestCase):
    def setUp(self):
        self.pin = {
            "approved": True, "bench_id": "demo-open", "split": "public", "dataset": "Example/open",
            "dataset_revision": "a" * 40, "manifest_sha256": "b" * 64,
            "bench_commit": "c" * 40, "scorer_version": "1.2.3", "headline_view": "all",
        }
        self.document = {
            "schema": results.SCHEMA,
            "set": "demo-open",
            "system": {
                "name": "קורא Demo", "version": "1.0", "type": "open", "run": "local",
                "settings": "demo --he", "by": "Demo", "params": None,
            },
            "training_declaration": "unknown",
            "consent_cc0": True,
            "provenance": {key: self.pin[key] for key in results.PROVENANCE_FIELDS},
            "score": {"metric": results.METRIC, "view": "all", "carriers": 1, "chars": 5, "edits": 7},
        }
        self.document["result_sha256"] = results.result_digest(self.document)
        self.enterContext(patch.object(config, "PUBLIC_PR_SETS", {"demo-open": self.pin}))

    def test_public_launch_rejects_unapproved_set(self):
        with patch.object(config, "PUBLIC_PR_SETS", {}), self.assertRaisesRegex(Refused, "Unknown public set"):
            results.validate_result(results.encode_result(self.document))

    def test_schema_pins_and_digest_are_checked_independently(self):
        raw = results.encode_result(self.document)
        self.assertEqual(results.validate_result(raw, results.result_path(self.document)), self.document)
        with self.assertRaisesRegex(Refused, "filename"):
            results.validate_result(raw, "submissions/demo-open/someone-else.json")
        with self.assertRaisesRegex(Refused, "Duplicate JSON"):
            results.validate_result(raw.replace(b'"set":', b'"set": null, "set":'))
        for field in results.PROVENANCE_FIELDS:
            with self.subTest(field=field), self.assertRaisesRegex(Refused, field):
                altered = {**self.document, "provenance": {**self.document["provenance"], field: ""}}
                altered["result_sha256"] = results.result_digest(altered)
                results.validate_result(results.encode_result(altered))
        for changes, message in (
            ({"references": []}, "Result must have exactly"),
            ({"system": {**self.document["system"], "contact": "private"}}, "System must have exactly"),
            ({"training_declaration": "maybe"}, "declare training"),
            ({"score": {**self.document["score"], "carriers": True}}, "carriers must be an integer"),
            ({"score": {**self.document["score"], "edits": 1}}, "Result SHA-256"),
        ):
            with self.subTest(changes=changes), self.assertRaisesRegex(Refused, message):
                results.validate_result(results.encode_result({**self.document, **changes}))

    def test_scoring_requires_the_exact_public_package_and_registry_before_loading(self):
        source = {"url": results.SCORER_REPO + ".git", "vcs_info": {"vcs": "git", "commit_id": "wrong"}}
        dist = SimpleNamespace(version="1.2.3", read_text=lambda _: json.dumps(source))
        data, scoring = ModuleType("heocr_bench.data"), ModuleType("heocr_bench.scoring")
        descriptor = {"dataset": "Example/open", "revision": "a" * 40, "manifest_sha256": "b" * 64,
                      "headline_view": "all", "reference_access": "private"}
        data.split_descriptor = Mock(return_value=descriptor)
        data.load_carriers = Mock(return_value="carriers")
        details = {"reader": "Demo", "version": "1.0"}
        data.load_submission = Mock(return_value=(details, {}))
        counts = self.document["score"]
        scoring.score_submission = Mock(return_value={"views": {"all": {"pooled": counts}}})
        with patch.object(results.metadata, "distribution", return_value=dist), patch.dict(
                sys.modules, {"heocr_bench.data": data, "heocr_bench.scoring": scoring}):
            with self.assertRaisesRegex(Refused, "approved commit"):
                results.score_open_set(self.pin, Path("preds"), None)
            data.split_descriptor.assert_not_called()
            source["vcs_info"]["commit_id"] = self.pin["bench_commit"]
            with self.assertRaisesRegex(Refused, "approved public dataset"):
                results.score_open_set(self.pin, Path("preds"), None)
            data.load_carriers.assert_not_called()
            descriptor["reference_access"] = "public"
            notes, measured = results.score_open_set(self.pin, Path("preds"), None)
            self.assertEqual((notes, measured), (details, counts))
            data.load_carriers.assert_called_once_with(descriptor, None)
            scoring.score_submission.assert_called_once_with("carriers", (details, {}))

    def test_generated_json_is_the_only_file_needed_for_ci(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = tmp / "checkout"
        root.mkdir()
        def git(*args):
            return subprocess.check_output(("git", *args), cwd=root).decode().strip()

        git("init", "-q")
        git("config", "user.name", "Example")
        git("config", "user.email", "example@example.invalid")
        git("commit", "--allow-empty", "-qm", "Base")
        base = git("rev-parse", "HEAD")
        form = self.document["system"]
        args = argparse.Namespace(set="demo-open", preds=tmp / "preds", data=None, cc0=True,
                                  trained="unknown", **{k: v for k, v in form.items() if k not in ("name", "version")})
        details = {"reader": form["name"], "version": form["version"], "discarded": "extra metadata"}
        with patch.object(results, "score_open_set", return_value=(details, self.document["score"])):
            relative = results.build_result(args, root=root)
        payload = root / relative
        self.assertEqual(results.validate_result(payload.read_bytes(), relative), self.document)

        git("add", relative)
        git("commit", "-qm", "Submission")
        head = git("rev-parse", "HEAD")
        check_pr(base, head, cwd=root)
        git("switch", "-q", "--detach", base)
        payload.parent.mkdir(parents=True, exist_ok=True)
        payload.write_text("{}")
        git("add", relative)
        git("commit", "-qm", "Concurrent submission")
        with self.assertRaisesRegex(Refused, "already exists"):
            check_pr(git("rev-parse", "HEAD"), head, cwd=root)
        git("switch", "-q", "--detach", head)

        (root / "extra.txt").touch()
        git("add", "extra.txt")
        git("commit", "-qm", "Extra file")
        with self.assertRaisesRegex(Refused, "exactly one"):
            check_pr(base, git("rev-parse", "HEAD"), cwd=root)

        git("reset", "--hard", head)
        payload.unlink()
        payload.symlink_to("../other.json")
        git("add", relative)
        git("commit", "-qm", "Link")
        with self.assertRaisesRegex(Refused, "regular"):
            check_pr(base, git("rev-parse", "HEAD"), cwd=root)


class ExternalSetTests(unittest.TestCase):
    """Sets other than P-mod-open v0: a metric per set, an owner metric beside ours, and proposed sets refused."""

    def setUp(self):
        base = {"approved": True, "display_id": "Demo", "he": "דוגמה", "en": "Demo", "script_type": "printed", "split": "test", "family": "external", "dataset": "example/upstream", "dataset_revision": "d" * 40,
                "manifest_sha256": "e" * 64, "bench_commit": "f" * 40, "scorer_version": "0.2.0", "headline_view": "all"}
        self.pins = {
            "demo-lines": {**base, "bench_id": "demo-lines", "metric": "micro_cer", "owner_metric": "paper_cer", "carriers": 3, "chars": 40},
            "demo-tests": {**base, "bench_id": "demo-tests", "metric": "test_pass", "owner_metric": None, "carriers": 2, "tests": 5},
            "demo-pending": {**base, "approved": False},
        }
        self.enterContext(patch.object(config, "PUBLIC_PR_SETS", self.pins))

    def document(self, set_key, score):
        doc = {
            "schema": results.SCHEMA, "set": set_key,
            "system": {"name": "Demo", "version": "1.0", "type": "open", "run": "local", "settings": "demo",
                       "by": "Demo", "params": None},
            "training_declaration": "no", "consent_cc0": True,
            "provenance": {key: self.pins[set_key][key] for key in results.PROVENANCE_FIELDS}, "score": score,
        }
        doc["result_sha256"] = results.result_digest(doc)
        return doc

    def test_a_cer_set_with_an_owner_metric(self):
        score = {"metric": "micro_cer", "view": "all", "carriers": 3, "chars": 40, "edits": 2,
                 "owner_metric": {"name": "paper_cer", "value": 0.05}}
        doc = self.document("demo-lines", score)
        self.assertEqual(results.validate_result(results.encode_result(doc)), doc)
        for changes, message in (
            ({"owner_metric": {"name": "other", "value": 0.05}}, "Owner metric"),
            ({"owner_metric": {"name": "paper_cer", "value": "low"}}, "Owner metric"),
            ({"metric": "micro_page_cer"}, "metric or view"),
            ({"edits": -1}, "edits must be"),
            ({"chars": 41}, "registered count"),
        ):
            with self.subTest(changes=changes), self.assertRaisesRegex(Refused, message):
                results.validate_result(results.encode_result(self.document("demo-lines", {**score, **changes})))
        without = {key: value for key, value in score.items() if key != "owner_metric"}
        with self.assertRaisesRegex(Refused, "Score must have exactly"):
            results.validate_result(results.encode_result(self.document("demo-lines", without)))

    def test_a_test_pass_set_counts_tests(self):
        score = {"metric": "test_pass", "view": "all", "carriers": 2, "tests": 5, "passed": 4}
        doc = self.document("demo-tests", score)
        self.assertEqual(results.validate_result(results.encode_result(doc)), doc)
        with self.assertRaisesRegex(Refused, "passed <= tests"):
            results.validate_result(results.encode_result(self.document("demo-tests", {**score, "passed": 6})))
        with self.assertRaisesRegex(Refused, "Score must have exactly"):
            results.validate_result(results.encode_result(self.document("demo-tests", {**score, "chars": 9})))

    def test_pending_sets_fail_closed_before_scoring_or_json_validation(self):
        args = argparse.Namespace(set="demo-pending")
        with patch.object(results, "score_open_set") as scorer:
            with self.assertRaisesRegex(Refused, "pending approval"):
                results.build_result(args)
            scorer.assert_not_called()
        doc = self.document("demo-pending", {})
        with self.assertRaisesRegex(Refused, "pending approval"):
            results.validate_result(results.encode_result(doc))

    def test_publisher_keeps_raw_counts_and_displays_failure_share(self):
        from hashlib import sha256
        from openlb.publish_pr import publish
        from openlb.store import LocalStore, get_json

        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        public = LocalStore(tmp)
        for set_key, score, value in (
            ("demo-tests", {"metric": "test_pass", "view": "all", "carriers": 2, "tests": 5, "passed": 4}, 20),
            ("demo-lines", {"metric": "micro_cer", "view": "all", "carriers": 3, "chars": 40, "edits": 2,
                            "owner_metric": {"name": "paper_cer", "value": 0.08}}, 5),
        ):
            doc = self.document(set_key, score)
            raw = results.encode_result(doc)
            path = results.result_path(doc)
            publish(public, raw, path, sha256(raw).hexdigest(), dry_run=True)
            row, = get_json(public, "results.json", None)["systems"]
            self.assertEqual(row["scores"][set_key], value)
            for key in results.score_fields(self.pins[set_key])[2:]:
                self.assertEqual(row["provenance"][set_key][key], score[key])

    def test_external_sets_score_through_open_sets_after_the_pins(self):
        pin = self.pins["demo-lines"]
        source = {"url": results.SCORER_REPO, "vcs_info": {"vcs": "git", "commit_id": pin["bench_commit"]}}
        dist = SimpleNamespace(version="0.2.0", read_text=lambda _: json.dumps(source))
        data, open_sets = ModuleType("heocr_bench.data"), ModuleType("heocr_bench.open_sets")
        data.split_descriptor = Mock(return_value={"reference_access": "public", "source": "example/upstream",
                                                   "revision": "d" * 40, "manifest_sha256": "e" * 64,
                                                   "headline_view": "all", "metric": "micro_cer", "units": 3,
                                                   "owner_metric": {"name": "paper_cer"}})
        counts = {"metric": "micro_cer", "view": "all", "carriers": 3, "chars": 40, "edits": 2,
                  "owner_metric": {"name": "paper_cer", "value": 0.05}}
        open_sets.score_set = Mock(return_value=({"reader": "Demo", "version": "1.0"}, counts))
        with patch.object(results.metadata, "distribution", return_value=dist), patch.dict(
                sys.modules, {"heocr_bench.data": data, "heocr_bench.open_sets": open_sets}):
            self.assertEqual(results.score_open_set(pin, Path("preds"), None)[1], counts)
            open_sets.score_set.assert_called_once_with("demo-lines", Path("preds"), None)
            data.split_descriptor.return_value["revision"] = "0" * 40
            with self.assertRaisesRegex(Refused, "approved public dataset"):
                results.score_open_set(pin, Path("preds"), None)


if __name__ == "__main__":
    unittest.main()
