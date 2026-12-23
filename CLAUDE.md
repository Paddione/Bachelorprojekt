# CLAUDE.md

@AGENTS.md

`AGENTS.md` ist die SSOT für Architektur, Workflow, Interaction Contract und Footguns. Hier steht nur, was allein für Claude Code gilt oder dort fehlt.

## Claude Code

- **Domain agents** `bp-build`, `bp-run`, `bp-ship` (`.claude/agents/`, signals in `AGENTS.md` → „Agent Routing") are an offer for parallel or context-heavy work, dispatched via the `Agent` tool. Do small or connected work yourself. Before dispatching, inject plan context and toolset as described there.
- **MCP**: everything runs through the hub `fleet-workspace`. `mcp-postgres` holds devmesh data for the mentolder brand only. Usage: [`.claude/skills/references/mcp-tool-guide.md`](.claude/skills/references/mcp-tool-guide.md).
- **Workflow**: features and fixes via `dev-flow-plan` → `dev-flow-execute`, maintenance via `dev-flow-chore`, finish with `agent-workspace.py land`.
- **Freeze**: korczewski stays suspended per T002479; massage nur lokal auf devmesh (`massage.devmesh.korczewski.de`).
- **Tests** check command output and semantics, not source text (T002448-M4).

## Image Exclusions

`:latest` permitted for: Website, Brett, Docs, Videovault, Mediaviewer-Widget, Mentolder-Web, Downloads, Brain, Studio, Talk-Transcriber, SDLC-Console (`website-sdlc`), MCP-Node (`mcp-node`), Repo-Sync (`repo-sync`), Dev-Shell (`dev-shell`).

### Mess-Konvention [T002717]

**Wer eine Messung als Entscheidungsgrundlage in ein Ticket schreibt, notiert den ausführbaren Befehl mit, der sie erzeugt hat.** Ohne ihn ist die Zahl kein Beleg, sondern eine Behauptung — und der Zweck des Festhaltens („damit die Analyse nicht wiederholt werden muss") ist verfehlt, weil genau die Wiederholung unmöglich wird.

**Das fehlende Stück ist das Suchmuster, nicht die Methode.** Ein Metadaten-Block ohne das konkrete Suchmuster dokumentiert die Sorgfalt, nicht die reproduzierbare Messung. Konkret gehört in die Beschreibung ein Code-Block mit dem ausführbaren Befehl und dem Commit-Stand:

```bash
# Stand, gegen den gemessen wurde — sonst ist die Zahl später nicht nachstellbar
PRE=6a6d4c302c1afcb4a12a6c0b7c2401505f5fd602
git grep -F -l 'Taskfile.' "$PRE" -- . ':!docs/superpowers/plans' | wc -l
```

**Redaktioneller Hinweis, kein automatisierter Guard** — dieselbe Klasse wie der Deliverable-Check (M10, T002506). Maschinell geprüft wird ausschließlich, dass diese Regel im Repo steht (`tests/py/spec/native_ported/spec/agent-skills/test_messung_mit_befehl.py`).
