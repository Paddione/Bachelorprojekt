"""C#-Kanten nach dem Index-Lauf: falsche `new X(...)`-Ziele und fehlende TESTS-Kanten.

Prüft über cbm-normalize-kinds.py --apply (der produktive Einstieg) den DB-Zustand.
"""
import hashlib
import json
import sqlite3

CODE = """class Beam {
  void Paint() {
    tint = new Color(1f, 0f, 0f);
    list.Add(new Affix("Damage", 2f));
    Color(new Color(1f));
  }
}
"""
TEST = """class BeamTests {
  [Test] public void Paints() {
    beam.Paint();
    Helper();
    guess.Paint();
    var a = new Affix("Damage", 2f);
  }
}
"""
SCRIPTS, TESTS = "Assets/Scripts/Beam.cs", "Assets/Tests/EditMode/BeamTests.cs"


def _build(tmp_path):
    root = tmp_path / "repo"
    for rel, text in ((SCRIPTS, CODE), (TESTS, TEST)):
        (root / rel).parent.mkdir(parents=True)
        (root / rel).write_text(text, encoding="utf-8")
    db = tmp_path / "p.db"
    conn = sqlite3.connect(db)
    conn.executescript("""
      CREATE TABLE projects (name TEXT PRIMARY KEY, indexed_at TEXT, root_path TEXT);
      CREATE TABLE file_hashes (project TEXT, rel_path TEXT, sha256 TEXT);
      CREATE TABLE nodes (id INTEGER PRIMARY KEY, project TEXT, label TEXT, name TEXT,
        qualified_name TEXT, file_path TEXT, properties TEXT DEFAULT '{}', start_line INTEGER, end_line INTEGER);
      CREATE TABLE edges (id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source_id INTEGER,
        target_id INTEGER, type TEXT, properties TEXT DEFAULT '{}', UNIQUE(source_id, target_id, type));
    """)
    conn.execute("INSERT INTO projects VALUES ('p', 'now', ?)", (str(root),))
    for rel in (SCRIPTS, TESTS):
        conn.execute("INSERT INTO file_hashes VALUES ('p', ?, ?)",
                     (rel, hashlib.sha256((root / rel).read_bytes()).hexdigest()))
    test_props = json.dumps({"is_test": True, "decorators": ["Test"]})
    conn.executemany("INSERT INTO nodes (id, project, label, name, qualified_name, file_path, properties) VALUES (?, 'p', ?, ?, ?, ?, ?)", [
        (1, "Method", "Paint", "p.Beam.Paint", SCRIPTS, "{}"),
        (2, "Field", "Color", "p.Surface.Color", SCRIPTS, "{}"),
        (3, "Method", "Affix", "p.EnemyRoleBuilder.Affix", SCRIPTS, "{}"),
        (4, "Class", "Affix", "p.Affix", SCRIPTS, "{}"),
        (5, "Method", "Affix", "p.Affix.Affix", SCRIPTS, "{}"),
        (6, "Method", "Paints", "p.BeamTests.Paints", TESTS, test_props),
        (7, "Method", "Helper", "p.BeamTests.Helper", TESTS, json.dumps({"is_test": True})),
        (8, "Method", "Guess", "p.Other.Guess", SCRIPTS, "{}"),
        (9, "Method", "Tint", "p.Beam.Tint", SCRIPTS, "{}"),
    ])
    conn.commit()
    return db, conn, root


def _call(conn, source, target, callee, line, strategy="suffix_match", confidence=0.55):
    conn.execute("INSERT INTO edges (project, source_id, target_id, type, properties)"
                 " VALUES ('p', ?, ?, 'CALLS', ?)", (source, target, json.dumps(
                     {"callee": callee, "line": line, "strategy": strategy, "confidence": confidence})))
    conn.commit()


def _apply(repo_root, run_cmd, db):
    result = run_cmd(["python3", str(repo_root / "scripts/mcp/cbm-normalize-kinds.py"),
                      "--db", str(db), "--project", "p", "--apply"], timeout=60)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)["csharp"]
    assert "skipped" in report.pop("semantic")  # kein Unity-Projekt
    assert report.pop("scripts") == {"script_wrong": 0, "script_retargeted": 0}
    return report


def _edges(conn, kind):
    return set(conn.execute("SELECT source_id, target_id FROM edges WHERE type=?", (kind,)))


def test_constructed_type_never_points_to_a_field_or_foreign_method(repo_root, run_cmd, tmp_path):
    db, conn, _ = _build(tmp_path)
    _call(conn, 1, 2, "Color", 3)
    _call(conn, 1, 3, "Affix", 4)
    report = _apply(repo_root, run_cmd, db)
    assert _edges(conn, "CALLS") == {(1, 5)}
    assert (report["false_new_removed"], report["new_retargeted"]) == (2, 1)


def test_ambiguous_line_and_resolved_edges_are_kept(repo_root, run_cmd, tmp_path):
    db, conn, _ = _build(tmp_path)
    _call(conn, 1, 2, "Color", 5)
    _call(conn, 9, 2, "Color", 3, strategy="cs_self_method", confidence=0.95)
    _apply(repo_root, run_cmd, db)
    assert _edges(conn, "CALLS") == {(1, 2), (9, 2)}


def test_file_changed_since_index_is_left_alone(repo_root, run_cmd, tmp_path):
    db, conn, root = _build(tmp_path)
    _call(conn, 1, 2, "Color", 3)
    (root / SCRIPTS).write_text(CODE + "// neu\n", encoding="utf-8")
    _apply(repo_root, run_cmd, db)
    assert _edges(conn, "CALLS") == {(1, 2)}


def test_test_methods_get_tests_edges_to_game_code_once(repo_root, run_cmd, tmp_path):
    db, conn, _ = _build(tmp_path)
    _call(conn, 6, 1, "beam.Paint", 3, strategy="cs_method_typed", confidence=0.95)
    _call(conn, 6, 7, "Helper", 4, strategy="cs_self_method", confidence=0.95)
    _call(conn, 6, 8, "guess.Paint", 5, confidence=0.24)
    _call(conn, 6, 3, "Affix", 6)
    _call(conn, 7, 1, "beam.Paint", 3, strategy="cs_method_typed", confidence=0.95)
    assert _apply(repo_root, run_cmd, db)["tests_added"] == 2
    assert _edges(conn, "TESTS") == {(6, 1), (6, 5)}
    before = db.stat().st_mtime_ns
    assert _apply(repo_root, run_cmd, db) == {
        "false_new_removed": 0, "new_retargeted": 0, "tests_added": 0, "tests_obsolete": 0, "test_classes_marked": 0}
    assert db.stat().st_mtime_ns == before
    conn.execute("DELETE FROM edges WHERE type='CALLS' AND target_id=1")
    conn.commit()
    assert _apply(repo_root, run_cmd, db)["tests_obsolete"] == 1
    assert _edges(conn, "TESTS") == {(6, 5)}


def test_class_with_a_test_method_counts_as_test(repo_root, run_cmd, tmp_path):
    db, conn, _ = _build(tmp_path)
    conn.executemany("INSERT INTO nodes (id, project, label, name, qualified_name, file_path, properties) VALUES (?, 'p', 'Class', ?, ?, ?, '{}')", [
        (20, "BeamTests", "p.BeamTests", TESTS), (21, "Rig", "p.Rig", TESTS)])
    conn.executemany("INSERT INTO edges (project, source_id, target_id, type) VALUES ('p', ?, ?, 'DEFINES_METHOD')", [(20, 6), (21, 7)])
    conn.commit()
    assert _apply(repo_root, run_cmd, db)["test_classes_marked"] == 1
    marked = {r[0] for r in conn.execute("SELECT id FROM nodes WHERE label='Class' AND json_extract(properties, '$.is_test')=1")}
    assert marked == {20}  # Rig enthält nur Hilfsmethoden
    assert _apply(repo_root, run_cmd, db)["test_classes_marked"] == 0
