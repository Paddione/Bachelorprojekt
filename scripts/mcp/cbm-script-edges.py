#!/usr/bin/env python3
"""cbm-script-edges.py — nachweislich falsche Python- und Shell-Kanten zwischen Dateien entfernen.

codebase-memory-mcp verbindet Bezeichner über Dateigrenzen per Name: `np` (numpy) zeigt
auf eine Variable `np` in einer fremden Testdatei. Entfernt wird eine Kante nur, wenn die
Sprache sie ausschließt:

- Python: Der Name kommt in der Datei weder per Import aus dem Projekt noch als Attribut
  eines Objekts vor, das aus dem Projekt stammen könnte.
- Shell: Die Datei nennt die Zieldatei nicht, bindet sie also auch nicht mit `source` ein.

Fixtures aus conftest.py bleiben. Dateien, deren Inhalt vom Index abweicht, bleiben
unberührt. Idempotent.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

KINDS = ("CALLS", "USAGE", "WRITES", "CALL_REFERENCE")


class Module:
    """Importe und Attributzugriffe einer Python-Datei."""

    def __init__(self, text):
        self.names, self.stars, self.roots = {}, [], {}
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.names[a.asname or a.name.partition(".")[0]] = a.name
            elif isinstance(node, ast.ImportFrom):
                for a in node.names:
                    if a.name == "*":
                        self.stars.append(node.module or "")
                    else:
                        self.names[a.asname or a.name] = f"{node.module or ''}.{a.name}"
            elif isinstance(node, ast.Attribute):
                root = node.value
                while isinstance(root, ast.Attribute):
                    root = root.value
                self.roots.setdefault(node.attr, set()).add(root.id if isinstance(root, ast.Name) else "")

    def may_reach(self, callee, own):
        def project(module):
            return bool(set(module.split(".")) & own)
        first, _, rest = callee.partition(".")
        if first in self.names and project(self.names[first]):
            return True
        if any(project(star) for star in self.stars):
            return True
        # Der Graph lässt das Objekt vor dem Punkt manchmal weg; dann entscheidet der Attributzugriff.
        roots = self.roots.get(callee.rpartition(".")[2], set())
        if rest:
            roots = roots & {first}
        return any(root not in self.names or project(self.names[root]) for root in roots)


def plan(conn, project):
    row = conn.execute("SELECT root_path FROM projects WHERE name=?", (project,)).fetchone()
    if row is None:
        return []
    root = Path(row[0])
    hashes = dict(conn.execute("SELECT rel_path, sha256 FROM file_hashes WHERE project=?"
                               " AND (rel_path LIKE '%.py' OR rel_path LIKE '%.sh')", (project,)))
    own = {part for path in hashes if path.endswith(".py") for part in path[:-3].split("/")}
    cache = {}

    def load(path):
        if path not in cache:
            cache[path] = None
            try:
                raw = (root / path).read_bytes()
                if hashlib.sha256(raw).hexdigest() == hashes.get(path):
                    text = raw.decode("utf-8", errors="replace")
                    cache[path] = Module(text) if path.endswith(".py") else text
            except (OSError, SyntaxError, ValueError):
                pass
        return cache[path]

    drop = []
    for edge, path, target_path, name, raw in conn.execute(
            "SELECT e.id, s.file_path, t.file_path, t.name, e.properties FROM edges e JOIN nodes s ON s.id=e.source_id"
            f" JOIN nodes t ON t.id=e.target_id WHERE e.project=? AND e.type IN ({','.join('?' * len(KINDS))})"
            " AND (s.file_path LIKE '%.py' OR s.file_path LIKE '%.sh') AND (t.file_path LIKE '%.py' OR t.file_path LIKE '%.sh')"
            " AND s.file_path != t.file_path", (project, *KINDS)):
        source, leaf = load(path), target_path.rsplit("/", 1)[-1]
        if source is None or leaf == "conftest.py":
            continue
        if isinstance(source, str):
            reachable = leaf.endswith(".sh") and leaf in source
        else:
            reachable = leaf.endswith(".py") and source.may_reach(json.loads(raw or "{}").get("callee") or name, own)
        if not reachable:
            drop.append(edge)
    return drop


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--apply", action="store_true", help="Schreiben statt nur zählen")
    args = parser.parse_args(argv)
    if not Path(args.db).is_file():
        print(json.dumps({"error": f"db not found: {args.db}"}))
        return 2
    conn = sqlite3.connect(f"file:{args.db}?mode={'rw' if args.apply else 'ro'}", uri=True, timeout=30)
    try:
        drop = plan(conn, args.project)
        if args.apply and drop:
            conn.executemany("DELETE FROM edges WHERE id=?", [(e,) for e in drop])
            conn.commit()
        print(json.dumps({"script_wrong": len(drop)}))
        return 0
    except sqlite3.Error as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
