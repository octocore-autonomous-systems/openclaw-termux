"""The patcher against a real OpenClaw release from the npm registry (opt-in, needs network).

Set ``OPENCLAW_TERMUX_RELEASE=<version>`` to run. The release's patch view (``package.json``,
``dist/``, its pinned ``@openclaw/fs-safe`` and, when the release uses it, its pinned ``sqlite-vec``)
is assembled from ``npm pack`` tarballs into ``OPENCLAW_TERMUX_RELEASE_CACHE`` (default
``~/.cache/openclaw-termux-tests``). Only ``--check`` runs: applying the patches builds Android-only
native addons.
"""

import contextlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from openclaw_termux.patcher import CHECK_NEEDED, PATCH_TYPES, PATCHER_ERROR, run_patcher

RELEASE = os.environ.get("OPENCLAW_TERMUX_RELEASE")
# The patch types each checked release needs. Types a release already fixes report "upstream", and
# types whose code a release does not ship are not reported. An unlisted release must need at least
# one known type.
EXPECTED_NEEDED = {
    "2026.10.4": {"service", "dashboard", "fs-safe", "native", "loader", "proc", "migrate", "birth", "owner",
                  "ancestor", "lifecycle", "archive"},
    # proc, birth and owner are fixed upstream; 2026.12.15 ships no readTables() virtual-table copy.
    "2026.12.15": {"service", "dashboard", "fs-safe", "native", "loader", "migrate", "ancestor", "lifecycle",
                   "backup", "pidns", "preserve", "archive", "vecload", "vecnative"},
}
# (file name part, anchor, replacement, expected error): the first anchor the release ships is used.
MISSING_ANCHORS = (
    ("sqlite-worker-identity", 'useDatabaseBirthtime = process.platform !== "linux";', "useDatabaseBirthtime = true;",
     "useDatabaseBirthtime anchor not found"),
    ("", "async function moveMigrationArtifact(", "async function moveArtifact(", "moveMigrationArtifact anchor not found"),
)
CACHE = Path(os.environ.get("OPENCLAW_TERMUX_RELEASE_CACHE", Path.home() / ".cache" / "openclaw-termux-tests"))


def _extract(tgz: Path, dest: Path, members=None) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tgz) as tar:
        chosen = []
        for m in tar.getmembers():
            if not m.name.startswith("package/"):
                continue
            rel = m.name[len("package/"):]
            if members and not any(rel == p or rel.startswith(p + "/") for p in members):
                continue
            m.name = rel
            chosen.append(m)
        tar.extractall(dest, members=chosen, filter="data")


def release_view(version: str) -> Path:
    """Return ``<cache>/<version>/openclaw``, building it with npm pack on first use."""
    root = CACHE / version
    view = root / "openclaw"
    if (view / ".complete-v3").exists():
        return view
    shutil.rmtree(root, ignore_errors=True)
    downloads = root / "downloads"
    downloads.mkdir(parents=True)

    def pack(spec):
        out = subprocess.run(["npm", "pack", spec, "--pack-destination", str(downloads), "--silent"],
                             capture_output=True, text=True, check=True)
        return downloads / out.stdout.strip().splitlines()[-1]

    _extract(pack(f"openclaw@{version}"), view, members=("package.json", "dist"))
    fs_safe = json.loads((view / "package.json").read_text())["dependencies"]["@openclaw/fs-safe"]
    _extract(pack(f"@openclaw/fs-safe@{fs_safe}"), view / "node_modules" / "@openclaw" / "fs-safe")
    manifest = json.loads((view / "package.json").read_text())
    deps = {**manifest.get("optionalDependencies", {}), **manifest.get("dependencies", {})}
    if "sqlite-vec" in deps:
        _extract(pack(f"sqlite-vec@{deps['sqlite-vec']}"), view / "node_modules" / "sqlite-vec")
        # The patcher replaces this package's library with an Android build.
        _extract(pack(f"sqlite-vec-linux-arm64@{deps['sqlite-vec']}"), view / "node_modules" / "sqlite-vec-linux-arm64")
    shutil.rmtree(downloads)
    (view / ".complete-v3").touch()
    return view


@unittest.skipUnless(RELEASE, "set OPENCLAW_TERMUX_RELEASE=<version> to check a real release")
class RealReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.view = release_view(RELEASE)

    def test_the_release_needs_its_expected_patch_types(self):
        report = run_patcher(self.view / "dist")
        self.assertEqual(report.returncode, CHECK_NEEDED, report.stdout + report.stderr)
        self.assertTrue(set(report.needed) <= set(PATCH_TYPES), report.needed)
        expected = EXPECTED_NEEDED.get(RELEASE)
        if expected is None:
            self.assertTrue(report.needed, report.stdout)
        else:
            self.assertEqual(report.needed, sorted(expected))

    def test_a_missing_anchor_in_the_release_fails_closed(self):
        for name_part, old, new, error in MISSING_ANCHORS:
            if self._ships(name_part, old):
                break
        else:
            self.fail("the release ships none of the known missing-anchor test anchors")
        with self._edited(name_part, old, new, every=True):
            report = run_patcher(self.view / "dist")
        self.assertEqual(report.returncode, PATCHER_ERROR, report.stdout)
        self.assertIn(error, report.error)

    def test_a_duplicated_anchor_in_the_release_fails_closed(self):
        readable = "if (!options.noOpen) {"
        if self._ships("dashboard-", readable):
            anchor, separator, error = readable, "}\n", "must occur exactly once"
        else:
            anchor = self._first_match("dashboard-", r"if\(![\w$]+\.noOpen\)\{")
            separator, error = "}", "must occur once in dashboardCommand"
        with self._edited("dashboard-", anchor, anchor + separator + anchor):
            report = run_patcher(self.view / "dist")
        self.assertEqual(report.returncode, PATCHER_ERROR, report.stdout)
        self.assertIn(error, report.error)

    def _first_match(self, name_part, pattern):
        for path in sorted((self.view / "dist").rglob("*")):
            if path.is_file() and path.suffix in (".js", ".mjs") and name_part in path.name:
                m = re.search(pattern, path.read_text(encoding="utf-8", errors="surrogateescape"))
                if m:
                    return m.group(0)
        raise AssertionError(f"no {pattern!r} in the release's {name_part}* files")

    def _ships(self, name_part, anchor):
        return any(name_part in path.name and anchor in path.read_text(encoding="utf-8", errors="surrogateescape")
                   for path in (self.view / "dist").rglob("*") if path.is_file() and path.suffix in (".js", ".mjs"))

    @contextlib.contextmanager
    def _edited(self, name_part, old, new, every=False):
        """Temporarily replace ``old`` with ``new`` in the release's dist files.

        ``every=True`` edits every file containing ``old``; otherwise only the first occurrence in
        files whose name contains ``name_part``.
        """
        saved = {}
        try:
            for path in sorted((self.view / "dist").rglob("*")):
                if not path.is_file() or path.suffix not in (".js", ".mjs"):
                    continue
                if not every and name_part not in path.name:
                    continue
                text = path.read_text(encoding="utf-8", errors="surrogateescape")
                if old in text:
                    saved[path] = text
                    path.write_text(text.replace(old, new, -1 if every else 1),
                                    encoding="utf-8", errors="surrogateescape")
            if not saved:
                raise AssertionError(f"anchor {old!r} not found in the release")
            yield
        finally:
            for path, text in saved.items():
                path.write_text(text, encoding="utf-8", errors="surrogateescape")


if __name__ == "__main__":
    unittest.main()
