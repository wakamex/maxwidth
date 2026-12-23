import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import daily  # noqa: E402


def report(day=1, **verdicts):
    return {"time": f"2026-12-{day:02d}T10:00:00-05:00", "sites": {k: {"verdict": v} for k, v in verdicts.items()}}


def saved(previous, report):
    return report | {"seen": daily.seen(previous, report)}


class AlertsTest(unittest.TestCase):
    def test_first_run_reports_broken_and_signed_out(self):
        self.assertEqual(daily.alerts(None, report(a="PASS", b="BLOCKED")), [])
        self.assertEqual(daily.alerts(None, report(a="BROKEN", b="SIGNED_OUT")),
                         ["a: none -> BROKEN", "b: none -> SIGNED_OUT"])

    def test_only_a_turn_to_broken_or_signed_out_alerts(self):
        old = report(a="PASS", b="PASS", c="BROKEN", d="SIGNED_OUT")
        self.assertEqual(daily.alerts(old, report(2, a="BROKEN", b="SIGNED_OUT", c="PASS", d="PASS")),
                         ["a: PASS -> BROKEN", "b: PASS -> SIGNED_OUT"])

    def test_blocked_runs_compare_with_the_last_real_verdict(self):
        runs = [report(1, a="PASS", b="SIGNED_OUT"), report(2, a="BLOCKED", b="BLOCKED"),
                report(3, a="PASS", b="SIGNED_OUT"), report(4, a="BLOCKED", b="BLOCKED"), report(5, a="BROKEN", b="PASS")]
        previous, sent = None, []
        for r in runs:
            sent.append(daily.alerts(previous, r))
            previous = saved(previous, r)
        self.assertEqual(sent, [["b: none -> SIGNED_OUT"], [], [], [], ["a: PASS -> BROKEN"]])

    def test_a_week_of_blocked_runs_alerts_once(self):
        previous, sent = saved(None, report(1, a="PASS")), []
        for day in range(2, 11):
            r = report(day, a="BLOCKED")
            sent += daily.alerts(previous, r)
            previous = saved(previous, r)
        self.assertEqual(sent, ["a: BLOCKED since its last check on 2026-12-01"])

    def test_a_report_saved_before_seen_existed(self):
        self.assertEqual(daily.alerts(report(1, a="SIGNED_OUT", b="BLOCKED"), report(2, a="SIGNED_OUT", b="PASS")), [])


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
