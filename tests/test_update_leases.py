"""``openclaw-update --release-dead-leases``: only leases whose owner is provably gone are released."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "update" / "openclaw-update"
NOW_MS = int(time.time() * 1000)
LONG_AGO_MS = 1_600_000_000_000  # 2020: before any boot of the test machine


def start_time(pid):
    return int(Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19])


def dead_pid():
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


class ReleaseDeadLeasesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.db = self.home / ".openclaw" / "state" / "openclaw.sqlite"
        self.log = self.home / "released"

    def make_db(self, agent=(), state=()):
        self.db.parent.mkdir(parents=True)
        db = sqlite3.connect(self.db)
        db.execute("CREATE TABLE agent_database_leases (lease_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, "
                   "path TEXT NOT NULL, owner_pid INTEGER NOT NULL, owner_start_time INTEGER, "
                   "opened_at INTEGER NOT NULL, provenance TEXT) STRICT")
        db.execute("CREATE TABLE state_leases (scope TEXT NOT NULL, lease_key TEXT NOT NULL, owner TEXT NOT NULL, "
                   "expires_at INTEGER, heartbeat_at INTEGER, payload_json TEXT, created_at INTEGER NOT NULL, "
                   "updated_at INTEGER NOT NULL, PRIMARY KEY (scope, lease_key))")
        for name, pid, started, opened in agent:
            db.execute("INSERT INTO agent_database_leases VALUES (?, ?, '/x', ?, ?, ?, NULL)",
                       (f"lease-{name}", name, pid, started, opened))
        for key, payload in state:
            db.execute("INSERT INTO state_leases VALUES ('gateway-owner', ?, 'o', NULL, NULL, ?, ?, ?)",
                       (key, payload, NOW_MS, NOW_MS))
        db.commit()
        db.close()

    def run_script(self, *args):
        env = {**os.environ, "HOME": str(self.home), "OPENCLAW_UPDATE_LEASE_LOG_DIR": str(self.log)}
        return subprocess.run(["bash", str(SCRIPT), "--release-dead-leases", *args], env=env,
                              capture_output=True, text=True, timeout=60)

    def remaining(self):
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        return ({r[0] for r in db.execute("SELECT agent_id FROM agent_database_leases")},
                {r[0] for r in db.execute("SELECT lease_key FROM state_leases")})

    def live_child(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        return child.pid

    def test_releases_dead_owners_and_keeps_live_ones(self):
        dead, live = dead_pid(), self.live_child()
        self.make_db(agent=[("dead", dead, 5, NOW_MS), ("live", live, start_time(live), NOW_MS)],
                     state=[("dead", json.dumps({"owner": {"pid": dead, "startedAt": 5}})),
                            ("live", json.dumps({"owner": {"pid": live, "startedAt": start_time(live)}}))])
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remaining(), ({"live"}, {"live"}))
        self.assertIn("2 dead-owner lease(s) released, 2 kept", result.stdout)
        (record,) = self.log.iterdir()
        self.assertEqual(record.stat().st_mode & 0o777, 0o600)
        released = json.loads(record.read_text())["released"]
        self.assertEqual([r["table"] for r in released], ["agent_database_leases", "state_leases"])
        self.assertEqual(released[0]["row"]["lease_id"], "lease-dead")

    def test_releases_a_reused_pid(self):
        live = self.live_child()
        self.make_db(agent=[("reused", live, start_time(live) - 1, NOW_MS)])
        self.assertIn("PID was reused", self.run_script().stdout)
        self.assertEqual(self.remaining()[0], set())

    def test_keeps_a_live_owner_without_a_start_time_even_if_the_lease_looks_old(self):
        self.make_db(agent=[("unknown", self.live_child(), None, LONG_AGO_MS)])
        self.assertIn("owner may be running", self.run_script().stdout)
        self.assertEqual(self.remaining()[0], {"unknown"})

    @unittest.skipIf(os.geteuid() == 0, "needs a process this user cannot signal")
    def test_another_users_pid_counts_as_dead_only_if_the_lease_predates_the_boot(self):
        self.make_db(agent=[("old", 1, 5, LONG_AGO_MS), ("new", 1, 5, NOW_MS)])
        result = self.run_script()
        self.assertEqual(self.remaining()[0], {"new"}, result.stdout)

    def test_leaves_leases_without_a_process_owner_alone(self):
        self.make_db(state=[("none", None), ("text", "not json"), ("list", "[]"), ("other", "{}"), ("zero", '{"owner": {"pid": 0}}')])
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remaining()[1], {"none", "text", "list", "other", "zero"})

    def test_dry_run_changes_nothing(self):
        self.make_db(agent=[("dead", dead_pid(), 5, NOW_MS)])
        self.assertIn("would release", self.run_script("--dry-run").stdout)
        self.assertEqual(self.remaining()[0], {"dead"})
        self.assertFalse(self.log.exists())

    def test_missing_database_or_tables_is_not_an_error(self):
        self.assertEqual(self.run_script().returncode, 0)
        self.db.parent.mkdir(parents=True)
        sqlite3.connect(self.db).close()
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("0 dead-owner lease(s) released, 0 kept", result.stdout)

    def test_the_update_releases_leases_between_the_stop_and_doctor(self):
        text = SCRIPT.read_text(encoding="utf-8")
        stop = text.index('sv -w 120 down "$SERVICE_DIR"')
        release = text.index('"$LEASE_LOG_DIR" 0\n')
        doctor = text.index('"$OPENCLAW" doctor --fix --non-interactive')
        self.assertTrue(stop < release < doctor)


if __name__ == "__main__":
    unittest.main()
