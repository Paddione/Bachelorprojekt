# Behavior: Commit- und Branch-Konventionen

## Branch-Naming
- Features: `feature/<slug>`
- Bug-Fixes: `fix/<slug>`
- Wartung/Chores: `chore/<slug>`

## Commit-Messages
Conventional-Commits-Format: `type(scope): kurze Beschreibung`

Types: `feat`, `fix`, `chore`, `docs`, `refactor`, `test`, `ci`

Keine `Co-Authored-By`-Zeilen.

## Merge

Squash-Merge über `python3 ~/scripts/agent-workspace.py land` (siehe [`landing.md`](landing.md)).

## WalkyTalky-Form (Voice)

Gates selbst unverändert — nur die Vermittlung ändert sich: `commit-msg`-Fehler
(z.B. falscher Scope) in WalkyTalky-Sessions als gesprochene Kurzfrage mit
Fix-Buttons fassen (korrekten Scope übernehmen / selbst formulieren). Beitragsregeln
werden nicht aufgeweicht; Bypass bleibt Eigner-Entscheidung.
