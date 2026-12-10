"""devmesh: versiegelte OIDC-Client-Secrets bleiben die Quelle der Wahrheit fuer Pocket ID.

Der Seed-Job (k3d/pocket-id-client-seed.yaml) legt fehlende Clients per API an und
schreibt das von Pocket ID erzeugte Secret nach workspace-secrets. Auf devmesh gehoert
workspace-secrets einem SealedSecret, der Controller setzt den Wert zurueck -> Drift,
Login endet in `invalid_client` (500 auf /oauth2/callback). Der CronJob
pocket-id-secret-hash-sync haengt deshalb den sha256 des versiegelten Werts an.
"""
import re
import subprocess
from pathlib import Path

import pytest
import yaml

SCRIPT = Path("scripts/devmesh/pocket-id-secret-hash-sync.sh")
SEED = Path("k3d/pocket-id-client-seed.yaml")
INTERNAL = "http://pocket-id.workspace.svc.cluster.local:1411"


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_constructor("tag:yaml.org,2002:value", lambda loader, node: loader.construct_scalar(node))


@pytest.fixture(scope="module")
def docs(repo_root):
    out = subprocess.run(
        ["bash", "scripts/devmesh/render-stack.sh", "core"], cwd=repo_root,
        capture_output=True, text=True, check=True,
    ).stdout
    return {(d["kind"], d["metadata"]["name"]): d for d in yaml.load_all(out, Loader=_Loader) if d}


def _seed_rows(repo_root):
    text = (repo_root / SEED).read_text()
    return {cid: key for cid, key in re.findall(r"^\s+([a-z0-9-]+)\|SECRET_[a-z]+\|(POCKET_ID_[A-Z_]+)\|", text, re.M)}


def _script_rows(repo_root):
    text = (repo_root / SCRIPT).read_text()
    block = re.search(r"^CLIENTS='\n(.*?)^'", text, re.M | re.S).group(1)
    return dict(line.split() for line in block.splitlines() if line.strip())


def test_script_covers_every_seed_client(repo_root):
    seed, script = _seed_rows(repo_root), _script_rows(repo_root)
    assert seed, "ROWS im Seed nicht gefunden"
    missing = {cid: key for cid, key in seed.items() if script.get(cid) != key}
    assert not missing, f"Seed-Clients fehlen im Hash-Sync: {missing}"


def test_script_survives_flux_postbuild_and_parses(repo_root):
    text = (repo_root / SCRIPT).read_text()
    # Flux postBuild ersetzt ${...} auch in ConfigMap-Daten.
    assert "${" not in text
    subprocess.run(["sh", "-n", str(repo_root / SCRIPT)], check=True)


def test_cronjob_rendered_with_all_secret_envs(docs, repo_root):
    cj = docs["CronJob", "pocket-id-secret-hash-sync"]
    assert cj["metadata"]["namespace"] == "workspace"
    pod = cj["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    c = pod["containers"][0]
    refs = {e["name"]: e["valueFrom"]["secretKeyRef"] for e in c["env"] if "valueFrom" in e}
    for key in set(_script_rows(repo_root).values()):
        assert refs.get(key) == {"name": "workspace-secrets", "key": key, "optional": True}, key
    assert refs["PGPASSWORD"] == {"name": "workspace-secrets", "key": "POCKET_ID_DB_PASSWORD"}
    names = {v["configMap"]["name"] for v in pod["volumes"] if "configMap" in v}
    assert any(n.startswith("pocket-id-secret-hash-sync-script") for n in names)


@pytest.mark.parametrize("deploy", ["oauth2-proxy-brain", "oauth2-proxy-opencode", "oauth2-proxy-fritzbox"])
def test_devmesh_proxies_redeem_internally(docs, deploy):
    """Hairpin ueber auth.devmesh.* wird von default-deny-egress verworfen (#7392)."""
    args = docs["Deployment", deploy]["spec"]["template"]["spec"]["containers"][-1]["args"]
    assert f"--redeem-url={INTERNAL}/api/oidc/token" in args
    assert f"--oidc-jwks-url={INTERNAL}/.well-known/jwks.json" in args
    assert f"--profile-url={INTERNAL}/api/oidc/userinfo" in args


STUB = """#!/bin/sh
case "$*" in
  *"select 1"*) echo 1; exit 0 ;;
  *information_schema*) echo "$STUB_SCHEMA"; exit 0 ;;
esac
sql=$(cat | tr '\\n' ' ')
echo "$* || $sql" >> "$STUB_LOG"
for a in "$@"; do case "$a" in cid=*) cid=${a#cid=} ;; esac; done
case " $STUB_MISSING " in *" $cid "*) echo missing ;; *) echo replaced ;; esac
"""


def _run_sync(repo_root, tmp_path, run_cmd, secrets, missing="", schema="1"):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "psql"
    stub.write_text(STUB)
    stub.chmod(0o755)
    log = tmp_path / "psql.log"
    log.touch()
    env = {
        "PATH": f"{bin_dir}:/usr/bin:/bin", "STUB_LOG": str(log), "STUB_MISSING": missing,
        "STUB_SCHEMA": schema, "SYNC_DB_WAIT_SLEEP": "0", **secrets,
    }
    res = run_cmd(["sh", str(repo_root / SCRIPT)], env=env)
    return res, log.read_text().splitlines()


def test_sync_registers_sha256_of_sealed_secret(repo_root, tmp_path, run_cmd):
    import hashlib

    secret = "28dbdeadbeef" * 6
    res, calls = _run_sync(repo_root, tmp_path, run_cmd, {"POCKET_ID_VIDEOVAULT_SECRET": secret})
    assert res.returncode == 0, res.output
    assert "replaced videovault" in res.output
    assert "skip brain" in res.output
    assert len(calls) == 1
    call = calls[0]
    assert "cid=videovault" in call
    assert f"h={hashlib.sha256(secret.encode()).hexdigest()}" in call
    assert "pf=28db" in call
    assert "update oidc_clients" in call
    assert secret not in res.output


def test_sync_fails_when_client_missing(repo_root, tmp_path, run_cmd):
    res, _ = _run_sync(repo_root, tmp_path, run_cmd,
                       {"POCKET_ID_BRAIN_SECRET": "x" * 40, "POCKET_ID_DOCS_SECRET": "y" * 40}, missing="brain")
    assert res.returncode == 1
    assert "missing brain" in res.output
    assert "replaced docs" in res.output


def test_sync_aborts_on_unknown_schema(repo_root, tmp_path, run_cmd):
    res, calls = _run_sync(repo_root, tmp_path, run_cmd, {"POCKET_ID_BRAIN_SECRET": "x" * 40}, schema="0")
    assert res.returncode == 1
    assert "credentials fehlt" in res.output
    assert calls == []
