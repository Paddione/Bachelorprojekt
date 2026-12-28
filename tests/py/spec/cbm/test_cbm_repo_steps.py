"""Eigene Graph-Schritte eines Repos (tools/graph/steps.json) über die produktiven Einstiege.

Der Schritt im Testrepo schreibt seine Argumente in eine Datei: So ist belegt, ob er lief und womit.
"""
import json
import sqlite3
import subprocess

STEP = """import json, pathlib, sys
pathlib.Path(__file__).with_name('ran.json').write_text(json.dumps(sys.argv[1:]))
print(json.dumps({'findings': {'beam_missing': 2}, 'notes': {'beam': 'x'}} if '--audit' in sys.argv else {'ok': 1}))
"""


def _repo(tmp_path, steps, active=True):
    root = tmp_path / "repo"
    graph = root / "tools/graph"
    graph.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (graph / "step.py").write_text(STEP)
    (graph / "steps.json").write_text(json.dumps({"version": 1, "steps": steps}))
    (tmp_path / "fremd.py").write_text(STEP)
    db = tmp_path / "p.db"
    conn = sqlite3.connect(db)
    conn.executescript("""
      CREATE TABLE projects (name TEXT, indexed_at TEXT, root_path TEXT);
      CREATE TABLE file_hashes (project TEXT, rel_path TEXT, sha256 TEXT);
      CREATE TABLE nodes (id INTEGER, project TEXT, label TEXT, name TEXT, qualified_name TEXT, file_path TEXT,
        start_line INTEGER, end_line INTEGER, properties TEXT);
      CREATE TABLE edges (id INTEGER, project TEXT, source_id INTEGER, target_id INTEGER, type TEXT, properties TEXT);
    """)
    conn.execute("INSERT INTO projects VALUES ('p', 'g1', ?)", (str(root),))
    conn.commit()
    conn.close()
    listed = f"[types.SimpleNamespace(root=lambda home: pathlib.Path({str(root)!r}))]" if active else "[]"
    (tmp_path / "liste.py").write_text(f"import pathlib, types\ndef active():\n    return {listed}\n")
    return db, graph / "ran.json"


def _run(repo_root, tmp_path, monkeypatch, script, *args):
    monkeypatch.setenv("CBM_PROJECT_LIST", str(tmp_path / "liste.py"))
    done = subprocess.run(["python3", str(repo_root / "scripts/mcp" / script), "--project", "p", *args],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout), done.stderr


ENTRY = {"name": "beam", "script": "step.py", "args": ["--db", "{db}", "--apply"], "audit_args": ["{project}", "--audit"]}


def test_step_of_an_active_repo_runs_after_the_index(repo_root, tmp_path, monkeypatch):
    db, ran = _repo(tmp_path, [ENTRY])
    report, _ = _run(repo_root, tmp_path, monkeypatch, "cbm-normalize-kinds.py", "--db", str(db), "--apply")
    assert report["repo_steps"] == {"beam": {"ok": 1}}
    assert json.loads(ran.read_text()) == ["--db", str(db), "--apply"]


def test_dry_run_starts_no_step(repo_root, tmp_path, monkeypatch):
    db, ran = _repo(tmp_path, [ENTRY])
    _run(repo_root, tmp_path, monkeypatch, "cbm-normalize-kinds.py", "--db", str(db))
    assert not ran.exists()


def test_repo_outside_the_active_list_never_runs_code(repo_root, tmp_path, monkeypatch):
    db, ran = _repo(tmp_path, [ENTRY], active=False)
    report, _ = _run(repo_root, tmp_path, monkeypatch, "cbm-normalize-kinds.py", "--db", str(db), "--apply")
    assert "repo_steps" not in report and not ran.exists()


def test_script_outside_the_folder_is_refused_and_reported(repo_root, tmp_path, monkeypatch):
    db, _ = _repo(tmp_path, [dict(ENTRY, script="../../../fremd.py")])
    report, stderr = _run(repo_root, tmp_path, monkeypatch, "cbm-normalize-kinds.py", "--db", str(db), "--apply")
    assert "error" in report["repo_steps"]["steps"] and "fremd.py" in stderr
    assert not (tmp_path / "ran.json").exists()


def test_audit_counts_findings_and_an_unmeasurable_step(repo_root, tmp_path, monkeypatch):
    broken = {"name": "ray", "script": "step.py", "args": [], "audit_args": []}  # liefert keine findings
    _repo(tmp_path, [ENTRY, broken])
    report, _ = _run(repo_root, tmp_path, monkeypatch, "cbm-graph-audit.py", "--cache", str(tmp_path))
    assert report["findings"]["beam_missing"] == 2 and report["notes"]["beam"] == "x"
    assert report["findings"]["ray_unavailable"] == 1
