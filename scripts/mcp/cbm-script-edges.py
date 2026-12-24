#!/usr/bin/env python3
"""cbm-script-edges.py — nachweislich falsche Python- und Shell-Kanten zwischen Dateien berichtigen.

codebase-memory-mcp verbindet Bezeichner über Dateigrenzen per Name: `np` (numpy) zeigt
auf eine Variable `np` in einer fremden Testdatei. Entfernt wird eine Kante nur, wenn die
Sprache sie ausschließt:

- Python: Der Name kommt in der Datei weder per Import aus dem Projekt noch als Attribut
  eines Objekts vor, das aus dem Projekt stammen könnte.
- Shell: Die Datei nennt die Zieldatei nicht, bindet sie also auch nicht mit `source` ein.

Geratene Python-Aufrufe (GUESSED) folgen danach Importen, Re-Exporten und Alias-Zuweisungen:
Bei `from guns import K` und `import gear_kit as K` in guns.py führt `K.tube()` zu
`gear_kit.tube`. Umgehängt wird nur, wenn der Name dort genau eine Herkunft hat
und keine Funktion um den Aufruf ihn verdeckt.

Fixtures aus conftest.py bleiben. Dateien, deren Inhalt vom Index abweicht, bleiben
unberührt. Idempotent.
"""
from __future__ import annotations

import argparse
import ast
import collections
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

KINDS = ("CALLS", "USAGE", "WRITES", "CALL_REFERENCE")
GUESSED = ("suffix_match", "unique_name")
REEXPORT = "python_reexport"


SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def bindings(scope):
    """Name -> Herkunft im Gültigkeitsbereich; None, wenn mehrfach oder nicht nachvollziehbar gebunden."""
    found, aliases = collections.defaultdict(set), {}
    todo = list(ast.iter_child_nodes(scope))
    while todo:
        node = todo.pop()
        if isinstance(node, ast.Import):
            for a in node.names:
                whole = a.asname or "." not in a.name
                found[a.asname or a.name.partition(".")[0]].add(("module", a.name) if whole else None)
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                found[a.asname or a.name].add(None if node.level else ("from", node.module, a.name))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found[node.name].add(("def", node.name) if isinstance(scope, ast.Module) else None)
            continue
        elif isinstance(node, ast.arg):
            found[node.arg].add(None)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
            pairs = zip(target.elts, value.elts) if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple) else [(target, value)]
            aliases.update({id(a): ("alias", ast.unparse(b)) for a, b in pairs
                            if isinstance(a, ast.Name) and isinstance(b, (ast.Name, ast.Attribute)) and isinstance(scope, ast.Module)})
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            found[node.id].add(aliases.get(id(node)))
        if not isinstance(node, SCOPES):
            todo.extend(ast.iter_child_nodes(node))
    return {name: next(iter(origins)) if len(origins) == 1 else None for name, origins in found.items()}


class Module:
    """Importe und Attributzugriffe einer Python-Datei."""

    def __init__(self, text):
        self.names, self.stars, self.roots = {}, [], {}
        tree = ast.parse(text)
        self.bound = bindings(tree)
        self.local = [(node.lineno, node.end_lineno, bindings(node)) for node in ast.walk(tree) if isinstance(node, SCOPES)]
        for node in ast.walk(tree):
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

    def origin(self, name, span=None):
        """Herkunft eines Namens, gesehen aus der Funktion in den Zeilen `span`."""
        inside = [names[name] for start, end, names in self.local
                  if span and name in names and start <= span[1] and span[0] <= end]
        if inside:
            return inside[0] if len(set(inside)) == 1 else None
        return self.bound.get(name)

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


class Resolver:
    """Verfolgt einen Ausdruck wie `K.tube` bis zur Definition auf Dateiebene."""

    def __init__(self, paths, load):
        self.load = load
        self.by_name = collections.defaultdict(list)
        for path in paths:
            self.by_name[path.rsplit("/", 1)[-1][:-3]].append(path)

    def module(self, name, near):
        """Skripte importieren zuerst aus dem eigenen Ordner, sonst muss die Datei eindeutig sein."""
        found = [p for p in self.by_name.get(name.rpartition(".")[2], ()) if f"/{p[:-3]}".endswith("/" + name.replace(".", "/"))]
        beside = [p for p in found if p.rpartition("/")[0] == near.rpartition("/")[0]]
        if beside:
            return beside[0]
        return found[0] if len(found) == 1 and name.partition(".")[0] not in sys.stdlib_module_names else None

    def find(self, path, expression, span=None, depth=0):
        """(Datei, Name) einer Definition, (Datei, None) eines Moduls oder None."""
        source = self.load(path)
        first, *rest = expression.split(".")
        origin = source.origin(first, span) if source is not None and depth < 10 else None
        if origin is None:
            return None
        if origin[0] == "def":
            place = (path, first)
        elif origin[0] == "alias":
            place = self.find(path, origin[1], depth=depth + 1)
        elif origin[0] == "module":
            place = (self.module(origin[1], path), None)
        else:
            owner = self.module(origin[1], path)
            place = self.find(owner, origin[2], depth=depth + 1) if owner else None
        for name in rest:
            if place is None or place[0] is None or place[1] is not None:
                return None
            place = self.find(place[0], name, depth=depth + 1)
        return place if place and place[0] else None


def plan_guesses(conn, project, paths, load, dropped):
    """(Kante, Quelle, richtiges Ziel, Eigenschaften) für geratene Aufrufe mit beweisbar anderem Ziel."""
    nodes = {(path, qn): node for node, path, qn in conn.execute(
        "SELECT id, file_path, qualified_name FROM nodes WHERE project=? AND file_path LIKE '%.py'"
        " AND label IN ('Function', 'Class')", (project,))}
    resolver, moved = Resolver(paths, load), []
    for edge, source, path, start, end, target_qn, raw in conn.execute(
            "SELECT e.id, s.id, s.file_path, s.start_line, s.end_line, t.qualified_name, e.properties FROM edges e JOIN nodes s ON s.id=e.source_id"
            " JOIN nodes t ON t.id=e.target_id WHERE e.project=? AND e.type='CALLS' AND s.file_path LIKE '%.py'"
            " AND t.file_path LIKE '%.py'", (project,)):
        properties = json.loads(raw or "{}")
        if properties.get("strategy") not in GUESSED or not properties.get("callee") or edge in dropped:
            continue
        place = resolver.find(path, properties["callee"], (start, end))
        if place is None or place[1] is None:
            continue
        qn = f"{project}.{place[0][:-3].replace('/', '.')}.{place[1]}"
        goal = nodes.get((place[0], qn))
        if goal is None or target_qn in (qn, qn + ".__init__"):
            continue
        properties.update(strategy=REEXPORT, confidence=0.95)
        moved.append((edge, source, goal, json.dumps(properties, sort_keys=True)))
    return moved


def plan(conn, project):
    row = conn.execute("SELECT root_path FROM projects WHERE name=?", (project,)).fetchone()
    if row is None:
        return [], []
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
    return drop, plan_guesses(conn, project, [p for p in hashes if p.endswith(".py")], load, set(drop))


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
        drop, moved = plan(conn, args.project)
        if args.apply and (drop or moved):
            conn.executemany("DELETE FROM edges WHERE id=?", [(e,) for e in [*drop, *(m[0] for m in moved)]])
            conn.executemany("INSERT OR IGNORE INTO edges (project, source_id, target_id, type, properties) VALUES (?,?,?,'CALLS',?)",
                             [(args.project, source, goal, raw) for _, source, goal, raw in moved])
            conn.commit()
        print(json.dumps({"script_wrong": len(drop), "script_retargeted": len(moved)}))
        return 0
    except sqlite3.Error as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
