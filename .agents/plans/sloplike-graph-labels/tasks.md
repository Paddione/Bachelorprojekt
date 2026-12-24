---
title: "Sloplike-Graph: Labels und Zuordnung"
domains: [scripts, mcp]
status: active
goal: sloplike-graph-labels
health_goals: [G-K3SEM, G-K3FRESH]
---

# sloplike-graph-labels — Implementation Plan

Ziel: Die Nachbearbeitung des Code-Graphen korrigiert Labels, Typzugehörigkeit, geratene Python-Aufrufe und mehrdeutige Doku-Verweise. Das Audit misst jede Korrektur mit. Befunde und Kriterien stehen im Goal (dotfiles, `.agents/goals/sloplike-graph-labels/GOAL.md`).

## File Structure

- `scripts/mcp/cbm-graph-tidy.py` (neu): Schritt für alle Repos, Attribut-Label, doppelte `USAGE`-Kanten, eindeutige Doku-Verweise
- `scripts/mcp/cbm-normalize-kinds.py`: `Decorator` bleibt ein eigenes Label, ruft den neuen Schritt auf
- `scripts/mcp/cbm-normalize-watchdog.py`: `Decorator` zählt nicht mehr als Alt-Label
- `scripts/mcp/cbm-csharp-refs.cs`: gibt je Deklaration die Art aus (Zeile `K`)
- `scripts/mcp/cbm-csharp-semantic.py`: `csharp_kind`, `DEFINES` vom Typ auf Felder und Enum-Werte
- `scripts/mcp/cbm-csharp-edges.py`: Testklassen markieren
- `scripts/mcp/cbm-script-edges.py`: Re-Exporte auflösen, geratene Aufrufe umhängen
- `scripts/mcp/cbm-graph-audit.py`: neuen Schritt mitzählen
- `tests/py/spec/cbm/`: Verhaltenstests

## Task 1: Tests zuerst

- [ ] Tests für alle Schritte schreiben und `python3 -m pytest tests/py/spec/cbm -q` ausführen. Expected: FAIL, weil Schritt und Eigenschaften fehlen.

## Task 2: Schritt für alle Repos

- [ ] `cbm-graph-tidy.py` anlegen: Attribut-Knoten heißen `Decorator`; eine `USAGE`-Kante auf ein Attribut entfällt, wenn dieselbe Quelle per `DECORATES` darauf zeigt.
- [ ] Doku-Verweis mit Grund `ambiguous` wird zur `MENTIONS`-Kante, wenn unter versionierten und indizierten Dateien genau eine passt. Wird er später wieder mehrdeutig, kommt die Meldung zurück.

## Task 3: C#

- [ ] Roslyn liefert die Art jeder Deklaration, der Graph speichert sie als `csharp_kind` und verbindet Felder, Properties, Events und Enum-Werte mit ihrem Typ.
- [ ] Klassen mit Testmethode tragen `is_test`.

## Task 4: Python

- [ ] Geratene Aufrufe über Importe, Re-Exporte und Alias-Zuweisungen auflösen. Nur eindeutig gebundene Namen zählen; alles andere bleibt unverändert.

## Task 5: Audit und Abschluss

- [ ] Audit zählt den neuen Schritt mit. Lauf auf einer Kopie des Live-Graphen: zweiter Lauf ohne Befund.
- [ ] Verifizieren: `task test:changed`, `task freshness:regenerate`, `task freshness:check`.
