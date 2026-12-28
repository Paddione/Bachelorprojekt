"""Audit zählt Vektoren als veraltet, sobald ein Knoten vom Schnappschuss abweicht (cbm-graph-audit.py).
"""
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
