"""Native migration of tests/spec/health-goals/runtime-measure-execution.bats."""

import os
import re
import subprocess

import pytest

CAPACITY_FIXTURE = """{"status": "success", "data": {"resultType": "vector", "result": [
  {"metric": {"namespace": "workspace", "persistentvolumeclaim": "a"}, "value": [0, "0.05"]},
  {"metric": {"namespace": "workspace", "persistentvolumeclaim": "b"}, "value": [0, "0.90"]}
]}}
"""


@pytest.fixture(autouse=True)
def _cwd(repo_root, monkeypatch):
    monkeypatch.chdir(repo_root)


def _merged(args, repo_root, extra_env=None):
    """Mirrors bats run and the 2>&1 measure helper: stdout and stderr in one stream."""
    env = dict(os.environ)
    env.update(extra_env or {})
    proc = subprocess.run(
        args,
        cwd=str(repo_root),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=120,
    )
    return proc.returncode, proc.stdout


def _measure(repo_root, mode, **env_vars):
    """Python form of measure(): runs runtime_measure <mode> in a bash subshell."""
    env = {"FAST": "0", **env_vars}
    _, out = _merged(
        ["bash", "-c", '. scripts/lib/health-goals-measure.sh && runtime_measure "$1"', "_", mode],
        repo_root,
        env,
    )
    return out.rstrip("\n")


def test_runtime_measure_reicht_die_fixture_wirklich_durch_der_wert_folgt_der_datei_t900380(
    repo_root, tmp_path
):
    fixture = tmp_path / "capacity.json"
    fixture.write_text(CAPACITY_FIXTURE, encoding="utf-8")
    out = _measure(repo_root, "capacity", HG_CAPACITY_INPUT=str(fixture))
    assert out == "1", f"runtime_measure capacity lieferte '{out}', erwartet 1"


def test_runtime_measure_cron_status_ignoriert_suspendierte_jobs(repo_root, tmp_path):
    fixture = tmp_path / "cron.json"
    fixture.write_text(
        (repo_root / "tests" / "fixtures" / "health-goals" / "runtime" / "cron-suspended.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    out = _measure(repo_root, "cron-status", HG_CRON_STATUS_INPUT=str(fixture))
    # Fixture: k1-embed absichtlich suspendiert (trotz ls > lss) + ein gesunder
    # Job — also 0 Failures, wie cronjob-check.sh (T016657).
    assert out == "0", f"runtime_measure cron-status lieferte '{out}', erwartet 0"


def test_runtime_measure_bleibt_fail_closed_kaputte_fixture_ergibt_nicht_0_t900380(repo_root, tmp_path):
    fixture = tmp_path / "broken.json"
    fixture.write_text("kein json", encoding="utf-8")
    out = _measure(repo_root, "capacity", HG_CAPACITY_INPUT=str(fixture))
    assert out == "-", f"kaputte Fixture lieferte '{out}' statt '-'"


def test_der_checker_meldet_einen_unbrauchbaren_messwert_als_n_a_mit_warnung_nicht_als_verletzung_t900380(
    repo_root, tmp_path
):
    values = tmp_path / "values.txt"
    values.write_text("", encoding="utf-8")
    fixture = tmp_path / "capacity.json"
    fixture.write_text(CAPACITY_FIXTURE, encoding="utf-8")
    _, output = _merged(
        ["bash", str(repo_root / "scripts" / "health-goals-check.sh"), "--only=G-CAP01"],
        repo_root,
        {"HG_VALUES_FILE": str(values), "HG_CAPACITY_INPUT": str(fixture)},
    )

    bash_err = [
        line for line in output.splitlines()
        if re.search(r"unbound variable|invalid indirect expansion", line)
    ]
    assert not bash_err, "Bash-Expansionsfehler im Checker-Output: " + "\n".join(bash_err)

    warn = sum(1 for line in output.splitlines() if "nicht-numerischer Messwert" in line)
    assert warn == 0, f"Checker meldete {warn}x 'nicht-numerischer Messwert' fuer G-CAP01"

    text = values.read_text(encoding="utf-8")
    assert re.search(r"^G-CAP01 [0-9]+ ", text, re.M), (
        "G-CAP01 hat keinen Ganzzahl-Wert in HG_VALUES_FILE geschrieben: " + text
    )
