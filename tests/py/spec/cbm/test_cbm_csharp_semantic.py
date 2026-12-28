"""C#-Kanten und Unity-Marker nach den Bindungen von Roslyn (cbm-csharp-semantic.py).

Ein Miniprojekt läuft durch den echten Compiler; ohne Unity-Installation entfällt es.
"""
import hashlib
import importlib.util
import json
import sqlite3
import subprocess
from pathlib import Path

import pytest

P = "p"
FILES = {
    "ProjectSettings/ProjectVersion.txt": "m_EditorVersion: {version}\n",
    "Assets/Scripts/Beam.cs": """using System;
public abstract class Ray { public int power, range; public abstract void Fire(); public string System; }
public class Beam : Ray {
  Action done;
  public override void Fire() { range = 2; done(); Console.WriteLine(power); }
  void Awake() { Fire(); }
#if NEVER
  void Off() { Legacy(); }
#endif
  public void Legacy() { }
}
""",
    "Assets/Scripts/Boot.cs": "public class Boot : UnityEngine.MonoBehaviour { void Awake() { new Beam().Fire(); } void Helper() { } }\n",
    "Assets/Scripts/Parts.cs": """using System;
public struct Part {
  public const int Max = 3;
  public int Size { get; set; }
  public event Action Broke;
  public Part(int size) { this = default; }
  public enum Kind { Bolt, Nut }
}
""",
    "Assets/Editor/Builder.cs": "public static class Builder { public static void Build() { } public static void Other() { } }\n",
    "Assets/Scripts/Boot.cs.meta": "fileFormatVersion: 2\nguid: 0123456789abcdef0123456789abcdef\n",
    "Assets/Hero.prefab": "  m_Script: {fileID: 11500000, guid: 0123456789abcdef0123456789abcdef, type: 3}\n",
    "build.sh": "METHOD=Builder.Build\n",
}
NODES = [  # (Datei, Mitglied, Label); Feld "range" fehlt wie beim Indexer
    ("Scripts/Beam", "", "Module"), ("Scripts/Beam", "Ray", "Class"), ("Scripts/Beam", "Ray.power", "Field"),
    ("Scripts/Beam", "Ray.System", "Field"), ("Scripts/Beam", "Ray.Fire", "Method"), ("Scripts/Beam", "Beam", "Class"),
    ("Scripts/Beam", "Beam.done", "Field"), ("Scripts/Beam", "Beam.Fire", "Method"), ("Scripts/Beam", "Beam.Awake", "Method"),
    ("Scripts/Beam", "Beam.Legacy", "Method"), ("Scripts/Boot", "", "Module"), ("Scripts/Boot", "Boot", "Class"),
    ("Scripts/Parts", "", "Module"), ("Scripts/Parts", "Part", "Class"), ("Scripts/Parts", "Part.Max", "Field"),
    ("Scripts/Parts", "Part.Size", "Field"), ("Scripts/Parts", "Part.Broke", "Field"), ("Scripts/Parts", "Part.Part", "Method"),
    ("Scripts/Parts", "Part.Kind", "Enum"), ("Scripts/Parts", "Part.Kind.Bolt", "Variable"), ("Scripts/Parts", "Part.Kind.Nut", "Variable"),
    ("Scripts/Boot", "Boot.Awake", "Method"), ("Scripts/Boot", "Boot.Helper", "Method"), ("Editor/Builder", "", "Module"),
    ("Editor/Builder", "Builder", "Class"), ("Editor/Builder", "Builder.Build", "Method"), ("Editor/Builder", "Builder.Other", "Method"),
]


@pytest.fixture(scope="module")
def semantic(repo_root):
    spec = importlib.util.spec_from_file_location("cbm_csharp_semantic", repo_root / "scripts/mcp/cbm-csharp-semantic.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _qn(path, member=""):
    return f"{P}.Assets.{path.replace('/', '.')}" + (f".{member}" if member else "")


@pytest.fixture
def graph(tmp_path):
    editors = sorted(Path.home().glob("Unity/Hub/Editor/*/Editor/Data/DotNetSdkRoslyn/csc.dll"))
    if not editors:
        pytest.skip("Unity-Installation fehlt")
    data = editors[0].parents[1]
    root = tmp_path / "game"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text.replace("{version}", data.parents[1].name), encoding="utf-8")
    dag = root / "Library/Bee/artifacts/1E.dag"
    dag.mkdir(parents=True)
    references = [data / "NetStandard/ref/2.1.0/netstandard.dll", data / "Managed/UnityEngine/UnityEngine.CoreModule.dll"]
    for name in ("Assembly-CSharp", "Assembly-CSharp-Editor"):
        (dag / f"{name}.rsp").write_text("-langversion:9.0\n" + "".join(f'-r:"{r}"\n' for r in references), encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "Assets", "build.sh"], check=True)

    db = tmp_path / "p.db"
    conn = sqlite3.connect(db)
    conn.executescript("""
      CREATE TABLE projects (name TEXT PRIMARY KEY, indexed_at TEXT, root_path TEXT);
      CREATE TABLE file_hashes (project TEXT, rel_path TEXT, sha256 TEXT);
      CREATE TABLE nodes (id INTEGER PRIMARY KEY, project TEXT, label TEXT, name TEXT, qualified_name TEXT,
        file_path TEXT, start_line INTEGER DEFAULT 0, end_line INTEGER DEFAULT 0, properties TEXT DEFAULT '{}');
      CREATE TABLE edges (id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, source_id INTEGER, target_id INTEGER,
        type TEXT, properties TEXT DEFAULT '{}', UNIQUE(source_id, target_id, type));
    """)
    conn.execute("INSERT INTO projects VALUES (?, 'now', ?)", (P, str(root)))
    for rel in FILES:
        if rel.endswith(".cs"):
            conn.execute("INSERT INTO file_hashes VALUES (?, ?, ?)", (P, rel, hashlib.sha256((root / rel).read_bytes()).hexdigest()))
    for path, member, label in NODES:
        conn.execute("INSERT INTO nodes (project, label, name, qualified_name, file_path) VALUES (?,?,?,?,?)",
                     (P, label, member.rpartition(".")[2] or path, _qn(path, member), f"Assets/{path}.cs"))
    conn.commit()
    return db, conn, root


def _edge(conn, source, target, kind, **properties):
    ids = [conn.execute("SELECT id FROM nodes WHERE qualified_name=?", (q,)).fetchone()[0] for q in (source, target)]
    conn.execute("INSERT INTO edges (project, source_id, target_id, type, properties) VALUES (?,?,?,?,?)",
                 (P, *ids, kind, json.dumps(properties)))
    conn.commit()


def _edges(conn, kind):
    return set(conn.execute("SELECT s.qualified_name, t.qualified_name FROM edges e JOIN nodes s ON s.id=e.source_id"
                            " JOIN nodes t ON t.id=e.target_id WHERE e.type=?", (kind,)))


def _run(module, capsys, db, mode="--apply"):
    assert module.main(["--db", str(db), "--project", P, mode]) == 0
    return json.loads(capsys.readouterr().out)


def test_edges_follow_the_compiler_and_a_second_run_finds_nothing(semantic, graph, capsys):
    db, conn, _ = graph
    beam = "Scripts/Beam"
    _edge(conn, _qn(beam), _qn(beam, "Ray.System"), "USAGE", callee="System")
    _edge(conn, _qn(beam, "Beam.Awake"), _qn(beam, "Ray.Fire"), "CALLS", strategy="suffix_match", confidence=0.3)
    assert _run(semantic, capsys, db)["targets_without_node"] == 0
    assert (_qn(beam), _qn(beam, "Ray.System")) not in _edges(conn, "USAGE")
    assert _edges(conn, "INHERITS") == {(_qn(beam, "Beam"), _qn(beam, "Ray"))}
    assert _edges(conn, "OVERRIDE") == {(_qn(beam, "Beam.Fire"), _qn(beam, "Ray.Fire"))}
    assert _edges(conn, "WRITES") == {(_qn(beam, "Beam.Fire"), _qn(beam, "Ray.range"))}
    assert _edges(conn, "CALLS") == {
        (_qn(beam, "Beam.Awake"), _qn(beam, "Beam.Fire")), (_qn(beam, "Beam.Fire"), _qn(beam, "Beam.done")),
        (_qn("Scripts/Boot", "Boot.Awake"), _qn(beam, "Beam.Fire")), (_qn("Scripts/Boot", "Boot.Awake"), _qn(beam, "Beam"))}
    assert _run(semantic, capsys, db, "--check")["findings"] == {}


def test_kind_and_owner_of_every_declaration(semantic, graph, capsys):
    db, conn, _ = graph
    _run(semantic, capsys, db)
    kinds = dict(conn.execute("SELECT qualified_name, json_extract(properties, '$.csharp_kind') FROM nodes WHERE label != 'Module' AND file_path LIKE '%.cs'"))
    parts = {name: kinds.pop(_qn("Scripts/Parts", name)) for name in
             ("Part", "Part.Max", "Part.Size", "Part.Broke", "Part.Part", "Part.Kind", "Part.Kind.Bolt", "Part.Kind.Nut")}
    assert parts == {"Part": "struct", "Part.Max": "const", "Part.Size": "property", "Part.Broke": "event", "Part.Part": "constructor",
                     "Part.Kind": "enum", "Part.Kind.Bolt": "enum_member", "Part.Kind.Nut": "enum_member"}
    assert kinds[_qn("Scripts/Beam", "Beam")] == "class" and kinds[_qn("Scripts/Beam", "Ray.range")] == "field"
    assert kinds[_qn("Scripts/Beam", "Beam.Fire")] == "method"
    owned = {(s, t) for s, t in _edges(conn, "DEFINES") if not s.endswith("__file__")}
    beam = "Scripts/Beam"
    assert owned == {(_qn("Scripts/Parts", o), _qn("Scripts/Parts", f"{o}.{m}")) for o, m in
                     (("Part", "Max"), ("Part", "Size"), ("Part", "Broke"), ("Part.Kind", "Bolt"), ("Part.Kind", "Nut"))} | {
        (_qn(beam, "Ray"), _qn(beam, f"Ray.{m}")) for m in ("power", "range", "System")} | {(_qn(beam, "Beam"), _qn(beam, "Beam.done"))}
    assert _run(semantic, capsys, db, "--check")["findings"] == {}


def test_unity_entry_points_and_asset_users(semantic, graph, capsys):
    db, conn, root = graph
    _run(semantic, capsys, db)
    marked = {r[0] for r in conn.execute("SELECT qualified_name FROM nodes WHERE json_extract(properties, '$.is_entry_point')=1")}
    assert marked == {_qn("Scripts/Boot", "Boot.Awake"), _qn("Editor/Builder", "Builder.Build")}  # Beam ist kein MonoBehaviour
    assert (f"{P}.Assets.Hero.prefab.__file__", _qn("Scripts/Boot", "Boot")) in _edges(conn, "USAGE")
    assert (f"{P}.build.sh.__file__", _qn("Editor/Builder", "Builder.Build")) in _edges(conn, "USAGE")
    (root / "Assets/Hero.prefab").write_text("leer\n", encoding="utf-8")
    assert _run(semantic, capsys, db)["findings"] == {"usage_wrong": 1}


def test_changed_broken_and_disabled_code_keeps_its_edges(semantic, graph, capsys):
    db, conn, root = graph
    kept = [("Scripts/Boot", "Boot.Helper", "Scripts/Beam", "Ray.System"), ("Editor/Builder", "Builder.Other", "Scripts/Beam", "Ray.System"),
            ("Scripts/Beam", "Beam.Awake", "Scripts/Beam", "Beam.Legacy")]
    for source, member, target, name in kept:
        _edge(conn, _qn(source, member), _qn(target, name), "USAGE", callee=name)
    (root / "Assets/Scripts/Boot.cs").write_text(FILES["Assets/Scripts/Boot.cs"] + "// neu\n", encoding="utf-8")
    broken = root / "Assets/Editor/Builder.cs"
    broken.write_text("public static class Builder { public static void Build() { missing(); } public static void Other() { } }\n", encoding="utf-8")
    conn.execute("UPDATE file_hashes SET sha256=? WHERE rel_path='Assets/Editor/Builder.cs'", (hashlib.sha256(broken.read_bytes()).hexdigest(),))
    conn.commit()
    report = _run(semantic, capsys, db)
    assert (report["files_changed"], report["files_with_errors"]) == (1, 1)
    assert len(report["error_files"]) == 1
    assert report["error_files"][0]["path"] == "Assets/Editor/Builder.cs"
    assert report["error_files"][0]["errors"] >= 1
    assert "CS0103" in report["error_files"][0]["first_error"]
    assert "missing" in report["error_files"][0]["first_error"]
    assert {(_qn(s, m), _qn(t, n)) for s, m, t, n in kept} <= _edges(conn, "USAGE")


def test_broken_file_is_named_with_its_first_compiler_error(semantic, graph, capsys):
    db, conn, root = graph
    bad = root / "Assets/Scripts/Bad.cs"
    bad.write_text("public class Bad { void Boom() { MissingThing.Go(); } }\n", encoding="utf-8")
    conn.execute("INSERT INTO file_hashes VALUES (?, ?, ?)",
                 (P, "Assets/Scripts/Bad.cs", hashlib.sha256(bad.read_bytes()).hexdigest()))
    conn.commit()
    report = _run(semantic, capsys, db, "--check")
    assert report["files_with_errors"] == 1
    assert len(report["error_files"]) == 1
    entry = report["error_files"][0]
    assert entry["path"] == "Assets/Scripts/Bad.cs"
    assert entry["errors"] == 1
    assert "CS0103" in entry["first_error"]
    assert "MissingThing" in entry["first_error"]


def test_missing_reference_lists_leave_the_graph_alone(semantic, graph, capsys):
    db, conn, root = graph
    _edge(conn, _qn("Scripts/Beam"), _qn("Scripts/Beam", "Ray.System"), "USAGE", callee="System")
    (root / "Library/Bee/artifacts/1E.dag").rename(root / "Library/Bee/artifacts/weg")
    assert "Library/Bee" in _run(semantic, capsys, db)["skipped"]
    assert len(_edges(conn, "USAGE")) == 1


def test_editor_version_cannot_redirect_the_compiler(semantic, tmp_path):
    version = tmp_path / "ProjectSettings/ProjectVersion.txt"
    version.parent.mkdir()
    for value in ("../../../evil", "6000.0.85f2/../../evil", ""):
        version.write_text(f"m_EditorVersion: {value}\n", encoding="utf-8")
        with pytest.raises(semantic.Unavailable, match="gültige Editor-Version"):
            semantic.editor_data(tmp_path)
