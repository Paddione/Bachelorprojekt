"""Eigene Graph-Schritte eines Repos: `tools/graph/steps.json`.

Ein Repo kann Schritte anmelden, die nach jedem Index vor dem Receipt laufen und die das Audit
nachmisst. Ausgeführt wird Code aus dem Checkout, deshalb nur für Repos, die in der Projektliste
des Graphen (graph_projects.py) als aktiv stehen. Ohne Liste oder ohne Anmeldung passiert nichts.

steps.json:
  {"version": 1, "steps": [{"name": "…", "script": "datei.py", "args": [...], "audit_args": [...]}]}
Platzhalter in den Argumenten: {db}, {project}. Jeder Schritt gibt ein JSON-Objekt aus:
  args        beliebiger Bericht; "error" = gescheitert, "skipped" = nichts zu tun
  audit_args  {"findings": {"<name>": <zahl>}, "notes": {...}}; ohne "findings" gilt er als nicht messbar
"""
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

MANIFEST = "tools/graph/steps.json"
TIMEOUT = 120


def active_roots():
    """Checkouts, deren Schritte laufen dürfen."""
    source = Path(os.environ.get("CBM_PROJECT_LIST") or Path.home() / "scripts/graph_projects.py")
    if not source.is_file():
        return set()
    spec = importlib.util.spec_from_file_location("cbm_project_list", source)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return {p.root(Path.home()).resolve() for p in module.active()}


def project_root(db, project):
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    try:
        row = conn.execute("SELECT root_path FROM projects WHERE name=?", (project,)).fetchone()
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()
    return Path(row[0]).resolve() if row and row[0] else None


def load(db, project):
    """[(Schritt, Ordner)] des Repos hinter dem Projekt; leer, wenn es keine anmelden darf oder will."""
    root = project_root(db, project)
    if root is None or not (root / MANIFEST).is_file() or root not in active_roots():
        return []
    folder = (root / MANIFEST).parent
    data = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError(f"{MANIFEST}: version 1 erwartet")
    steps = []
    for entry in data["steps"]:
        script = (folder / entry["script"]).resolve()
        if folder.resolve() not in script.parents or not script.is_file():
            raise ValueError(f"{MANIFEST}: {entry['script']} liegt nicht in {folder}")
        steps.append((entry, script))
    return steps


def run(entry, script, key, db, project):
    args = [a.replace("{db}", str(db)).replace("{project}", project) for a in entry[key]]
    try:
        done = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, timeout=TIMEOUT)
        result = json.loads(done.stdout)
        return result if isinstance(result, dict) else {"error": "kein JSON-Objekt"}
    except subprocess.TimeoutExpired:
        return {"error": "timeout"}
    except ValueError:
        return {"error": done.stderr.strip()[-300:] or f"exit {done.returncode}"}


def run_all(key, db, project):
    """{Name: Ergebnis} in der angemeldeten Reihenfolge. Ein kaputtes Manifest ist ein Fehler, kein Leerlauf."""
    try:
        steps = load(db, project)
    except Exception as exc:  # noqa: BLE001 - fremde Datei, der Index-Lauf darf daran nicht sterben
        return {"steps": {"error": f"{type(exc).__name__}: {exc}"}}
    return {entry["name"]: run(entry, script, key, db, project) for entry, script in steps}
