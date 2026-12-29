#!/usr/bin/env python3
"""cbm-graph-audit.py — Befunde im Code-Graph eines Projekts zählen (nur lesend).

Prüft Struktur (hängende Kanten, fehlende Dateien, Alt-Labels), die eigenen Graph-Schritte
des Repos (cbm_repo_steps.py), Attribut-Labels, eindeutige Doku-Verweise und die Bindung der Qwen-Vektoren an die Generation.
Eine Prüfung, die nicht laufen kann, zählt als Befund: unbekannt ist nicht sauber.

  --count   nur die Summe ausgeben (für health_probe)
Exit 0 = gemessen, 2 = nicht messbar.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cbm_repo_steps  # noqa: E402

CACHE = Path(os.environ.get("CBM_CACHE_DIR", str(Path.home() / ".local/state/codebase-memory-mcp")))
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
    kinds = "'Function','Method','Class','Interface','Section','Route','Feature'"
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
        repo_steps = pool.submit(cbm_repo_steps.run_all, "audit_args", db, project)
        scripts = pool.submit(step, "cbm-script-edges.py", *args)
        tidy = pool.submit(step, "cbm-graph-tidy.py", *args)
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
        try:
            findings.update(structure(conn, project))
            findings.update(vectors(conn, project, cache))
            sharp = conn.execute("SELECT 1 FROM file_hashes WHERE project=? AND rel_path LIKE '%.cs' LIMIT 1", (project,)).fetchone()
        finally:
            conn.close()
        repo_steps, scripts, tidy = repo_steps.result(), scripts.result(), tidy.result()
    notes = {}
    if "error" in tidy:
        findings["tidy_unavailable"] = 1
        notes["tidy"] = tidy["error"]
    findings.update({f"tidy_{k}": v for k, v in tidy.items() if isinstance(v, int)})
    for name, result in repo_steps.items():
        if not isinstance(result.get("findings"), dict):
            findings[f"{name}_unavailable"] = 1
            notes[name] = result.get("error") or result.get("skipped") or "keine findings"
            continue
        findings.update(result["findings"])
        notes.update(result.get("notes") or {})
    if sharp:
        reason = scripts.get("error") or scripts.get("skipped")
        if reason:
            findings["scripts_unavailable"] = 1
            notes["scripts"] = reason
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
