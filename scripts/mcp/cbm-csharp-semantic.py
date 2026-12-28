#!/usr/bin/env python3
"""cbm-csharp-semantic.py — C#-Kanten eines Unity-Projekts mit den Compiler-Bindungen abgleichen.

codebase-memory-mcp ordnet C#-Bezeichner per Name zu: `using System` landet auf einem
Feld `System`, `transform.position` auf einem fremden Feld `position`. Dieses Skript
lässt Roslyn aus der Unity-Installation binden (cbm-csharp-refs.cs) und bringt den
Graph auf diesen Stand:

1. Falsche Kanten entfernen, fehlende ergänzen (Typen in KINDS).
2. Felder ergänzen, die der Indexer bei `int a, b;` auslässt.
3. Von Unity aufgerufene Methoden als `is_entry_point` markieren, auch Ziele von -executeMethod.
4. Prefabs, Szenen und Assets über die Skript-GUID mit ihren Klassen verbinden.
5. Die Art jeder Deklaration als `csharp_kind` speichern (struct, property, enum_member …)
   und Felder wie Enum-Werte per `DEFINES` mit ihrem Typ verbinden. Die Label bleiben.
   Das gilt auch für C#-Dateien, die außerhalb des Unity-Projekts liegen.

Nur Dateien, deren Inhalt dem Index entspricht und die fehlerfrei kompilieren, werden
angefasst. Ohne Unity-Installation oder Library/Bee bleibt der Graph unverändert.
Idempotent. `--check` zählt die Abweichungen, ohne zu schreiben.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import posixpath
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = Path(__file__).with_name("cbm-csharp-refs.cs")
TOOLS = Path(os.environ.get("CBM_CSHARP_TOOLS") or Path.home() / ".cache/codebase-memory-mcp/csharp-refs")
KINDS = ("CALLS", "USAGE", "CALL_REFERENCE", "WRITES", "INHERITS", "IMPLEMENTS", "OVERRIDE", "THROWS", "IMPORTS")
STRATEGY = "roslyn"
ASSET_STRATEGY = "unity_guid"
EXECUTE_STRATEGY = "unity_execute_method"
SCRIPT_REF = re.compile(r"m_Script: \{fileID: 11500000, guid: ([0-9a-f]{32})")
MEMBERS = {"field", "const", "event", "property", "enum_member"}
MEMBER_STRATEGY = "csharp_member"
CALLER_SUFFIXES = (".sh", ".yml", ".yaml", ".py")


class Unavailable(Exception):
    """Voraussetzung fehlt; der Graph bleibt, wie er ist."""


def unity_project(root):
    for version in sorted(root.glob("ProjectSettings/ProjectVersion.txt")) + sorted(root.glob("*/ProjectSettings/ProjectVersion.txt")):
        return version.parent.parent
    raise Unavailable("kein Unity-Projekt")


def editor_data(project):
    text = (project / "ProjectSettings/ProjectVersion.txt").read_text(encoding="utf-8")
    # Die Datei kommt aus dem indizierten Repo und bestimmt, welches Programm startet: nur echte Versionsnummern.
    found = re.search(r"^m_EditorVersion: (\d+\.\d+\.\d+[abfp]\d+(?:c\d+)?)\s*$", text, re.M)
    if not found:
        raise Unavailable("ProjectVersion.txt ohne gültige Editor-Version")
    version = found.group(1)
    data = Path(os.environ.get("UNITY_EDITOR_DATA") or Path.home() / f"Unity/Hub/Editor/{version}/Editor/Data")
    if not (data / "DotNetSdkRoslyn/csc.dll").is_file() or not (data / "NetCoreRuntime/dotnet").is_file():
        raise Unavailable(f"Unity {version} ohne Roslyn unter {data}")
    return data


def build_tool(data):
    """Programm mit Unitys csc bauen; je Quelltext und Editor einmal."""
    roslyn, runtime = data / "DotNetSdkRoslyn", data / "NetCoreRuntime"
    key = hashlib.sha256(SOURCE.read_bytes() + str(data).encode()).hexdigest()[:16]
    target = TOOLS / key
    if (target / "refs.dll").is_file():
        return target
    framework = next(iter(sorted(runtime.glob("shared/Microsoft.NETCore.App/*"))), None)
    if framework is None:
        raise Unavailable("NetCoreRuntime ohne Framework")
    TOOLS.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=TOOLS))
    libraries = [d for d in framework.glob("*.dll")
                 if (d.name.startswith("System") and "Native" not in d.name) or d.name in ("netstandard.dll", "mscorlib.dll")]
    analysis = [roslyn / "Microsoft.CodeAnalysis.dll", roslyn / "Microsoft.CodeAnalysis.CSharp.dll"]
    done = subprocess.run([str(runtime / "dotnet"), str(roslyn / "csc.dll"), "-nologo", "-langversion:latest", "-optimize",
                           f"-out:{work / 'refs.dll'}", *[f"-r:{d}" for d in libraries + analysis], str(SOURCE)],
                          capture_output=True, text=True, timeout=60)
    if done.returncode:
        shutil.rmtree(work, ignore_errors=True)
        raise RuntimeError("csc: " + done.stdout.strip()[-400:])
    for library in analysis:
        shutil.copy(library, work)
    shutil.copy(roslyn / "csc.runtimeconfig.json", work / "refs.runtimeconfig.json")
    try:
        work.rename(target)
    except OSError:  # ein paralleler Lauf war schneller
        shutil.rmtree(work, ignore_errors=True)
    for old in TOOLS.iterdir():
        if old != target and re.fullmatch(r"[0-9a-f]{16}", old.name):
            shutil.rmtree(old, ignore_errors=True)
    return target


def assembly_lists(project):
    """Neuester Bee-Ordner, der jede Assembly des Projekts beschreibt."""
    names = [json.loads(p.read_text(encoding="utf-8-sig"))["name"] for p in (project / "Assets").rglob("*.asmdef")]
    folders = [d for d in project.glob("Library/Bee/artifacts/*E.dag") if all((d / f"{n}.rsp").is_file() for n in names)]
    if not folders:
        raise Unavailable("Library/Bee ohne vollständige Referenzlisten; Projekt einmal in Unity öffnen")
    return max(folders, key=lambda d: max(((d / f"{n}.rsp").stat().st_mtime for n in names), default=0))


def bindings(project, files):
    data = editor_data(project)
    folder = assembly_lists(project)
    tool = build_tool(data)
    done = subprocess.run([str(data / "NetCoreRuntime/dotnet"), str(tool / "refs.dll"), str(project), str(folder)],
                          input="\n".join(files), capture_output=True, text=True, timeout=100)
    if done.returncode:
        raise RuntimeError("cbm-csharp-refs: " + done.stderr.strip()[-400:])
    return [line.split("\t") for line in done.stdout.splitlines()]


class Graph:
    """Plant Änderungen gegen die DB; geschrieben wird erst in apply()."""

    def __init__(self, conn, project):
        self.conn, self.project = conn, project
        row = conn.execute("SELECT root_path FROM projects WHERE name=?", (project,)).fetchone()
        if row is None:
            raise Unavailable("Projekt nicht indiziert")
        self.root = Path(row[0])
        self.by_qn, self.nodes = {}, {}
        for node, label, name, qn, path, raw in conn.execute(
                "SELECT id, label, name, qualified_name, file_path, properties FROM nodes WHERE project=?", (project,)):
            self.by_qn[qn] = node
            self.nodes[node] = (label, name, path or "", raw)
        self.next_id = (conn.execute("SELECT MAX(id) FROM nodes").fetchone()[0] or 0) + 1
        self.drop, self.add, self.update, self.new_nodes, self.entries, self.kinds = [], [], [], [], set(), {}

    def qn(self, path, member=""):
        stem = path.rsplit(".", 1)[0].replace("/", ".")
        return f"{self.project}.{stem}" + (f".{member}" if member else "")

    def nearest(self, path, member):
        """Destruktoren, Indexer und Operatoren haben keinen eigenen Knoten: dann zählt der Typ, zuletzt die Datei."""
        while member and self.qn(path, member) not in self.by_qn:
            member = member.rpartition(".")[0]
        return self.by_qn.get(self.qn(path, member))

    def node(self, label, name, qn, path, line=0, properties=None):
        if qn in self.by_qn:
            return self.by_qn[qn]
        node, self.next_id = self.next_id, self.next_id + 1
        raw = json.dumps(properties or {})
        self.by_qn[qn], self.nodes[node] = node, (label, name, path, raw)
        self.new_nodes.append((node, self.project, label, name, qn, path, line, line, raw))
        return node

    def file_node(self, path):
        known = self.by_qn.get(f"{self.project}.{path.replace('/', '.')}.__file__")
        if known:
            return known
        name = path.rsplit("/", 1)[-1]
        node = self.node("File", name, f"{self.project}.{path.replace('/', '.')}.__file__", path,
                         properties={"extension": "." + name.rsplit(".", 1)[-1]})
        folder = path
        while "/" in folder:
            folder = folder.rsplit("/", 1)[0]
            owner = self.by_qn.get(f"{self.project}.{folder.replace('/', '.')}")
            if owner:
                self.add.append((owner, node, "CONTAINS_FILE", {}))
                break
        return node

    def edges(self, kinds):
        marks = ",".join("?" * len(kinds))
        return self.conn.execute(
            f"SELECT id, source_id, target_id, type, properties FROM edges WHERE project=? AND type IN ({marks})",
            (self.project, *kinds)).fetchall()

    def report(self):
        """Zählung nach Art; alles 0 heißt: Graph und Compiler stimmen überein."""
        count = collections.Counter()
        for _, kind in self.drop:
            count[f"{kind.lower()}_wrong"] += 1
        for _, _, kind, _ in self.add:
            count[f"{kind.lower()}_missing"] += 1
        count["confidence_low"] = len(self.update)
        count["nodes_missing"] = len(self.new_nodes)
        count["entry_points_missing"] = len(self.entries)
        count["kinds_missing"] = len(self.kinds)
        return {k: v for k, v in sorted(count.items()) if v}

    def apply(self):
        c = self.conn
        c.executemany("DELETE FROM edges WHERE id=?", [(e,) for e, _ in self.drop])
        c.executemany("INSERT INTO nodes (id, project, label, name, qualified_name, file_path, start_line, end_line, properties)"
                      " VALUES (?,?,?,?,?,?,?,?,?)", self.new_nodes)
        c.executemany("INSERT OR IGNORE INTO edges (project, source_id, target_id, type, properties) VALUES (?,?,?,?,?)",
                      [(self.project, s, t, k, json.dumps(p, sort_keys=True)) for s, t, k, p in self.add])
        c.executemany("UPDATE edges SET properties=? WHERE id=?", self.update)
        c.executemany("UPDATE nodes SET properties=json_set(properties, '$.is_entry_point', json('true')) WHERE id=?",
                      [(n,) for n in sorted(self.entries)])
        c.executemany("UPDATE nodes SET properties=json_set(properties, '$.csharp_kind', ?) WHERE id=?",
                      [(kind, n) for n, kind in sorted(self.kinds.items())])


def tracked(root):
    done = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, text=True, timeout=30)
    return [p for p in done.stdout.split("\0") if p]


def error_files(rows):
    """Fehlerdateien aus F-Zeilen: {"path", "errors", "first_error"}, nach Pfad sortiert.

    Die Meldung (4. Spalte) ist optional — ältere refs.dll ohne sie liefern "".
    Doppelte F-Zeilen je Datei werden auf die erste Meldung zusammengeführt.
    """
    found = {}
    for row in rows:
        if row[0] != "F" or len(row) < 3 or row[2] == "0":
            continue
        try:
            errors = int(row[2])
        except ValueError:
            continue
        message = row[3].strip() if len(row) > 3 else ""
        if message == "-":
            message = ""
        entry = found.setdefault(row[1], {"path": row[1], "errors": errors, "first_error": message})
        if not entry["first_error"] and message:
            entry["first_error"] = message
    return [found[path] for path in sorted(found)]


def plan_bindings(graph, rows, prefix, clean):
    """Soll-Kanten aus Roslyn gegen die Ist-Kanten sauberer Dateien stellen."""
    failed = {r[1] for r in rows if r[0] == "F" and len(r) > 2 and r[2] != "0"}
    clean = {prefix + f for f in clean if f not in failed}
    disabled = {prefix + r[1]: set(r[2].split(",")) for r in rows if r[0] == "D"}

    for _, path, member, line, kind, public in (r for r in rows if r[0] == "N"):
        path = prefix + path
        qn = graph.qn(path, member)
        if path not in clean or qn in graph.by_qn:
            continue
        node = graph.node("Field", member.rpartition(".")[2], qn, path, int(line), {
            "complexity": 0, "lines": 0, "is_exported": public == "1", "is_test": "/Tests/" in path,
            "is_entry_point": False, "return_type": kind, "parent_class": qn.rpartition(".")[0]})
        graph.add.append((graph.file_node(path), node, "DEFINES", {}))

    wanted, unresolved = {}, 0
    for _, kind, path, member, target_path, target, line, text in (r for r in rows if r[0] == "R"):
        path, target_path = prefix + path, prefix + target_path
        if path not in clean:
            continue
        goal = graph.nearest(target_path, target)
        source = graph.file_node(path) if kind == "IMPORTS" else graph.nearest(path, member)
        if goal is None or source is None:
            unresolved += 1
            continue
        if source == goal and kind != "CALLS":
            continue
        properties = {"local_name" if kind == "IMPORTS" else "callee": text, "strategy": STRATEGY, "line": int(line)}
        if kind == "CALLS":
            properties["confidence"] = 1.0
        wanted.setdefault((source, goal, kind), properties)

    have = set()
    for edge, source, target, kind, raw in graph.edges(KINDS):
        path = graph.nodes[source][2]
        if path not in clean:
            continue
        _, name, target_path, _ = graph.nodes[target]
        if graph.nodes[target][0] in ("Decorator", "Function") and name and not target_path:
            continue  # <decorator:…>
        key = (source, target, kind)
        if key in wanted:
            have.add(key)
            properties = json.loads(raw or "{}")
            if kind == "CALLS" and float(properties.get("confidence") or 0) < 0.8:
                properties.update(strategy=STRATEGY, confidence=1.0)
                graph.update.append((json.dumps(properties, sort_keys=True), edge))
        elif name not in disabled.get(path, ()):
            graph.drop.append((edge, kind))
    graph.add += [(s, t, k, p) for (s, t, k), p in wanted.items() if (s, t, k) not in have]

    # [SetUp] ist das NUnit-Attribut, nicht eine gleichnamige Methode im Projekt.
    decorators = {(s, t) for s, t, k in wanted if k == "USAGE"}
    for edge, source, target, kind, raw in graph.edges(("DECORATES",)):
        if graph.nodes[source][2] not in clean or not graph.nodes[target][2].endswith(".cs") or (source, target) in decorators:
            continue
        name = (json.loads(raw or "{}").get("decorator") or graph.nodes[target][1]).partition("(")[0]
        graph.drop.append((edge, kind))
        node = graph.node("Decorator", name, f"<decorator:{name}>", "")
        graph.add.append((source, node, "DECORATES", {"decorator": name}))
    return unresolved


def plan_declarations(graph, rows, prefix):
    """Art jeder Deklaration und die Zugehörigkeit von Feldern und Enum-Werten zu ihrem Typ."""
    owned = {(s, t) for _, s, t, _, _ in graph.edges(("DEFINES",))}
    for _, path, member, kind in rows:
        path = posixpath.normpath(prefix + path)
        node = graph.by_qn.get(graph.qn(path, member))
        if node is None:
            continue
        if json.loads(graph.nodes[node][3] or "{}").get("csharp_kind") != kind:
            graph.kinds[node] = kind
        owner = graph.by_qn.get(graph.qn(path, member.rpartition(".")[0]))
        if kind in MEMBERS and owner is not None and (owner, node) not in owned:
            owned.add((owner, node))
            graph.add.append((owner, node, "DEFINES", {"strategy": MEMBER_STRATEGY}))


def mark_entry(graph, qn):
    node = graph.by_qn.get(qn)
    if node is not None and not json.loads(graph.nodes[node][3] or "{}").get("is_entry_point"):
        graph.entries.add(node)
    return node


def plan_markers(graph, rows, prefix, files):
    for row in rows:
        if row[0] == "U":
            mark_entry(graph, graph.qn(prefix + row[1], row[2]))

    wanted = {}
    statics = {}
    for row in rows:
        if row[0] == "E" and "/Editor/" in row[1]:
            statics.setdefault(row[2], []).append(graph.qn(prefix + row[1], row[2]))
    names = re.compile(r"(?<![\w.])(" + "|".join(map(re.escape, sorted(statics, key=len, reverse=True))) + r")(?!\w)") if statics else None
    for path in files:
        if names is None or not path.endswith(CALLER_SUFFIXES):
            continue
        try:
            text = (graph.root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for name in set(names.findall(text)):
            if len(statics[name]) == 1:
                node = mark_entry(graph, statics[name][0])
                if node is not None:
                    wanted[(graph.file_node(path), node)] = {"callee": name, "strategy": EXECUTE_STRATEGY}

    guids = {}
    for path in files:
        if path.endswith(".cs.meta"):
            try:
                found = re.search(r"^guid: ([0-9a-f]{32})", (graph.root / path).read_text(encoding="utf-8"), re.M)
            except OSError:
                continue
            if found:
                script = path[:-5]
                guids[found.group(1)] = (script, script.rsplit("/", 1)[-1][:-3])
    users = subprocess.run(["git", "-C", str(graph.root), "grep", "-lzI", "m_Script: {fileID: 11500000"],
                           capture_output=True, text=True, timeout=60)
    for path in filter(None, users.stdout.split("\0")):
        for guid in set(SCRIPT_REF.findall((graph.root / path).read_text(encoding="utf-8", errors="replace"))):
            if guid not in guids:
                continue  # Paket-Skript
            script, name = guids[guid]
            node = graph.by_qn.get(graph.qn(script, name))
            if node is not None:
                wanted[(graph.file_node(path), node)] = {"callee": name, "strategy": ASSET_STRATEGY}

    have = {}
    for edge, source, target, _, raw in graph.edges(("USAGE",)):
        strategy = json.loads(raw or "{}").get("strategy")
        if strategy in (ASSET_STRATEGY, EXECUTE_STRATEGY):
            have[(source, target)] = edge
    graph.drop += [(edge, "USAGE") for pair, edge in have.items() if pair not in wanted]
    graph.add += [(s, t, "USAGE", p) for (s, t), p in wanted.items() if (s, t) not in have]


def plan(conn, project):
    graph = Graph(conn, project)
    unity = unity_project(graph.root)
    prefix = "" if unity == graph.root else unity.relative_to(graph.root).as_posix() + "/"
    hashes = dict(conn.execute("SELECT rel_path, sha256 FROM file_hashes WHERE project=? AND rel_path LIKE '%.cs'", (project,)))
    present, current = set(), set()
    for path, digest in hashes.items():
        try:
            raw = (graph.root / path).read_bytes()
        except OSError:
            continue
        present.add(path)
        if hashlib.sha256(raw).hexdigest() == digest:
            current.add(path)
    assets = prefix + "Assets/"
    files = [p[len(prefix):] for p in sorted(present) if p.startswith(assets)]
    clean = [p[len(prefix):] for p in sorted(current) if p.startswith(assets)]
    outside = [posixpath.relpath(p, prefix) for p in sorted(current) if prefix and not p.startswith(prefix)]
    if not files:
        raise Unavailable("keine C#-Dateien im Index")
    rows = bindings(unity, files + outside)
    unresolved = plan_bindings(graph, rows, prefix, clean)
    broken = {r[1] for r in rows if r[0] == "F" and len(r) > 2 and r[2] != "0"}
    readable = (set(clean) - broken) | set(outside)
    plan_declarations(graph, [r for r in rows if r[0] == "K" and r[1] in readable], prefix)
    plan_markers(graph, rows, prefix, tracked(graph.root))
    info = {"files": len(files), "files_changed": len(files) - len(clean), "targets_without_node": unresolved,
            "files_with_errors": sum(1 for r in rows if r[0] == "F" and len(r) > 2 and r[2] != "0"),
            "error_files": error_files(rows)}
    return graph, info


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", required=True)
    parser.add_argument("--project", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apply", action="store_true", help="Abweichungen beheben")
    mode.add_argument("--check", action="store_true", help="Abweichungen nur zählen")
    args = parser.parse_args(argv)
    if not Path(args.db).is_file():
        print(json.dumps({"error": f"db not found: {args.db}"}))
        return 2
    conn = sqlite3.connect(f"file:{args.db}?mode={'rw' if args.apply else 'ro'}", uri=True, timeout=30)
    try:
        graph, info = plan(conn, args.project)
        findings = graph.report()
        if args.apply and findings:
            graph.apply()
            conn.commit()
        print(json.dumps({"findings": findings, **info}, sort_keys=True))
        return 0
    except Unavailable as exc:
        print(json.dumps({"skipped": str(exc)}))
        return 0
    except (RuntimeError, sqlite3.Error, subprocess.TimeoutExpired, OSError) as exc:
        print(json.dumps({"error": str(exc)[-400:]}))
        return 2
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
