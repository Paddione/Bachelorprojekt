"""Native migration of tests/spec/health-goals/service-health-goals.bats."""

import json
import os
import re

import pytest

# G-SVC03/04 + G-INF01-04 sind retiriert (Dienste dekommissioniert, Eigner-Entscheid
# 2026-11-05) — siehe test_retired_prod_measurements_sind_entfernt.
NUMBER_OR_DASH = re.compile(r"^[0-9]+$|^-$")


@pytest.fixture
def measure(repo_root):
    return repo_root / "scripts" / "lib" / "runtime-health-measure.py"


def _assert_number_or_dash(output, label):
    assert NUMBER_OR_DASH.match(output), f"{label} gab '{output}' zurueck - erwartet Ganzzahl oder '-'"


def test_retired_prod_measurements_sind_entfernt(run_cmd, measure):
    """G-SVC03/04 + G-INF01-04 sind retiriert (Dienste dekommissioniert):
    ihre Measurements sind keine gueltigen Choices mehr (argparse exit 2)."""
    for measurement in ("svc-nextcloud", "svc-whiteboard", "infra-tcp", "infra-http",
                        "svc-probe", "svc-oidc", "alert-status", "drift", "flux", "scrape", "axe", "lighthouse"):
        result = run_cmd(["python3", str(measure), measurement, "--input", "/dev/null"])
        assert result.returncode != 0, f"{measurement} ist noch eine gueltige Choice"
        assert "invalid choice" in result.output, f"{measurement}: {result.output!r}"


def test_cron_status_existiert_als_measurement_choice_und_liefert_zahl_oder_dash(run_cmd, measure):
    result = run_cmd(["python3", str(measure), "cron-status", "--input", "/dev/null"])
    assert result.returncode == 0, result.output
    _assert_number_or_dash(result.output, "cron-status")


def test_cronjob_check_sh_existiert_und_ist_executable(repo_root):
    script = repo_root / "scripts" / "lib" / "cronjob-check.sh"
    assert script.is_file()
    assert script.stat().st_mode & 0o111


def test_cronjob_check_sh_gibt_ganzzahl_oder_dash_zurueck_fail_closed(run_cmd, repo_root):
    result = run_cmd(["bash", str(repo_root / "scripts" / "lib" / "cronjob-check.sh")])
    assert result.returncode == 0, f"cronjob-check.sh ended mit status {result.returncode}"
    _assert_number_or_dash(result.output, "cronjob-check.sh")


# ── T016657: G-CJ01 bewertet nur tatsaechlich geplante, aktive CronJobs ──────

def _cronjob(name, ls=None, lss=None, suspend=False):
    status = {k: v for k, v in (("lastScheduleTime", ls), ("lastSuccessfulTime", lss)) if v}
    return {"metadata": {"name": name}, "spec": {"suspend": suspend}, "status": status}


def _run_cronjob_check(run_cmd, repo_root, tmp_path, items):
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    (tmp_path / "cj.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    kubectl = bindir / "kubectl"
    kubectl.write_text(f"#!/bin/sh\ncat {tmp_path / 'cj.json'}\n", encoding="utf-8")
    kubectl.chmod(0o755)
    return run_cmd(["bash", str(repo_root / "scripts/lib/cronjob-check.sh")],
                   env={"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}"})


def test_g_cj01_ignoriert_suspendierte_und_nie_geplante_cronjobs_t016657(run_cmd, repo_root, tmp_path):
    items = [
        _cronjob("suspended-failed", "2026-10-14T10:00:00Z", "2026-10-01T10:00:00Z", suspend=True),
        _cronjob("never-scheduled"),
        _cronjob("really-failed", "2026-10-14T10:00:00Z", "2026-10-13T10:00:00Z"),
        _cronjob("never-succeeded", "2026-10-14T10:00:00Z"),
        _cronjob("healthy", "2026-10-14T10:00:00Z", "2026-10-14T10:01:00Z"),
    ]
    result = _run_cronjob_check(run_cmd, repo_root, tmp_path, items)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "2", "nur real fehlgeschlagene geplante Jobs zaehlen"


def test_g_cj01_ohne_bewertbaren_cronjob_ist_nicht_messbar_t016657(run_cmd, repo_root, tmp_path):
    items = [_cronjob("never-scheduled"), _cronjob("paused", suspend=True)]
    result = _run_cronjob_check(run_cmd, repo_root, tmp_path, items)
    assert result.stdout.strip() == "-"
