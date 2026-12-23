"""Daily live check of the published styles, with a notification when a site needs attention.

A site needs attention when it turns BROKEN or SIGNED_OUT, or when bot checks have kept it
BLOCKED for a week. BLOCKED alone says nothing about the style, so a site's verdict is compared
with its last verdict that was not BLOCKED, and a site that flips between PASS and BLOCKED sends
nothing. A run that sends a notification exits with status 1, so a systemd OnFailure= handler
hears about it as well as the notify_command; any other run exits 0.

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
from datetime import datetime, timedelta
from pathlib import Path

import check

STATE_DIR = Path.home() / ".local/state/maxwidth"
ALERTS = (check.BROKEN, check.SIGNED_OUT)
STALE = timedelta(days=7)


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


def last_seen(previous: dict | None) -> dict:
    """Each site's last verdict other than BLOCKED before this run, with the time of its run."""
    if previous is None:
        return {}
    if "seen" in previous:
        return previous["seen"]
    return {n: {"verdict": r["verdict"], "time": previous["time"]}
            for n, r in previous["sites"].items() if r["verdict"] != check.BLOCKED}


def seen(previous: dict | None, report: dict) -> dict:
    return last_seen(previous) | {n: {"verdict": r["verdict"], "time": report["time"]}
                                  for n, r in report["sites"].items() if r["verdict"] != check.BLOCKED}


def alerts(previous: dict | None, report: dict) -> list[str]:
    """The sites that turned BROKEN or SIGNED_OUT, or whose BLOCKED run just reached a week."""
    before, out = last_seen(previous), []
    for name, result in report["sites"].items():
        verdict, last = result["verdict"], before.get(name)
        if verdict in ALERTS and verdict != (last or {}).get("verdict"):
            out.append(f"{name}: {(last or {}).get('verdict', 'none')} -> {verdict}")
        elif verdict == check.BLOCKED and last:
            since = datetime.fromisoformat(last["time"])
            if datetime.fromisoformat(report["time"]) - since >= STALE > datetime.fromisoformat(previous["time"]) - since:
                out.append(f"{name}: BLOCKED since its last check on {since.date()}")
    return out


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
    report["seen"] = seen(previous, report)
    last.write_text(json.dumps(report, indent=1))
    body = check.summary(report) + (f"\n\nArtifacts: {report['artifacts']}" if report["artifacts"] else "")
    print(body)
    changed = alerts(previous, report)
    if changed and daily.get("notify_command"):
        subject = "maxwidth: " + "; ".join(changed)
        subprocess.run([*daily["notify_command"], subject], input=body.encode(), check=True, timeout=120)
    # A notification also fails the unit, for an OnFailure= handler; the report above is its output.
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
