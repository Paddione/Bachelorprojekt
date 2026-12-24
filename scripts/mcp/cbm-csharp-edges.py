#!/usr/bin/env python3
"""cbm-csharp-edges.py — C#-Kanten nach dem Index-Lauf nachbessern.

codebase-memory-mcp leitet TESTS-Kanten nur für Python ab und rät bei `new X(...)`
per Namensendung: `new Color(...)` (UnityEngine) landet auf einem gleichnamigen
Projektfeld. Drei Schritte, alle idempotent:

1. `new X(...)`, dessen Ziel weder Typ noch Konstruktor X ist, kann nicht stimmen.
   Die Kante wird auf den einzigen Projekttyp X umgehängt, sonst entfernt.
2. Methoden mit NUnit-/Unity-Testattribut erhalten TESTS-Kanten auf den Spielcode,
   den sie direkt aufrufen (Konfidenz >= 0.55).
3. Klassen, die eine solche Methode enthalten, tragen `is_test` wie die Methode.

Dateien, deren Inhalt vom Index abweicht, bleiben unberührt. Läuft über
cbm-normalize-kinds.py --apply, also vor dem Receipt und im Daemon-Pfad.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

GUESSED = ("suffix_match", "unique_name")
TYPES = {"Class", "Interface", "Struct", "Enum", "Type"}
TEST_ATTRIBUTES = {"Test", "UnityTest", "TestCase", "TestCaseSource", "Theory"}
MIN_CONFIDENCE = 0.55
DERIVED = "csharp_test_calls"
REPAIRED = "csharp_new_repaired"


def is_test_path(path: str) -> bool:
    return "/Tests/" in f"/{path}"


def attribute_name(raw: str) -> str:
    return re.split(r"[(\s]", raw.strip("[]@ "), maxsplit=1)[0].rsplit(".", 1)[-1]


class Sources:
    """Quellzeilen, nur solange die Datei dem indizierten Stand entspricht."""

    def __init__(self, conn, project):
        row = conn.execute("SELECT root_path FROM projects WHERE name=?", (project,)).fetchone()
        self.root = Path(row[0]) if row else None
        self.hashes = dict(conn.execute(
            "SELECT rel_path, sha256 FROM file_hashes WHERE project=?", (project,)))
        self.cache: dict[str, list[str]] = {}

    def line(self, path: str, number: int) -> str:
        if path not in self.cache:
            lines: list[str] = []
            if self.root is not None:
                try:
                    raw = (self.root / path).read_bytes()
                except OSError:
                    raw = None
                if raw is not None and hashlib.sha256(raw).hexdigest() == self.hashes.get(path):
                    lines = raw.decode("utf-8", errors="replace").splitlines()
            self.cache[path] = lines
        lines = self.cache[path]
        return lines[number - 1] if 0 < number <= len(lines) else ""


def is_construction(line: str, name: str) -> bool:
    """True, wenn X in der Zeile nur als `new X` und nie als eigener Aufruf X(...) steht."""
    leaf = re.escape(name)
    created = re.compile(r"\bnew\s+(?:\w+\s*\.\s*)*" + leaf + r"(?=\s*(?:[({\[]|$))")
    if not created.search(line):
        return False
    return not re.search(r"\b" + leaf + r"\s*\(", created.sub("", line))


def repair_constructions(conn, project, sources):
    """(zu löschende Kanten-IDs, Ersatzkanten) für falsch geratene Konstruktionen."""
    types: dict[str, list[int]] = {}
    ctors: dict[int, list[int]] = {}
    by_qn = {}
    for node, name, qn in conn.execute(
            "SELECT id, name, qualified_name FROM nodes WHERE project=? AND file_path LIKE '%.cs'"
            f" AND label IN ({','.join('?' * len(TYPES))})", (project, *sorted(TYPES))):
        types.setdefault(name, []).append(node)
        by_qn[qn] = node
    for node, name, qn in conn.execute(
            "SELECT id, name, qualified_name FROM nodes WHERE project=?"
            " AND file_path LIKE '%.cs' AND label='Method'", (project,)):
        owner_qn = qn.rpartition(".")[0]
        if owner_qn in by_qn and owner_qn.rpartition(".")[2] == name:
            ctors.setdefault(by_qn[owner_qn], []).append(node)
    ctor_nodes = {node for nodes in ctors.values() for node in nodes}

    drop, add = [], []
    for edge, source, path, target, name, label, raw in conn.execute(
            "SELECT e.id, e.source_id, s.file_path, t.id, t.name, t.label, e.properties"
            " FROM edges e JOIN nodes s ON s.id=e.source_id JOIN nodes t ON t.id=e.target_id"
            " WHERE e.project=? AND e.type='CALLS' AND s.file_path LIKE '%.cs'", (project,)):
        props = json.loads(raw or "{}")
        if props.get("strategy") not in GUESSED or label in TYPES or target in ctor_nodes:
            continue
        if props.get("callee", "").rpartition(".")[2] != name:
            continue
        if not is_construction(sources.line(path, int(props.get("line") or 0)), name):
            continue
        drop.append(edge)
        if len(types.get(name, [])) == 1:
            owner = types[name][0]
            owned = ctors.get(owner, [])
            props.update(strategy=REPAIRED, confidence=0.9)
            add.append((source, owned[0] if len(owned) == 1 else owner, json.dumps(props, sort_keys=True)))
    return drop, add


def test_methods(conn, project):
    tests = set()
    for node, path, raw in conn.execute(
            "SELECT id, file_path, properties FROM nodes WHERE project=? AND label='Method'"
            " AND file_path LIKE '%.cs'", (project,)):
        attributes = json.loads(raw or "{}").get("decorators") or []
        if is_test_path(path) and any(attribute_name(a) in TEST_ATTRIBUTES for a in attributes):
            tests.add(node)
    return tests


def unmarked_test_classes(conn, project, tests):
    return sorted({owner for owner, method, raw in conn.execute(
        "SELECT e.source_id, e.target_id, o.properties FROM edges e JOIN nodes o ON o.id=e.source_id"
        " WHERE e.project=? AND e.type='DEFINES_METHOD' AND o.label='Class'", (project,))
        if method in tests and not json.loads(raw or "{}").get("is_test")})


def test_targets(conn, project, tests):
    """Soll-Menge (Testmethode, Spielcode-Symbol) aus den Aufrufkanten."""
    wanted = set()
    for source, target, path, raw in conn.execute(
            "SELECT e.source_id, e.target_id, t.file_path, e.properties FROM edges e"
            " JOIN nodes t ON t.id=e.target_id WHERE e.project=? AND e.type='CALLS'"
            " AND t.file_path LIKE '%.cs' AND t.label IN ('Method','Function','Class')", (project,)):
        if source not in tests or is_test_path(path):
            continue
        if float(json.loads(raw or "{}").get("confidence") or 0) >= MIN_CONFIDENCE:
            wanted.add((source, target))
    return wanted


def improve(conn, project, apply=True):
    """Alle Schritte in einer Transaktion; ohne apply wird sie zurückgerollt."""
    insert = ("INSERT OR IGNORE INTO edges (project, source_id, target_id, type, properties)"
              " VALUES (?, ?, ?, ?, ?)")
    try:
        drop, add = repair_constructions(conn, project, Sources(conn, project))
        conn.executemany("DELETE FROM edges WHERE id=?", [(e,) for e in drop])
        conn.executemany(insert, [(project, s, t, "CALLS", p) for s, t, p in add])

        # Erst nach dem Umhängen: reparierte Konstruktionen zählen als Testziel.
        tests = test_methods(conn, project)
        classes = unmarked_test_classes(conn, project, tests)
        conn.executemany("UPDATE nodes SET properties=json_set(coalesce(properties, '{}'), '$.is_test', json('true')) WHERE id=?",
                         [(n,) for n in classes])
        wanted = test_targets(conn, project, tests)
        existing = {(s, t): (e, json.loads(p or "{}").get("strategy")) for e, s, t, p in conn.execute(
            "SELECT id, source_id, target_id, properties FROM edges WHERE project=? AND type='TESTS'",
            (project,))}
        missing = sorted(wanted - existing.keys())
        obsolete = [e for pair, (e, strategy) in existing.items()
                    if strategy == DERIVED and pair not in wanted]
        conn.executemany("DELETE FROM edges WHERE id=?", [(e,) for e in obsolete])
        derived = json.dumps({"strategy": DERIVED})
        conn.executemany(insert, [(project, s, t, "TESTS", derived) for s, t in missing])
        if apply:
            conn.commit()
    finally:
        conn.rollback()
    return {"false_new_removed": len(drop), "new_retargeted": len(add),
            "tests_added": len(missing), "tests_obsolete": len(obsolete), "test_classes_marked": len(classes)}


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
        print(json.dumps(improve(conn, args.project, args.apply), sort_keys=True))
        return 0
    except sqlite3.Error as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
