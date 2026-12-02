"""Daily live check of the published styles, with a notification when a verdict changes.

A run in which a verdict changes exits with status 1, so a systemd OnFailure= handler hears
about it as well as the notify_command; a run with no change exits 0.

Reads `[daily]` from the check's config file:

    export_command = ["ssh", "windows", "python", "-"]   # gets firefox_state.py on stdin
    notify_command = ["python3", "/path/to/send.py"]      # optional; subject as last argument, body on stdin
    check_command = ["/path/to/remote-check.sh"]          # optional; see below
    check_command_sites = ["deepseek"]

The sites in check_command_sites are checked elsewhere: on the machine where Firefox is signed in,
some sites' bot checks let the check through where this machine is challenged. The command gets
those sites as its arguments and prints the report of
`check.py --source published --firefox-profile --json - SITES` run there. The other sites are
checked here as before, so they keep their check when that machine is off.

The storage state stays in memory for the run and is never written to disk. The report goes to
~/.local/state/maxwidth/last.json; failure screenshots go beside it under runs/.
"""

import json
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path

import check

STATE_DIR = Path.home() / ".local/state/maxwidth"


def export_state(command: list[str]) -> dict:
    script = (check.ROOT / "firefox_state.py").read_bytes()
    result = subprocess.run(command, input=script, capture_output=True, timeout=120)
    if result.returncode:
        raise RuntimeError(f"export command exited {result.returncode}")
    return json.loads(result.stdout.replace(b"\0", b""))


def failed(sites: list[str], error: Exception) -> dict:
    return {s: {"verdict": check.BLOCKED, "viewports": [], "problems": [f"check failed: {type(error).__name__}: {error}"]}
            for s in sites}


def run_elsewhere(command: list[str]) -> dict:
    # check.py exits 1 or 2 for BROKEN or BLOCKED verdicts; only missing output is a failure.
    result = subprocess.run(command, capture_output=True, timeout=1800)
    lines = result.stdout.replace(b"\0", b"").decode(errors="replace").strip().splitlines()
    if not lines:
        error = result.stderr.replace(b"\0", b"").decode(errors="replace").strip().splitlines()[-3:]
        raise RuntimeError(f"check command exited {result.returncode} with no report" + (f": {' / '.join(error)}" if error else ""))
    return json.loads(lines[-1])


def changes(previous: dict | None, report: dict) -> list[str]:
    old = (previous or {}).get("sites", {})
    return [f"{name}: {old.get(name, {}).get('verdict', 'none')} -> {result['verdict']}"
            for name, result in report["sites"].items()
            if result["verdict"] != old.get(name, {}).get("verdict")
            and (previous or result["verdict"] == check.BROKEN)]


def check_sites(daily: dict, conversations: dict, artifacts: Path) -> dict:
    """Check every site, those in check_command_sites through check_command and the rest here."""
    elsewhere = [s for s in daily.get("check_command_sites", []) if s in check.SITES] if "check_command" in daily else []
    here = [s for s in check.SITES if s not in elsewhere]
    report = {"time": datetime.now().astimezone().isoformat(timespec="seconds"), "source": "published", "sites": {}}
    places = []
    if here:
        try:
            state = export_state(daily["export_command"])
            report["sites"].update(check.run(here, conversations, state, "published", artifacts=artifacts)["sites"])
        except Exception as e:
            report["sites"].update(failed(here, e))
        if artifacts.exists():
            places.append(str(artifacts))
    if elsewhere:
        try:
            remote = run_elsewhere([*daily["check_command"], *elsewhere])
            report["sites"].update(remote["sites"])
            if remote.get("artifacts"):
                places.append(remote["artifacts"])
        except Exception as e:
            report["sites"].update(failed(elsewhere, e))
    report["sites"] = {s: report["sites"][s] for s in check.SITES if s in report["sites"]}
    report["artifacts"] = ", ".join(places) or None
    return report


def main() -> int:
    config = tomllib.loads(check.CONFIG.read_text())
    daily = config.get("daily", {})
    artifacts = check.ARTIFACTS / datetime.now().strftime("%Y%m%dT%H%M%S")
    report = check_sites(daily, config.get("conversations", {}), artifacts)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    last = STATE_DIR / "last.json"
    previous = json.loads(last.read_text()) if last.exists() else None
    last.write_text(json.dumps(report, indent=1))
    body = check.summary(report) + (f"\n\nArtifacts: {report['artifacts']}" if report["artifacts"] else "")
    print(body)
    changed = changes(previous, report)
    if changed and daily.get("notify_command"):
        subject = "maxwidth: " + "; ".join(changed)
        subprocess.run([*daily["notify_command"], subject], input=body.encode(), check=True, timeout=120)
    # A changed verdict also fails the unit, for an OnFailure= handler; the report above is its output.
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
