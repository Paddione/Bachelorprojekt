"""Audit zählt Vektoren als veraltet, sobald ein Knoten vom Schnappschuss abweicht (cbm-graph-audit.py).

Zusätzlich: fehlerhafte C#-Dateien aus dem Semantic-Schritt stehen als Liste in den
notes (nicht als Finding), die Zählung läuft weiter über csharp_files_with_errors.
"""
import importlib.util
import json
import shutil
import sqlite3
import subprocess


def test_changed_node_makes_the_vectors_a_finding(repo_root, run_cmd, tmp_path):
    root, vectors = tmp_path / "repo", tmp_path / "qwen3-embeddings/p"
    vectors.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    db = tmp_path / "p.db"
    conn = sqlite3.connect(db)
    conn.executescript("""
      CREATE TABLE projects (name TEXT, indexed_at TEXT, root_path TEXT);
      CREATE TABLE file_hashes (project TEXT, rel_path TEXT, sha256 TEXT);
      CREATE TABLE nodes (id INTEGER, project TEXT, label TEXT, qualified_name TEXT, file_path TEXT,
        start_line INTEGER, end_line INTEGER, properties TEXT);
      CREATE TABLE edges (id INTEGER, project TEXT, source_id INTEGER, target_id INTEGER, type TEXT, properties TEXT);
      INSERT INTO nodes VALUES (1, 'p', 'Method', 'p.a', 'a.py', 1, 2, '{}');
    """)
    conn.execute("INSERT INTO projects VALUES ('p', 'g1', ?)", (str(root),))
    conn.commit()
    (vectors / "embed-manifest.json").write_text(json.dumps({"status": "complete", "graph": {"indexed_at": "g1"}}))
    shutil.copy(db, vectors / "graph-snapshot.db")
    cmd = ["python3", str(repo_root / "scripts/mcp/cbm-graph-audit.py"), "--project", "p", "--cache", str(tmp_path)]
    assert json.loads(run_cmd(cmd, timeout=60).stdout)["findings"] == {}
    conn.execute("UPDATE nodes SET properties='changed'")
    conn.commit()
    assert json.loads(run_cmd(cmd, timeout=60).stdout)["findings"] == {"vectors_stale": 1}
    assert run_cmd([*cmd, "--count"], timeout=60).stdout.strip() == "1"


def test_csharp_error_files_are_notes_not_a_finding(repo_root, tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "cbm_graph_audit", repo_root / "scripts/mcp/cbm-graph-audit.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    db = tmp_path / "p.db"
    conn = sqlite3.connect(db)
    conn.executescript("""
      CREATE TABLE projects (name TEXT, indexed_at TEXT, root_path TEXT);
      CREATE TABLE file_hashes (project TEXT, rel_path TEXT, sha256 TEXT);
      CREATE TABLE nodes (id INTEGER, project TEXT, label TEXT, name TEXT, qualified_name TEXT,
        file_path TEXT, start_line INTEGER, end_line INTEGER, properties TEXT);
      CREATE TABLE edges (id INTEGER, project TEXT, source_id INTEGER, target_id INTEGER, type TEXT, properties TEXT);
    """)
    conn.execute("INSERT INTO projects VALUES ('p', 'g1', ?)", (str(root),))
    conn.execute("INSERT INTO file_hashes VALUES ('p', 'Assets/Bad.cs', 'x')")
    conn.commit()
    conn.close()

    error_files = [{"path": "Assets/Bad.cs", "errors": 2, "first_error": "CS0103: 'missing'"}]
    semantic = {"findings": {}, "files_changed": 0, "files_with_errors": 1,
                "targets_without_node": 0, "error_files": error_files}
    steps = {"cbm-csharp-semantic.py": semantic, "cbm-csharp-edges.py": {},
             "cbm-script-edges.py": {}, "cbm-graph-tidy.py": {}}
    monkeypatch.setattr(module, "step", lambda script, *args: steps[script])

    findings, notes = module.audit("p", tmp_path)
    # Positiv-Anker: die defekte Datei ist benannt, die Zählung kommt aus files_with_errors.
    assert findings["csharp_files_with_errors"] == 1
    assert notes["csharp_error_files"] == error_files
    assert "csharp_error_files" not in findings
    assert all(isinstance(v, int) for v in findings.values())
    payload = json.dumps({"total": sum(findings.values()), "findings": findings, "notes": notes})
    assert "Assets/Bad.cs" in payload and "CS0103" in payload
