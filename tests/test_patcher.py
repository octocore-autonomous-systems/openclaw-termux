"""The vendored patcher: integrity, and its real behaviour against the fake package."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from openclaw_termux import patcher
from openclaw_termux.patcher import CHECK_APPLIED, CHECK_NEEDED, PATCHER_ERROR, run_patcher, sha256_file
from tests import REPO
from tests.fakeprefix import JS_PATCH_TYPES, TESTS, FakePrefix, patcher_constants


def tree_hashes(root: Path) -> dict:
    return {p.relative_to(root): sha256_file(p) for p in sorted(root.rglob("*")) if p.is_file()}


class PatcherIntegrityTest(unittest.TestCase):
    def test_vendored_patcher_matches_recorded_hash(self):
        self.assertEqual(sha256_file(patcher.patcher_path()), patcher.PATCHER_SHA256)

    def test_readme_records_the_same_hash(self):
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        self.assertIn(patcher.PATCHER_SHA256, readme)

    def test_verify_refuses_a_modified_patcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "openclaw-patch-android"
            copy.write_bytes(patcher.patcher_path().read_bytes() + b"\n# tampered\n")
            with self.assertRaises(patcher.PatcherIntegrityError):
                patcher.verify_patcher(copy)


class PatcherBehaviourTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fp = FakePrefix(self._tmp.name, gateway_up=False)
        self.backups = Path(self._tmp.name) / "backups"

    def tearDown(self):
        self._tmp.cleanup()

    def check(self):
        return run_patcher(self.fp.dist, env=self.fp.env())

    def test_fresh_package_needs_every_js_patch(self):
        report = self.check()
        self.assertEqual(report.returncode, CHECK_NEEDED, report.stderr)
        self.assertEqual(report.needed, sorted(JS_PATCH_TYPES))
        self.assertIn("Patch status: needed:", report.stdout)

    def test_apply_then_check_reports_applied(self):
        applied = run_patcher(self.fp.dist, check=False, backup_dir=self.backups, env=self.fp.env())
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertIn("Patched OK.", applied.stdout)
        report = self.check()
        self.assertEqual(report.returncode, CHECK_APPLIED, report.stdout + report.stderr)
        self.assertEqual(report.needed, [])
        self.assertTrue(any(self.backups.iterdir()), "pristine originals were not backed up")

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_patched_modules_still_parse(self):
        applied = run_patcher(self.fp.dist, check=False, backup_dir=self.backups, env=self.fp.env())
        self.assertEqual(applied.returncode, 0, applied.stderr)
        roots = (self.fp.dist, self.fp.package_dir / "node_modules")
        modules = sorted(p for root in roots for p in root.rglob("*") if p.suffix in (".js", ".mjs", ".cjs"))
        self.assertTrue(modules)
        for module in modules:
            with self.subTest(module=module.relative_to(self.fp.package_dir)):
                check = subprocess.run(["node", "--check", str(module)], capture_output=True, text=True)
                self.assertEqual(check.returncode, 0, check.stderr)

    def test_second_apply_changes_nothing(self):
        run_patcher(self.fp.dist, check=False, backup_dir=self.backups, env=self.fp.env())
        before = tree_hashes(self.fp.package_dir)
        again = run_patcher(self.fp.dist, check=False, backup_dir=self.backups, env=self.fp.env())
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("already applied", again.stdout)
        self.assertEqual(tree_hashes(self.fp.package_dir), before)

    def test_missing_native_addon_is_reported_needed(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fp = FakePrefix(tmp.name, gateway_up=False, native_applied=False)
        report = run_patcher(fp.dist, env=fp.env())
        self.assertEqual(report.returncode, CHECK_NEEDED, report.stderr)
        self.assertIn("native", report.needed)

    def test_missing_anchor_fails_closed_without_writing(self):
        target = self.fp.dist / "sqlite-identity.mjs"
        target.write_text(target.read_text().replace("useDatabaseBirthtime", "useBirthtime"))
        before = tree_hashes(self.fp.package_dir)
        for check in (True, False):
            report = run_patcher(self.fp.dist, check=check, backup_dir=self.backups, env=self.fp.env())
            self.assertEqual(report.returncode, PATCHER_ERROR, report.stdout)
            self.assertIn("useDatabaseBirthtime anchor not found", report.error)
        self.assertEqual(tree_hashes(self.fp.package_dir), before)
        self.assertFalse(self.backups.exists())

    def test_duplicate_anchor_fails_closed_without_writing(self):
        target = self.fp.dist / "dashboard.mjs"
        text = target.read_text()
        target.write_text(re.sub(r"(\tif \(!options\.noOpen\) \{)", r"\1\n\t}\n\1", text, count=1))
        before = tree_hashes(self.fp.package_dir)
        report = run_patcher(self.fp.dist, check=False, backup_dir=self.backups, env=self.fp.env())
        self.assertEqual(report.returncode, PATCHER_ERROR, report.stdout)
        self.assertIn("must occur exactly once", report.error)
        self.assertEqual(tree_hashes(self.fp.package_dir), before)


class LifecycleFormsTest(unittest.TestCase):
    """The gateway restart owner check in each minified form OpenClaw has shipped."""

    FORMS = TESTS / "fixtures" / "lifecycle"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fp = FakePrefix(self._tmp.name, gateway_up=False)
        self.backups = Path(self._tmp.name) / "backups"
        self.target = self.fp.dist / "gateway-lifecycle.mjs"

    def tearDown(self):
        self._tmp.cleanup()

    def lifecycle_state(self, report):
        return [e.state for e in report.entries if e.name == "lifecycle"]

    def test_each_minified_form_is_patched_for_runit(self):
        marker = patcher_constants(["LIFE_ID"])["LIFE_ID"]
        for form in ("2026.11", "2026.12"):
            with self.subTest(form=form):
                self.target.write_text((self.FORMS / f"gateway-lifecycle-{form}.min.mjs").read_text())
                before = run_patcher(self.fp.dist, env=self.fp.env())
                self.assertEqual(self.lifecycle_state(before), ["needed"], before.stdout + before.stderr)
                applied = run_patcher(self.fp.dist, check=False, backup_dir=self.backups, env=self.fp.env())
                self.assertEqual(applied.returncode, 0, applied.stderr)
                text = self.target.read_text()
                self.assertIn('||process.platform==="android"&&await r.isLoaded({env:process.env})'
                              f".catch(()=>false))return null;/* {marker} */", text)
                self.assertIn('process.platform===`win32`||process.platform==="android"?', text)
                after = run_patcher(self.fp.dist, env=self.fp.env())
                self.assertEqual(after.returncode, CHECK_APPLIED, after.stdout + after.stderr)
                self.assertEqual(self.lifecycle_state(after), ["applied"])
                if shutil.which("node"):
                    check = subprocess.run(["node", "--check", str(self.target)], capture_output=True, text=True)
                    self.assertEqual(check.returncode, 0, check.stderr)

    def test_an_unknown_owner_lease_read_fails_closed(self):
        text = (self.FORMS / "gateway-lifecycle-2026.12.min.mjs").read_text()
        self.target.write_text(text.replace("const e=process.env.", "const e=globalThis.process.env.", 1))
        before = tree_hashes(self.fp.package_dir)
        report = run_patcher(self.fp.dist, check=False, backup_dir=self.backups, env=self.fp.env())
        self.assertEqual(report.returncode, PATCHER_ERROR, report.stdout)
        self.assertIn("expected one gateway restart owner check, found 0", report.error)
        self.assertEqual(tree_hashes(self.fp.package_dir), before)


class ArchivePublicationTest(unittest.TestCase):
    """Transcript archives are published without link(2) on Android, and never over an existing file."""

    # Runs the module with link(2) refused as on Android. argv: module, folder, platform, what appears
    # at the target while the link is attempted ("", "same" or "other").
    DRIVER = """
import fs from "node:fs"; import path from "node:path"; import { pathToFileURL } from "node:url";
const [mod, dir, platform, race] = process.argv.slice(2);
Object.defineProperty(process, "platform", { value: platform });
const m = await import(pathToFileURL(mod).href);
const bytes = Buffer.from("transcript"), archiveName = "a.jsonl.zst";
fs.linkSync = (from, to) => {
  if (race) fs.writeFileSync(to, race === "same" ? bytes : "other");
  throw Object.assign(new Error("EACCES: permission denied, link"), { code: "EACCES" });
};
let error = null;
try { m.publishEncodedSessionTranscriptArchive({ archiveDirectory: dir, archiveName, bytes, sha256: m.hashSessionArchiveBytes(bytes) }); }
catch (e) { error = e.message; }
const files = Object.fromEntries(fs.readdirSync(dir).map((f) => [f, fs.readFileSync(path.join(dir, f), "utf8")]));
console.log(JSON.stringify({ error, files }));
"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fp = FakePrefix(self._tmp.name, gateway_up=False)
        self.target = self.fp.dist / "session-archive-artifact.mjs"

    def patch(self):
        return run_patcher(self.fp.dist, check=False, backup_dir=Path(self._tmp.name) / "backups", env=self.fp.env())

    def publish(self, platform="android", race=""):
        driver = Path(self._tmp.name) / "driver.mjs"
        driver.write_text(self.DRIVER)
        folder = Path(tempfile.mkdtemp(dir=self._tmp.name))
        result = subprocess.run(["node", str(driver), str(self.target), str(folder), platform, race],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_publication_before_and_after_the_patch(self):
        self.assertIn("EACCES", self.publish()["error"])
        self.assertEqual(self.patch().returncode, 0)
        self.assertEqual(self.publish(), {"error": None, "files": {"a.jsonl.zst": "transcript"}})
        self.assertIn("EACCES", self.publish(platform="linux")["error"])

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_an_archive_that_appears_meanwhile_is_not_replaced(self):
        self.assertEqual(self.patch().returncode, 0)
        self.assertEqual(self.publish(race="same"), {"error": None, "files": {"a.jsonl.zst": "transcript"}})
        other = self.publish(race="other")
        self.assertIn("verification failed", other["error"])
        self.assertEqual(other["files"], {"a.jsonl.zst": "other"})

    def test_an_unknown_form_fails_closed_and_a_link_free_form_is_upstream(self):
        text = self.target.read_text()
        self.target.write_text(text.replace("fs.linkSync(r,n)", "fs.linkSync(r,n,0)"))
        before = tree_hashes(self.fp.package_dir)
        report = self.patch()
        self.assertEqual(report.returncode, PATCHER_ERROR, report.stdout)
        self.assertIn("transcript archive link anchor must occur exactly once", report.error)
        self.assertEqual(tree_hashes(self.fp.package_dir), before)
        self.target.write_text(text.replace("fs.linkSync(r,n)", "fs.renameSync(r,n)"))
        report = run_patcher(self.fp.dist, env=self.fp.env())
        self.assertEqual([e.state for e in report.entries if e.name == "archive"], ["upstream"])


if __name__ == "__main__":
    unittest.main()
