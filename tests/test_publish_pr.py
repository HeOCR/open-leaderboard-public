import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from openlb import config, public_results as results, publish_pr
from openlb.store import LocalStore, get_json
from openlb.validate import Refused


class PublishMergedResultTests(unittest.TestCase):
    def setUp(self):
        self.pin = {
            "approved": True, "bench_id": "demo-open", "split": "public", "dataset": "Example/open",
            "dataset_revision": "a" * 40, "manifest_sha256": "b" * 64,
            "bench_commit": "c" * 40, "scorer_version": "1.2.3", "headline_view": "filtered",
        }
        self.enterContext(patch.object(config, "PUBLIC_PR_SETS", {"demo-open": self.pin}))
        self.enterContext(patch.object(config, "SETS", {"demo": {"bench_id": "demo-open", "split": "public",
                                                                 "he": "הדגמה", "en": "Demo", "id": "Demo-open"}}))
        self.enterContext(patch.object(config, "PUBLICATION_APPROVED", True))
        self.public = LocalStore(self.enterContext(tempfile.TemporaryDirectory()))

    def result(self, name="Demo reader", version="1.0", edits=7, trained="no"):
        document = {
            "schema": results.SCHEMA, "set": "demo-open",
            "system": {"name": name, "version": version, "type": "open", "run": "local",
                       "settings": "demo --he", "by": "Demo", "params": None},
            "training_declaration": trained, "consent_cc0": True,
            "provenance": {key: self.pin[key] for key in results.PROVENANCE_FIELDS},
            "score": {"metric": results.METRIC, "view": "filtered", "carriers": 2, "chars": 40, "edits": edits},
        }
        document["result_sha256"] = results.result_digest(document)
        raw = results.encode_result(document)
        return raw, results.result_path(document), hashlib.sha256(raw).hexdigest()

    def test_publishes_the_row_the_site_reads(self):
        raw, path, digest = self.result()
        sid, changed = publish_pr.publish(self.public, raw, path, digest, ours=True,
                                          today=__import__("datetime").date(2026, 12, 9))
        self.assertTrue(changed)
        data = get_json(self.public, "results.json", None)
        self.assertEqual(data["sets"], [{"k": "demo-open", "id": "Demo-open", "he": "הדגמה", "en": "Demo",
                                         "release": "a" * 40}])
        (row,) = data["systems"]
        self.assertEqual(row["id"], sid)
        self.assertEqual((row["scores"], row["trained"], row["ours"], row["verified"], row["date"]),
                         ({"demo-open": 17.5}, {"demo-open": "no"}, True, None, "2026-12-09"))
        self.assertNotIn("run_by", row)
        self.assertEqual(row["provenance"]["demo-open"]["file_sha256"], digest)
        self.assertEqual(self.public.get_bytes(path), raw)
        self.assertEqual(publish_pr.publish(self.public, raw, path, digest, ours=True), (sid, False))

    def test_verified_date_and_display_id(self):
        raw, path, digest = self.result()
        self.pin["display_id"] = "Demo-open v0"
        publish_pr.publish(self.public, raw, path, digest, ours=True, verified="2026-12-09")
        data = get_json(self.public, "results.json", None)
        self.assertEqual((data["sets"][0]["id"], data["systems"][0]["verified"]), ("Demo-open v0", "2026-12-09"))
        with self.assertRaises(ValueError):
            publish_pr.publish(self.public, raw, path, digest, ours=True, verified="9 Dec")

    def test_run_by_heocr_marks_another_reader(self):
        raw, path, digest = self.result(name="Other reader")
        publish_pr.publish(self.public, raw, path, digest, run_by_heocr=True)
        (row,) = get_json(self.public, "results.json", None)["systems"]
        self.assertEqual(row["run_by"], "heocr")
        self.assertNotIn("ours", row)

    def test_refusals(self):
        raw, path, digest = self.result()
        with self.assertRaisesRegex(Refused, "eval approved"):
            publish_pr.publish(self.public, raw, path, "0" * 64)
        with self.assertRaisesRegex(Refused, "not both"):
            publish_pr.publish(self.public, raw, path, digest, ours=True, run_by_heocr=True)
        with patch.object(config, "PUBLICATION_APPROVED", False), self.assertRaisesRegex(Refused, "closed"):
            publish_pr.publish(self.public, raw, path, digest)
        with patch.object(config, "PUBLICATION_APPROVED", False):
            dry = LocalStore(self.enterContext(tempfile.TemporaryDirectory()))
            self.assertEqual(publish_pr.publish(dry, raw, path, digest, dry_run=True)[1], True)
            self.assertIsNotNone(get_json(dry, "results.json", None))
        self.assertIsNone(get_json(self.public, "results.json", None))
        publish_pr.publish(self.public, raw, path, digest, ours=True)
        with self.assertRaisesRegex(Refused, "another ours"):
            publish_pr.publish(self.public, raw, path, digest)
        corrected, same_path, corrected_digest = self.result(edits=6)
        self.assertEqual(path, same_path)
        with self.assertRaisesRegex(Refused, "take it down"):
            publish_pr.publish(self.public, corrected, path, corrected_digest, ours=True)
        self.assertEqual(get_json(self.public, "results.json", None)["systems"][0]["scores"], {"demo-open": 17.5})

    def test_reads_only_merged_files(self):
        raw, path, _ = self.result()
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))

        def git(*args):
            return subprocess.check_output(("git", *args), cwd=root).decode().strip()

        git("init", "-q")
        git("config", "user.name", "Example")
        git("config", "user.email", "example@example.invalid")
        (root / path).parent.mkdir(parents=True)
        (root / path).write_bytes(raw)
        git("add", path)
        git("commit", "-qm", "Merged result")
        self.assertEqual(publish_pr.merged_bytes(path, "HEAD", root), raw)
        (root / path).write_bytes(b"{}")
        self.assertEqual(publish_pr.merged_bytes(path, "HEAD", root), raw)
        with self.assertRaisesRegex(Refused, "merge the PR first"):
            publish_pr.merged_bytes("submissions/demo-open/missing.json", "HEAD", root)
        for bad in ("README.md", "submissions/../approve.py"):
            with self.subTest(bad=bad), self.assertRaisesRegex(Refused, "under submissions"):
                publish_pr.merged_bytes(bad, "HEAD", root)

    def test_refuses_a_merge_that_changed_other_files(self):
        raw, path, _ = self.result()
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))

        def git(*args):
            return subprocess.check_output(("git", *args), cwd=root).decode().strip()

        git("init", "-q")
        git("config", "user.name", "Example")
        git("config", "user.email", "example@example.invalid")
        (root / path).parent.mkdir(parents=True)
        (root / path).write_bytes(raw)
        (root / ".github").mkdir()
        (root / ".github" / "check.yml").write_text("on: push\n")
        git("add", path, ".github/check.yml")
        git("commit", "-qm", "Result plus a workflow edit")
        with self.assertRaisesRegex(Refused, "not a results-only PR"):
            publish_pr.merged_bytes(path, "HEAD", root)


class MergeGuardTests(unittest.TestCase):
    def test_refuses_before_touching_git_or_gh(self):
        from openlb import merge_pr
        base = {"state": "OPEN", "baseRefName": "main", "headRefOid": "d" * 40}
        with patch.object(merge_pr, "run", side_effect=AssertionError("no git or gh call expected")):
            for files, message in (
                ([{"path": "submissions/demo-open/x-1.json"}, {"path": ".github/workflows/open-result-pr.yml"}],
                 "exactly one file"),
                ([{"path": ".github/workflows/open-result-pr.yml"}], "exactly one file"),
                ([], "exactly one file"),
            ):
                with self.subTest(files=files), self.assertRaisesRegex(Refused, message):
                    merge_pr.verdict(7, {**base, "files": files})
            with self.assertRaisesRegex(Refused, "open PR against main"):
                merge_pr.verdict(7, {**base, "state": "MERGED", "files": []})


if __name__ == "__main__":
    unittest.main()
