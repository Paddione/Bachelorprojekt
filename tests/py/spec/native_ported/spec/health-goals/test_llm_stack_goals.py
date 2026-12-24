"""Native migration of tests/spec/health-goals/llm-stack-goals.bats."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

UNSET_VARS = (
    "CI",
    "LLM_PROXY_URL",
    "LLM_MEASURE_LOADOUTS",
    "LLM_MEASURE_BACKENDS_CMD",
    "LLM_MEASURE_MCP_REGISTRY",
    "LLM_MEASURE_UNIT_DIRS",
    "LLM_MEASURE_UNIT_STATE_CMD",
)


class Fixture:
    """Python counterpart of the BATS $FIX directory plus its helper functions."""

    def __init__(self, root, repo_root, run_cmd, monkeypatch):
        self.dir = root
        self.measure = repo_root / "scripts" / "lib" / "llm-stack-measure.sh"
        self.run_cmd = run_cmd
        self.mp = monkeypatch
        self.procs = []
        for var in UNSET_VARS:
            monkeypatch.delenv(var, raising=False)

    def run(self, *args):
        return self.run_cmd(["bash", str(self.measure), *args])

    def free_port(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]

    def serve_dir(self, directory):
        port = self.free_port()
        log = open(self.dir / f"http-{port}.log", "w", encoding="utf-8")
        proc = subprocess.Popen(
            [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1",
             "--directory", str(directory)],
            stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        )
        self.procs.append(proc)
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1).close()
                break
            except Exception:
                time.sleep(0.05)
        return port

    def write_loadouts(self, text):
        path = self.dir / "loadouts.json"
        path.write_text(text, encoding="utf-8")
        self.mp.setenv("LLM_MEASURE_LOADOUTS", str(path))

    def backend_cmd(self, *lines):
        path = self.dir / "backends.txt"
        path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
        self.mp.setenv("LLM_MEASURE_BACKENDS_CMD", f"cat {path}")

    def write_mcp_registry(self, text):
        path = self.dir / "mcp.yaml"
        path.write_text(text, encoding="utf-8")
        self.mp.setenv("LLM_MEASURE_MCP_REGISTRY", str(path))

    def unit_state_cmd(self, state):
        script = self.dir / "unit-state.sh"
        script.write_text(f"#!/usr/bin/env bash\nprintf '%s' '{state}'\n", encoding="utf-8")
        script.chmod(0o755)
        self.mp.setenv("LLM_MEASURE_UNIT_STATE_CMD", f"bash {script}")

    def close(self):
        for proc in self.procs:
            proc.kill()
            proc.wait()


@pytest.fixture
def fx(tmp_path, repo_root, run_cmd, monkeypatch):
    if shutil.which("python3") is None:
        pytest.skip("python3 not installed")
    fixture = Fixture(tmp_path, repo_root, run_cmd, monkeypatch)
    yield fixture
    fixture.close()


def _is_number(output):
    return re.fullmatch(r"[0-9]+", output) is not None


def _unit(name):
    return (
        f"[Unit]\nDescription={name}\n[Service]\nExecStart=/bin/true\n"
        "[Install]\nWantedBy=default.target\n"
    )


# ── G-LLM01 ──────────────────────────────────────────────────────────────────

def test_g_llm01_ohne_loadout_registry_meldet_server_availability_n_a_nicht_0(fx, monkeypatch):
    port = fx.serve_dir(fx.dir)
    (fx.dir / "livez").write_text("ok\n", encoding="utf-8")
    monkeypatch.setenv("LLM_PROXY_URL", f"http://127.0.0.1:{port}")
    fx.write_loadouts(json.dumps(
        {"version": 1, "loadouts": [{"slug": "a", "port": port, "exclusiveGroup": "g"}]}
    ))
    result = fx.run("server-availability")
    assert result.returncode == 0, result.output
    assert _is_number(result.output)

    monkeypatch.setenv("LLM_MEASURE_LOADOUTS", str(fx.dir / "gibt-es-nicht.json"))
    result = fx.run("server-availability")
    assert result.returncode == 0, result.output
    assert result.output == "n/a"
    assert result.output != "0"


def test_g_llm01_exclusivegroup_zaehlt_nur_gruppen_ohne_lebendes_mitglied(fx, monkeypatch):
    live = fx.serve_dir(fx.dir)
    (fx.dir / "livez").write_text("ok\n", encoding="utf-8")
    (fx.dir / "health").write_text("ok\n", encoding="utf-8")
    monkeypatch.setenv("LLM_PROXY_URL", f"http://127.0.0.1:{live}")
    dead1, dead2 = fx.free_port(), fx.free_port()
    fx.write_loadouts(json.dumps({"version": 1, "loadouts": [
        {"slug": "a", "port": live, "exclusiveGroup": "g"},
        {"slug": "b", "port": dead1, "exclusiveGroup": "g"},
        {"slug": "c", "port": dead2, "exclusiveGroup": "g"},
    ]}))
    result = fx.run("server-availability")
    assert result.returncode == 0, result.output
    assert result.output == "0"

    dead3, dead4 = fx.free_port(), fx.free_port()
    fx.write_loadouts(json.dumps({"version": 1, "loadouts": [
        {"slug": "a", "port": live, "exclusiveGroup": "g"},
        {"slug": "b", "port": dead1, "exclusiveGroup": "g"},
        {"slug": "c", "port": dead2, "exclusiveGroup": "g"},
        {"slug": "d", "port": dead3, "exclusiveGroup": "tot"},
        {"slug": "e", "port": dead4, "exclusiveGroup": "tot"},
    ]}))
    result = fx.run("server-availability")
    assert result.returncode == 0, result.output
    assert result.output == "1"


def test_g_llm01_gruppenloser_loadout_port_ohne_listener_zaehlt_einzeln(fx, monkeypatch):
    live = fx.serve_dir(fx.dir)
    (fx.dir / "livez").write_text("ok\n", encoding="utf-8")
    (fx.dir / "health").write_text("ok\n", encoding="utf-8")
    monkeypatch.setenv("LLM_PROXY_URL", f"http://127.0.0.1:{live}")
    dead = fx.free_port()
    fx.write_loadouts(json.dumps({"version": 1, "loadouts": [
        {"slug": "a", "port": live, "exclusiveGroup": "g"},
        {"slug": "b", "port": dead},
    ]}))
    result = fx.run("server-availability")
    assert result.returncode == 0, result.output
    assert result.output == "1"


def test_g_llm01_objekt_statt_liste_reale_form_liefert_eine_zahl_kein_n_a(fx, monkeypatch):
    port = fx.serve_dir(fx.dir)
    (fx.dir / "livez").write_text("ok\n", encoding="utf-8")
    (fx.dir / "health").write_text("ok\n", encoding="utf-8")
    monkeypatch.setenv("LLM_PROXY_URL", f"http://127.0.0.1:{port}")
    fx.write_loadouts(json.dumps({
        "version": 1, "modelRoots": {}, "defaults": {},
        "loadouts": [{"slug": "a", "port": port, "exclusiveGroup": "g"}],
    }))
    result = fx.run("server-availability")
    assert result.returncode == 0, result.output
    assert _is_number(result.output)


# ── Querschnitt ──────────────────────────────────────────────────────────────

def test_llm_stack_measure_unbekanntes_subkommando_bricht_ab_statt_n_a_zu_melden(fx):
    result = fx.run("gibt-es-nicht")
    assert result.returncode != 0
    assert result.output != "n/a"
