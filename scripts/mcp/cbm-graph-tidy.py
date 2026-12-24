#!/usr/bin/env python3
"""cbm-graph-tidy.py — Labels und Doku-Verweise eines Projekts nach dem Index-Lauf ordnen.

Läuft für jedes Projekt, unabhängig von der Sprache:

1. Attribute und Dekoratoren (`<decorator:Test>`) heißen `Decorator`, nicht `Function`.
2. codebase-memory-mcp legt je Attribut `DECORATES` und `USAGE` an. Die `USAGE`-Kante
   entfällt, sonst sind `[Test]` und `[SerializeField]` die meistbenutzten Knoten.
3. Ein Dateiname in der Doku gilt dem Indexer als mehrdeutig, weil jede Datei einen `File`-
   und einen `Module`-Knoten hat. Passt genau eine Datei, wird er zur `MENTIONS`-Kante.
   Gezählt werden auch versionierte Dateien, die nicht im Index stehen.

Ohne --apply wird nur gezählt. Idempotent.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

VIA = "unique_basename"
DECORATOR = "substr(qualified_name, 1, 11) = '<decorator:'"


class Files:
    """Alle Dateien des Projekts nach Namen, dazu die Knoten für Quelle und Ziel."""

    def __init__(self, conn, project):
        root = conn.execute("SELECT root_path FROM projects WHERE name=?", (project,)).fetchone()[0]
        listed = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, text=True, timeout=60, check=True)
        self.nodes = {path: node for node, path in conn.execute(
            "SELECT id, file_path FROM nodes WHERE project=? AND label='File' AND file_path LIKE '%_'", (project,))}
        self.by_name = collections.defaultdict(set)
        for path in {p for p in listed.stdout.split("\0") if p} | self.nodes.keys():
            self.by_name[path.rsplit("/", 1)[-1]].add(path)
        self.sections = collections.defaultdict(list)
        for node, path, start, end in conn.execute(
                "SELECT id, file_path, start_line, end_line FROM nodes WHERE project=? AND label='Section'", (project,)):
            self.sections[path].append((end - start, start, end, node))

    def target(self, raw):
        """Knoten der einzigen passenden Datei, sonst None."""
        wanted = re.sub(r":\d+(?:-\d+)?$", "", raw.removeprefix("./"))
        found = [p for p in self.by_name.get(wanted.rsplit("/", 1)[-1], ()) if p == wanted or p.endswith("/" + wanted)]
        return self.nodes.get(found[0]) if len(found) == 1 else None

    def source(self, path, line):
        """Innerster Abschnitt um die Zeile, sonst die Datei."""
        around = [s for s in self.sections.get(path, ()) if s[1] <= line <= s[2]]
        return min(around)[3] if around else self.nodes.get(path)


def tidy_decorators(conn, project):
    labels = conn.execute(f"UPDATE nodes SET label='Decorator' WHERE project=? AND label='Function' AND {DECORATOR}", (project,)).rowcount
    usage = conn.execute(
        "DELETE FROM edges WHERE project=? AND type='USAGE'"
        f" AND target_id IN (SELECT id FROM nodes WHERE project=? AND {DECORATOR})"
        " AND EXISTS (SELECT 1 FROM edges d WHERE d.source_id=edges.source_id AND d.target_id=edges.target_id AND d.type='DECORATES')",
        (project, project)).rowcount
    return {"decorator_labels": labels, "decorator_usage": usage}


def tidy_doc_links(conn, project):
    files = Files(conn, project)
    obsolete = []
    for edge, target, path, raw in conn.execute(
            "SELECT e.id, e.target_id, s.file_path, e.properties FROM edges e JOIN nodes s ON s.id=e.source_id"
            " WHERE e.project=? AND e.type='MENTIONS' AND json_extract(e.properties, '$.via')=?", (project, VIA)):
        link = json.loads(raw)
        if files.target(link["raw"]) != target:
            obsolete.append((edge, path, link))
    conn.executemany("DELETE FROM edges WHERE id=?", [(edge,) for edge, _, _ in obsolete])
    conn.executemany("INSERT INTO doc_link_unresolved (project, rel_path, line, syntax, raw, reason) VALUES (?,?,?,?,?,'ambiguous')",
                     [(project, path, link["line"], link["syntax"], link["raw"]) for _, path, link in obsolete])

    links, resolved = {}, []
    for row, path, line, syntax, raw in conn.execute(
            "SELECT rowid, rel_path, line, syntax, raw FROM doc_link_unresolved WHERE project=? AND reason='ambiguous' ORDER BY rel_path, line",
            (project,)):
        source, target = files.source(path, line), files.target(raw)
        if source is None or target is None:
            continue
        resolved.append((row,))
        link = links.setdefault((source, target), {"via": VIA, "tier": "unique", "syntax": syntax, "raw": raw, "line": line, "count": 0})
        link["count"] += 1
    conn.executemany("DELETE FROM doc_link_unresolved WHERE rowid=?", resolved)
    conn.executemany("INSERT OR IGNORE INTO edges (project, source_id, target_id, type, properties) VALUES (?,?,?,'MENTIONS',?)",
                     [(project, s, t, json.dumps(link, ensure_ascii=False, sort_keys=True)) for (s, t), link in links.items() if s != t])
    return {"doc_links_obsolete": len(obsolete), "doc_links_resolved": len(resolved)}


def tidy(conn, project, apply):
    """Alles in einer Transaktion; ohne apply wird sie zurückgerollt."""
    try:
        report = tidy_decorators(conn, project)
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='doc_link_unresolved'").fetchone():
            report.update(tidy_doc_links(conn, project))
        if apply:
            conn.commit()
        return report
    finally:
        conn.rollback()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--apply", action="store_true", help="Schreiben statt nur zählen")
    args = parser.parse_args(argv)
    if not Path(args.db).is_file():
        print(json.dumps({"error": f"db not found: {args.db}"}))
        return 2
    conn = sqlite3.connect(args.db, timeout=30)
    try:
        print(json.dumps(tidy(conn, args.project, args.apply), sort_keys=True))
        return 0
    except (sqlite3.Error, subprocess.SubprocessError, OSError) as exc:
        print(json.dumps({"error": str(exc)[-400:]}))
        return 2
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
