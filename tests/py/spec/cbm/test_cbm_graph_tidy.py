"""Attribut-Labels und eindeutige Doku-Verweise (cbm-graph-tidy.py)."""
import json
import sqlite3
import subprocess

SCHEMA = """
  CREATE TABLE projects (name TEXT, root_path TEXT);
  CREATE TABLE nodes (id INTEGER PRIMARY KEY, project TEXT, label TEXT, name TEXT, qualified_name TEXT,
    file_path TEXT, start_line INTEGER DEFAULT 0, end_line INTEGER DEFAULT 0, properties TEXT DEFAULT '{}');
  CREATE TABLE edges (id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source_id INTEGER, target_id INTEGER,
    type TEXT, properties TEXT DEFAULT '{}', UNIQUE(source_id, target_id, type));
  CREATE TABLE doc_link_unresolved (project TEXT, rel_path TEXT, line INTEGER, syntax TEXT, raw TEXT, reason TEXT);
"""
CLEAN = {"decorator_labels": 0, "decorator_usage": 0, "doc_links_obsolete": 0, "doc_links_resolved": 0}


def _build(tmp_path, tracked):
    root = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for rel in tracked:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    db = tmp_path / "p.db"
    conn = sqlite3.connect(db)
    conn.executescript(SCHEMA)
    conn.execute("INSERT INTO projects VALUES ('p', ?)", (str(root),))
    return db, conn, root


def _node(conn, node, label, name, qn, path="", start=0, end=0):
    conn.execute("INSERT INTO nodes (id, project, label, name, qualified_name, file_path, start_line, end_line)"
                 " VALUES (?, 'p', ?, ?, ?, ?, ?, ?)", (node, label, name, qn, path, start, end))


def _run(repo_root, run_cmd, db, *extra):
    result = run_cmd(["python3", str(repo_root / "scripts/mcp/cbm-graph-tidy.py"), "--db", str(db), "--project", "p", *extra], timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _edges(conn, kind):
    return set(conn.execute("SELECT source_id, target_id FROM edges WHERE type=?", (kind,)))


def test_attributes_are_no_functions_and_count_once(repo_root, run_cmd, tmp_path):
    db, conn, _ = _build(tmp_path, ["a.cs"])
    _node(conn, 1, "Method", "Paints", "p.a.Paints", "a.cs")
    _node(conn, 2, "Function", "Test", "<decorator:Test>")
    _node(conn, 3, "Function", "git", "__process__git")
    conn.executemany("INSERT INTO edges (project, source_id, target_id, type) VALUES ('p', ?, ?, ?)",
                     [(1, 2, "DECORATES"), (1, 2, "USAGE"), (3, 2, "USAGE"), (1, 3, "USAGE")])
    conn.commit()
    assert _run(repo_root, run_cmd, db) == {**CLEAN, "decorator_labels": 1, "decorator_usage": 1}
    assert len(_edges(conn, "USAGE")) == 3  # ohne --apply bleibt alles
    _run(repo_root, run_cmd, db, "--apply")
    assert dict(conn.execute("SELECT id, label FROM nodes")) == {1: "Method", 2: "Decorator", 3: "Function"}
    assert _edges(conn, "USAGE") == {(3, 2), (1, 3)}
    assert _edges(conn, "DECORATES") == {(1, 2)}
    assert _run(repo_root, run_cmd, db) == CLEAN


def test_doc_link_with_one_matching_file_is_resolved_until_a_second_one_appears(repo_root, run_cmd, tmp_path):
    db, conn, root = _build(tmp_path, ["src/Beam.cs", "a/run.sh", "b/run.sh", "x/data.txt", "y/data.txt", "doc.md"])
    _node(conn, 1, "File", "Beam.cs", "p.src.Beam.cs.__file__", "src/Beam.cs")
    _node(conn, 2, "Module", "Beam", "p.src.Beam", "src/Beam.cs")
    _node(conn, 3, "File", "run.sh", "p.a.run.sh.__file__", "a/run.sh")
    _node(conn, 4, "File", "run.sh", "p.b.run.sh.__file__", "b/run.sh")
    _node(conn, 5, "File", "data.txt", "p.x.data.txt.__file__", "x/data.txt")  # y/data.txt ist nicht indiziert
    _node(conn, 6, "File", "doc.md", "p.doc.md.__file__", "doc.md")
    _node(conn, 7, "Section", "Oben", "p.doc.Oben", "doc.md", 1, 20)
    _node(conn, 8, "Section", "Innen", "p.doc.Innen", "doc.md", 5, 9)
    rows = [(6, "Beam.cs"), (7, "Beam.cs:12"), (30, "src/Beam.cs"), (6, "run.sh"), (6, "b/run.sh"), (6, "data.txt"), (6, "GetState")]
    conn.executemany("INSERT INTO doc_link_unresolved VALUES ('p', 'doc.md', ?, 'bare_path', ?, 'ambiguous')", rows)
    conn.execute("INSERT INTO doc_link_unresolved VALUES ('p', 'doc.md', 6, 'bare_path', 'Beam.cs', 'missing')")
    conn.commit()
    assert _run(repo_root, run_cmd, db, "--apply")["doc_links_resolved"] == 4
    assert _edges(conn, "MENTIONS") == {(8, 1), (6, 1), (8, 4)}
    left = {r[0] for r in conn.execute("SELECT raw FROM doc_link_unresolved WHERE reason='ambiguous'")}
    assert left == {"run.sh", "data.txt", "GetState"}
    assert _run(repo_root, run_cmd, db) == CLEAN

    (root / "neu").mkdir()
    (root / "neu/Beam.cs").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    assert _run(repo_root, run_cmd, db, "--apply")["doc_links_obsolete"] == 1
    assert _edges(conn, "MENTIONS") == {(6, 1), (8, 4)}  # der volle Pfad src/Beam.cs bleibt eindeutig
    assert ("Beam.cs",) in set(conn.execute("SELECT raw FROM doc_link_unresolved WHERE reason='ambiguous'"))
    assert _run(repo_root, run_cmd, db) == CLEAN
