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
      CREATE TABLE nodes (id INTEGER PRIMARY KEY, project TEXT, label TEXT, name TEXT, qualified_name TEXT, file_path TEXT,
        start_line INTEGER, end_line INTEGER);
      CREATE TABLE edges (id INTEGER PRIMARY KEY, project TEXT, source_id INTEGER, target_id INTEGER, type TEXT, properties TEXT);
    """)
    conn.execute("INSERT INTO projects VALUES ('p', ?)", (str(tmp_path),))
    for rel, text in FILES.items():
        (tmp_path / rel).write_text(text, encoding="utf-8")
        conn.execute("INSERT INTO file_hashes VALUES ('p', ?, ?)", (rel, hashlib.sha256(text.encode()).hexdigest()))
    for i, (source, target, name) in enumerate(EDGES):
        conn.executemany("INSERT INTO nodes (id, project, name, file_path) VALUES (?, 'p', ?, ?)", [(2 * i, "run", source), (2 * i + 1, name, target)])
        conn.execute("INSERT INTO edges VALUES (?, 'p', ?, ?, 'USAGE', ?)", (i, 2 * i, 2 * i + 1, json.dumps({"callee": name})))
    conn.commit()
    cmd = ["python3", str(repo_root / "scripts/mcp/cbm-script-edges.py"), "--db", str(db), "--project", "p", "--apply"]
    wrong = sum(not keep for keep in EDGES.values())
    assert json.loads(run_cmd(cmd, timeout=30).stdout) == {"script_wrong": wrong, "script_retargeted": 0}
    left = {r[0] for r in conn.execute("SELECT id FROM edges")}
    assert {edge: i in left for i, edge in enumerate(EDGES)} == EDGES
    assert json.loads(run_cmd(cmd, timeout=30).stdout) == {"script_wrong": 0, "script_retargeted": 0}


GUESS = {
    "kit/gear.py": "def tube(): ...\ndef cyl(): ...\nclass Ring:\n    def __init__(self): ...\n",
    "hair/hair.py": "class Hair:\n    def tube(self): ...\ndef cyl(): ...\n",
    "pipe/guns.py": "import gear as K\nfrom gear import Ring\ncyl = K.cyl\n",
    "pipe/uniques.py": "from guns import K, Ring, cyl\nimport copy\ndef build(obj):\n    K.tube(); cyl(); Ring(); copy.copy(1); obj.tube()\n"
                       "def other(cyl):\n    K = 1\n",
    "pipe/local.py": "from guns import cyl\ndef build(cyl):\n    cyl()\n",
    "tools/copy.py": "def copy(): ...\n",
}


def test_guessed_calls_follow_reexports(repo_root, run_cmd, tmp_path):
    db = tmp_path / "p.db"
    conn = sqlite3.connect(db)
    conn.executescript("""
      CREATE TABLE projects (name TEXT, root_path TEXT);
      CREATE TABLE file_hashes (project TEXT, rel_path TEXT, sha256 TEXT);
      CREATE TABLE nodes (id INTEGER PRIMARY KEY, project TEXT, label TEXT, name TEXT, qualified_name TEXT, file_path TEXT,
        start_line INTEGER, end_line INTEGER);
      CREATE TABLE edges (id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source_id INTEGER, target_id INTEGER, type TEXT,
        properties TEXT, UNIQUE(source_id, target_id, type));
    """)
    conn.execute("INSERT INTO projects VALUES ('p', ?)", (str(tmp_path),))
    for rel, text in GUESS.items():
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
        conn.execute("INSERT INTO file_hashes VALUES ('p', ?, ?)", (rel, hashlib.sha256(text.encode()).hexdigest()))
    names = ["kit.gear.tube", "kit.gear.cyl", "kit.gear.Ring", "kit.gear.Ring.__init__", "hair.hair.Hair.tube", "hair.hair.cyl",
             "pipe.uniques.build", "pipe.local.build", "tools.copy.copy"]
    ids = {n: i for i, n in enumerate(names, 1)}
    conn.executemany("INSERT INTO nodes VALUES (?, 'p', ?, ?, ?, ?, ?, ?)", [
        (i, "Class" if n.endswith("Ring") else "Function", n.rpartition(".")[2], f"p.{n}", "/".join(n.split(".")[:2]) + ".py",
         *((3, 4) if n == "pipe.uniques.build" else (2, 3))) for n, i in ids.items()])
    calls = [("pipe.uniques.build", "hair.hair.Hair.tube", "K.tube"), ("pipe.uniques.build", "hair.hair.cyl", "cyl"),
             ("pipe.uniques.build", "kit.gear.Ring.__init__", "Ring"), ("pipe.uniques.build", "tools.copy.copy", "copy.copy"),
             ("pipe.local.build", "hair.hair.cyl", "cyl")]
    conn.executemany("INSERT INTO edges (project, source_id, target_id, type, properties) VALUES ('p', ?, ?, 'CALLS', ?)", [
        (ids[s], ids[t], json.dumps({"callee": c, "strategy": "suffix_match", "line": 4})) for s, t, c in calls])
    conn.commit()
    cmd = ["python3", str(repo_root / "scripts/mcp/cbm-script-edges.py"), "--db", str(db), "--project", "p", "--apply"]
    assert json.loads(run_cmd(cmd, timeout=30).stdout)["script_retargeted"] == 2
    back = {i: n for n, i in ids.items()}
    left = {(back[s], back[t]) for s, t in conn.execute("SELECT source_id, target_id FROM edges")}
    build = "pipe.uniques.build"
    assert {(build, "kit.gear.tube"), (build, "kit.gear.cyl"), (build, "kit.gear.Ring.__init__")} <= left
    assert (build, "hair.hair.Hair.tube") not in left and (build, "hair.hair.cyl") not in left
    assert ("pipe.local.build", "hair.hair.cyl") in left  # der Parameter verdeckt den Import: nicht beweisbar
    assert json.loads(run_cmd(cmd, timeout=30).stdout) == {"script_wrong": 0, "script_retargeted": 0}
