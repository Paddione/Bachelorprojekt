"""Falsche Python- und Shell-Kanten zwischen Dateien (cbm-script-edges.py)."""
import hashlib
import json
import sqlite3

FILES = {
    "a.py": "import numpy as np\nimport tools as T\ndef run(obj):\n    np.zeros(1); T.LIMIT; obj.mesh; band = 1\n",
    "tools.py": "LIMIT = 3\n", "other.py": "np = 1\nband = 2\nmesh = 3\nLIMIT = 4\n", "conftest.py": "def band(): ...\n",
    "run.sh": "source lib.sh\nlock\necho $OUT\n", "lib.sh": "lock() { :; }\n", "else.sh": "OUT=1\n",
}
EDGES = {  # (Quelle, Ziel, Name): bleibt die Kante?
    ("a.py", "other.py", "np"): False, ("a.py", "other.py", "band"): False, ("a.py", "tools.py", "LIMIT"): True,
    ("a.py", "other.py", "mesh"): True, ("a.py", "conftest.py", "band"): True, ("a.py", "lib.sh", "lock"): False,
    ("run.sh", "lib.sh", "lock"): True, ("run.sh", "else.sh", "OUT"): False, ("run.sh", "other.py", "band"): False,
}


def test_only_edges_the_language_rules_out_are_removed(repo_root, run_cmd, tmp_path):
    db = tmp_path / "p.db"
    conn = sqlite3.connect(db)
    conn.executescript("""
      CREATE TABLE projects (name TEXT, root_path TEXT);
      CREATE TABLE file_hashes (project TEXT, rel_path TEXT, sha256 TEXT);
      CREATE TABLE nodes (id INTEGER PRIMARY KEY, project TEXT, name TEXT, file_path TEXT);
      CREATE TABLE edges (id INTEGER PRIMARY KEY, project TEXT, source_id INTEGER, target_id INTEGER, type TEXT, properties TEXT);
    """)
    conn.execute("INSERT INTO projects VALUES ('p', ?)", (str(tmp_path),))
    for rel, text in FILES.items():
        (tmp_path / rel).write_text(text, encoding="utf-8")
        conn.execute("INSERT INTO file_hashes VALUES ('p', ?, ?)", (rel, hashlib.sha256(text.encode()).hexdigest()))
    for i, (source, target, name) in enumerate(EDGES):
        conn.executemany("INSERT INTO nodes VALUES (?, 'p', ?, ?)", [(2 * i, "run", source), (2 * i + 1, name, target)])
        conn.execute("INSERT INTO edges VALUES (?, 'p', ?, ?, 'USAGE', ?)", (i, 2 * i, 2 * i + 1, json.dumps({"callee": name})))
    conn.commit()
    cmd = ["python3", str(repo_root / "scripts/mcp/cbm-script-edges.py"), "--db", str(db), "--project", "p", "--apply"]
    wrong = sum(not keep for keep in EDGES.values())
    assert json.loads(run_cmd(cmd, timeout=30).stdout) == {"script_wrong": wrong}
    left = {r[0] for r in conn.execute("SELECT id FROM edges")}
    assert {edge: i in left for i, edge in enumerate(EDGES)} == EDGES
    assert json.loads(run_cmd(cmd, timeout=30).stdout) == {"script_wrong": 0}
