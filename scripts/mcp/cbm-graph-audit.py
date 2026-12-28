#!/usr/bin/env python3
"""cbm-graph-audit.py — Befunde im Code-Graph eines Projekts zählen (nur lesend).

Prüft Struktur (hängende Kanten, fehlende Dateien, Alt-Labels), C#-Bindungen gegen
Roslyn, abgeleitete TESTS-Kanten, Attribut-Labels, eindeutige Doku-Verweise und die Bindung der Qwen-Vektoren an die Generation.
Eine Prüfung, die nicht laufen kann, zählt als Befund: unbekannt ist nicht sauber.

  --count   nur die Summe ausgeben (für health_probe)
Exit 0 = gemessen, 2 = nicht messbar.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path.home() / ".cache/codebase-memory-mcp"
WILD = ("EnvVar", "Diagram", "DiagramElement", "Process", "Branch", "Type")


def step(script, *args):
    done = subprocess.run([sys.executable, str(HERE / script), *args], capture_output=True, text=True, timeout=110)
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {"error": done.stderr.strip()[-200:] or f"exit {done.returncode}"}


def structure(conn, project):
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]  # noqa: E731
    root = Path(one("SELECT root_path FROM projects WHERE name=?", project))
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "*.cs", "*.py"], capture_output=True, text=True, timeout=30)
    sources = {p for p in listed.stdout.split("\0") if p}
    indexed = {r[0] for r in conn.execute("SELECT file_path FROM nodes WHERE project=? AND label='File'", (project,))}
    return {
        "dangling_edges": one("SELECT COUNT(*) FROM edges WHERE project=? AND (source_id NOT IN (SELECT id FROM nodes)"
                              " OR target_id NOT IN (SELECT id FROM nodes))", project),
        "wild_labels": one(f"SELECT COUNT(*) FROM nodes WHERE project=? AND label IN ({','.join('?' * len(WILD))})", project, *WILD),
        "source_files_missing": len(sources - indexed),
        "cross_language_edges": one(
            "SELECT COUNT(*) FROM edges e JOIN nodes s ON s.id=e.source_id JOIN nodes t ON t.id=e.target_id"
            " WHERE e.project=? AND e.type IN ('CALLS','USAGE','WRITES','INHERITS')"
            " AND ((s.file_path LIKE '%.cs' AND t.file_path LIKE '%.py') OR (s.file_path LIKE '%.py' AND t.file_path LIKE '%.cs'"
            " AND coalesce(json_extract(e.properties,'$.strategy'),'') != 'unity_execute_method'))", project),
    }


def vectors(conn, project, cache):
    """Die Suche verwirft die Vektoren, sobald ein Knoten vom Schnappschuss abweicht."""
    directory = cache / "qwen3-embeddings" / project
    kinds = "'Function','Method','Class','Interface','Section','Route'"
    nodes = ("SELECT id, label, qualified_name, file_path, start_line, end_line, properties FROM {}.nodes"
             f" WHERE project=:p AND label IN ({kinds})")
    generation = conn.execute("SELECT indexed_at FROM projects WHERE name=?", (project,)).fetchone()[0]
    try:
        manifest = json.loads((directory / "embed-manifest.json").read_text(encoding="utf-8"))
        conn.execute("ATTACH ? AS snapshot", (f"file:{directory / 'graph-snapshot.db'}?mode=ro",))
        live, frozen = nodes.format("main"), nodes.format("snapshot")
        changed = sum(conn.execute(f"SELECT COUNT(*) FROM ({x} EXCEPT {y})", {"p": project}).fetchone()[0]
                      for x, y in ((live, frozen), (frozen, live)))
    except (OSError, ValueError, sqlite3.Error):
        return {"vectors_unavailable": 1}
    ok = manifest.get("status") == "complete" and (manifest.get("graph") or {}).get("indexed_at") == generation
    return {"vectors_stale": 0 if ok and not changed else 1}


def audit(project, cache):
    db = cache / f"{project}.db"
    if not db.is_file():
        raise FileNotFoundError(db)
    args = ("--db", str(db), "--project", project)
    findings = {}
    with ThreadPoolExecutor(4) as pool:
        semantic = pool.submit(step, "cbm-csharp-semantic.py", *args, "--check")
        derived = pool.submit(step, "cbm-csharp-edges.py", *args)
        scripts = pool.submit(step, "cbm-script-edges.py", *args)
        tidy = pool.submit(step, "cbm-graph-tidy.py", *args)
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
        try:
            findings.update(structure(conn, project))
            findings.update(vectors(conn, project, cache))
            sharp = conn.execute("SELECT 1 FROM file_hashes WHERE project=? AND rel_path LIKE '%.cs' LIMIT 1", (project,)).fetchone()
        finally:
            conn.close()
        semantic, derived, scripts, tidy = semantic.result(), derived.result(), scripts.result(), tidy.result()
    notes = {}
    if "error" in tidy:
        findings["tidy_unavailable"] = 1
        notes["tidy"] = tidy["error"]
    findings.update({f"tidy_{k}": v for k, v in tidy.items() if isinstance(v, int)})
    if sharp:
        for name, result in (("bindings", semantic), ("derived", derived), ("scripts", scripts)):
            reason = result.get("error") or result.get("skipped")
            if reason:
                findings[f"{name}_unavailable"] = 1
                notes[name] = reason
        findings.update({f"csharp_{k}": v for k, v in semantic.get("findings", {}).items()})
        findings["csharp_files_changed"] = semantic.get("files_changed", 0)
        findings["csharp_files_with_errors"] = semantic.get("files_with_errors", 0)
        # Nur Begründung, kein Befund: Liste bleibt in notes und wird nicht in die
        # Summe (--count) eingerechnet; die Zählung läuft über csharp_files_with_errors.
        # Einziger Konsument der notes ist das Nicht-Count-JSON selbst (Health-Probe
        # nutzt --count); die Liste ist JSON-serialisierbar.
        if isinstance(semantic.get("error_files"), list) and semantic["error_files"]:
            notes["csharp_error_files"] = semantic["error_files"]
        findings["csharp_targets_without_node"] = semantic.get("targets_without_node", 0)
        findings.update({f"derived_{k}": v for k, v in derived.items() if isinstance(v, int)})
        findings["script_edges_wrong"] = scripts.get("script_wrong", 0)
        findings["script_edges_retargetable"] = scripts.get("script_retargeted", 0)
    return {k: v for k, v in findings.items() if v}, notes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--count", action="store_true")
    args = parser.parse_args(argv)
    try:
        findings, notes = audit(args.project, args.cache)
    except (OSError, sqlite3.Error, subprocess.TimeoutExpired, TypeError) as exc:
        print(f"nicht messbar: {exc}", file=sys.stderr)
        return 2
    total = sum(findings.values())
    print(total if args.count else json.dumps({"total": total, "findings": findings, "notes": notes}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
