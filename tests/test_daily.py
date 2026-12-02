import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import daily  # noqa: E402


def report(**verdicts):
    return {"sites": {k: {"verdict": v} for k, v in verdicts.items()}}


class ChangesTest(unittest.TestCase):
    def test_first_run_reports_only_broken(self):
        self.assertEqual(daily.changes(None, report(a="PASS", b="BLOCKED")), [])
        self.assertEqual(daily.changes(None, report(a="BROKEN")), ["a: none -> BROKEN"])

    def test_verdict_changes(self):
        old = report(a="PASS", b="BLOCKED", c="BROKEN")
        self.assertEqual(daily.changes(old, report(a="PASS", b="BLOCKED", c="BROKEN")), [])
        self.assertEqual(daily.changes(old, report(a="BROKEN", b="PASS", c="BROKEN")),
                         ["a: PASS -> BROKEN", "b: BLOCKED -> PASS"])



class RunElsewhereTest(unittest.TestCase):
    def test_reads_the_last_line_as_the_report(self):
        command = [sys.executable, "-c", "print('syncing'); print('{\"sites\": {}}'); raise SystemExit(2)"]
        self.assertEqual(daily.run_elsewhere(command), {"sites": {}})

    def test_no_output_is_a_failure(self):
        with self.assertRaises(RuntimeError):
            daily.run_elsewhere([sys.executable, "-c", "raise SystemExit(1)"])

    def test_a_failure_names_the_error(self):
        with self.assertRaisesRegex(RuntimeError, "Connection timed out"):
            daily.run_elsewhere([sys.executable, "-c", "import sys; sys.exit('ssh: Connection timed out')"])



class CheckSitesTest(unittest.TestCase):
    def run_sites(self, remote):
        local = {"sites": {"chatgpt": {"verdict": "PASS"}, "claude": {"verdict": "BLOCKED"}}}
        config = {"export_command": ["x"], "check_command": ["remote"], "check_command_sites": ["deepseek"]}
        with mock.patch.object(daily, "export_state", return_value={}), \
                mock.patch.object(daily.check, "run", return_value=local) as run, \
                mock.patch.object(daily, "run_elsewhere", side_effect=remote) as elsewhere:
            report = daily.check_sites(config, {}, Path("/nonexistent"))
        return report, run, elsewhere

    def test_listed_sites_run_elsewhere_and_the_rest_here(self):
        report, run, elsewhere = self.run_sites([{"sites": {"deepseek": {"verdict": "PASS"}}}])
        self.assertEqual(run.call_args.args[0], ["chatgpt", "claude"])
        self.assertEqual(elsewhere.call_args.args[0], ["remote", "deepseek"])
        self.assertEqual({s: r["verdict"] for s, r in report["sites"].items()},
                         {"chatgpt": "PASS", "claude": "BLOCKED", "deepseek": "PASS"})

    def test_a_failure_elsewhere_blocks_only_its_sites(self):
        report, _, _ = self.run_sites(RuntimeError("no report"))
        self.assertEqual(report["sites"]["chatgpt"]["verdict"], "PASS")
        self.assertEqual(report["sites"]["deepseek"]["verdict"], "BLOCKED")
        self.assertIn("check failed", report["sites"]["deepseek"]["problems"][0])

if __name__ == "__main__":
    unittest.main()
