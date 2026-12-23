# AGENTS.md — Leading Agent Reference & Architecture SSOT

> **SSOT:** This file is the primary repository guidance, architecture SSOT, and operational reference for all agent sessions (Claude Code, OpenCode, Antigravity). Tool-specific guidance and mirrors (such as `CLAUDE.md` and `GEMINI.md`) reference this document as the leading authority.

Auto-loaded by opencode from the repo root; referenced by `.opencode/prompts/orchestrator.md` and `CLAUDE.md`. Maschinenlesbarer Einstiegsindex: [`llms.txt`](llms.txt). On-demand reference: [`docs/agent-guide/reference.md`](docs/agent-guide/reference.md) (quality gates, services, manifests); runtimes: [`docs/agent-guide/registry/runtimes.md`](docs/agent-guide/registry/runtimes.md).

## Agent Routing

SSOT `.opencode/agent-models.jsonc`; Claude Code domain agents: `.claude/agents/*.md` (`.agents/agents` symlink).

### Domain Agents & MCP Mappings (Claude Code & Shared)

| Signals | Agent | MCP-Primär (Claude Code) |
|---------|-------|--------------------------|
| `fleet/`, `prod*/`, manifest, kustomize, overlay, Taskfile, `ENV=`, `environments/`, deploy, `workspace:setup`, SealedSecret, OIDC client, DSGVO, credentials, rotate, certificate, secret | `bp-build` | `mcp-kubernetes` (localhost:18080) — nur Status-Checks (Claude-Code-only) |
| pod, logs, status, restart, crash, health, kubectl, "what's wrong", "why is X failing", "is X running", `llm:`, GPU, Ollama, model, database, PostgreSQL, psql, schema, query, timeline | `bp-run` | `mcp-kubernetes` (localhost:18080) — Claude-Code-only SSE server, see `mcp-tool-guide.md`; `mcp-postgres` (localhost:13001, **devmesh**-DB seit T900191, nur mentolder-Brand-Daten) |
| pytest/Playwright, `FA-*`, Astro, Svelte, component, homepage, kore, mentolder brand, CSS, UI, frontend, design | `bp-ship` | — |

> **MCP-Registry & Gateway-SSOT (T002300/T002592):** Interaktive Harnesses beziehen MCP-Backends ausschließlich über den User-Scope-Gateway `fleet-workspace` (`~/agentic-resources/runtimes/mcp-servers.json`). `docs/agent-guide/registry/mcp.yaml` führt Cluster-Metadaten und `llama.cpp`-Stdio (`scripts/llm/mcp-servers.json`); `task mcp:sync` hält Projekt-Overlays `.mcp.json` und `.opencode/opencode.jsonc` frei von Hub-Duplikaten. `docs/agent-guide/registry/capabilities.yaml` ist SSOT für Auswahl/Nutzung. Siehe [`.claude/skills/references/mcp-tool-guide.md`](.claude/skills/references/mcp-tool-guide.md).
> The opencode runtime registers no project-level MCP servers (all interactive MCP servers route through user-scope fleet-workspace).
> **gh-axi (T004612):** Bevorzugt für Anzeige. Für maschinelles Parsen (`--json`, `-q`, `--jq`), Polling (`pr checks`) und Mutationen (`pr merge`, `gh api`) immer `gh` direkt verwenden. Siehe [`.claude/skills/references/gh-axi.md`](.claude/skills/references/gh-axi.md).

**Before dispatching any domain agent, inject active plan context & curated toolset:**
```bash
context=$(bash scripts/plan-context.sh <full-role-name>)
[ -n "$context" ] && prompt="<active-plans>\n${context}\n</active-plans>\n\n${task_prompt}"
tools=$(bash scripts/toolset-context.sh <full-role-name>) || { echo "toolset-context failed — not dispatching" >&2; exit 1; }
[ -n "$tools" ] && prompt="<toolset>\n${tools}\n</toolset>\n\n${prompt}"
```
`<role>` muss ein voller Rollenname sein (`bp-build`/`bp-run`/`bp-ship`/`orchestrator`, SSOT `scripts/toolset/lib/roles.mjs`); `toolset-context.sh` ist fail-closed (Exit ≠ 0 bei ungültiger Rolle) — bei Exit ≠ 0 **nicht** ohne Block dispatchen (T900980). Aufgabenbezogener Kontext (Code-Symbole aus dem Graph-Index, Pläne/Bugs/PRs, per bge-Rerank empfohlene Werkzeuge) kommt über **devflow-mcp** `context_for_task(task, role)` (der `plan_stage`-Ticket-Pfad entfiel mit dem Retirement — Pläne werden per Commit+Push gestagt). Nach Planerstellung: `bash scripts/vda.sh frontmatter <plan-file>`. Cross-cutting requests verbleiben beim Haupt-Orchestrator.

### Session Model & Delegation (T002153)

Main loop: user's default model (or Opus in Claude Code). `bp-run`/`bp-ship` → `sonnet`; `bp-build` → `opus`; ad-hoc subagents: explicit model ([provisioning](.claude/skills/references/subagent-provisioning.md)). Context budget: bulk reads → condensing subagent; on compact preserve objective/plan/files/tests/decisions/blockers/next action.

## Core Commands & Task Oracle

Never look up or hardcode task commands:
```bash
bash scripts/vda.sh oracle '<goal in plain English>'   # --dry-run/-n, --json, --quiet/-q for scripts
```

```bash
task workspace:deploy ENV=mentolder              # Prod deploy (mentolder live; korczewski-Workspace frozen per T002479)
task test:changed                                # Smart test selection (pre-commit gate)
task workspace:validate                          # Kustomize dry-run
```

## Workflow Rules

- **Branching & PRs**: Branches `feature/*`, `fix/*`, `chore/*`, `docs/*`; PRs → squash-merge (`preflight-pr-scope.sh` enforces worktrees). Abschluss eines Worktree-Zweigs in einem Aufruf: `python3 ~/scripts/agent-workspace.py land` (`repo.yaml` `land: pr-squash`; Exit 3 = PR wartet auf Checks, erneut aufrufen). Direct push to `main` is allowed without asking once local checks (`task test:changed`) and `pre-push` pass, no force, no hook bypass; it triggers the prod pipeline, CI failures go to the dotfiles CI watchdog.
- **dev-flow**: `dev-flow-plan` → `dev-flow-execute` (Chores: `dev-flow-chore`); a staged plan is executed by `dev-flow-execute` (locally optional: `scripts/llm/plan-runner.mjs`).
- **CI Gate vor PR**: `task test:changed` + `task freshness:check` + `task workspace:validate`.
- **Merge = Abschluss (T001092)**: Green auto-merge to `main` closes the work — no ticket to close anymore (retired 2026-10-14). Prod deploy is decoupled push-based.
- **Deliverable-Check vor manuellem done/shipped (M10, T002506)**: Bei manuellen Closures (Epics über mehrere PRs) vor dem Setzen auf done/shipped prüfen, dass alle Deliverable-Dateien auf `origin/main` existieren (`git ls-tree -r --name-only origin/main | grep -qxF <pfad>`).
- **Bug-Triage-Konvention**: Jeder nach-Merge entdeckte Fehler wird als GitHub-Issue erfasst (Titel + Reproducer + betroffene Version) — kein stiller `fix()`-Commit ohne Referenz. Die CFR-Messung via Ticket-DB entfiel mit dem Retirement (2026-10-14).
- **CI-Rot-Intake per Auto-Resolve (einzige Rot-Intake-Konvention, T900759)**: Rot auf `main` wird sofort als GitHub-Issue (Label `ci`, Titel `CI-Rot auf main: <workflow> @ <short-sha> (...)`) angelegt — per `bash scripts/ci-red-intake.sh intake --sha <sha> --workflow <name>` (Dedupe: gleiche SHA kommentiert das offene Issue statt Duplikat). Bei grünem Beleg-Run schließt `bash scripts/ci-red-intake.sh resolve --sha <sha>` das Issue mit Beleg-Kommentar (Run-URL + Head-SHA). Flake-Rot hinterlässt damit kein offenes Issue, Dauer-Rot ist sofort sichtbar. Manuelle Funde außerhalb CI bleiben per Sofort-Erfassung (Bug-Triage-Konvention oben) abgedeckt.
- **Mess-Konvention (T002717)**: Wer eine Messung als Entscheidungsgrundlage in ein GitHub-Issue schreibt, notiert den ausführbaren Befehl mit Suchmuster und Commit-Stand (`PRE=<sha>`) im Code-Block. Redaktioneller Hinweis.
- **PowerShell-Skripte (.ps1, T002495-M7)**: ASCII-Pflicht (kein BOM), Parser-Check vor Commit, `-Encoding ASCII` für generierte `.conf`-Dateien. Siehe [`scripts/llm/CLAUDE.md`](scripts/llm/CLAUDE.md).

## Project Overview

**Workspace MVP** — Kubernetes-based self-hosted collaboration platform for small teams (bachelor thesis). Services: [`docs/agent-guide/reference.md`](docs/agent-guide/reference.md). Prerequisites: Docker, kubectl, `task` (go-task). `k3d` binary is no longer needed/used (T900120).

## Architecture & Cluster Topology

- **mentolder (BRAND — eigenstaendig)**: eigenes Repo, eigene Infra; nutzt nichts
  mehr von hier. E2E/Probes laufen teils noch gegen mentolder-Hosts
  (Quarantaene-Regeln in `e2e.yml` beachten).
- **korczewski (BRAND — FROZEN per T002479)**: Prod-Verdrahtung
  (`flux-website-korczewski`, `flux-korczewski-auth`) bleibt `suspend: true`,
  kein Go-live, keine Skalierung. Massagepraxis: massage nur lokal auf devmesh
  (`massage.devmesh.korczewski.de`); DBs via zentrales `shared-db`.
- **Contexts**: `devmesh` (live), `k3s-dev` (lokal), `k3d-gpu-serving` (GPU-Node,
  derzeit unerreichbar). Tot: `fleet` (abgebaut 2026-10-22), `mentolder`,
  `korczewski`, `k3s-1`, `hetzner`.
- Manifests/overlays/GitOps: [`docs/agent-guide/reference.md`](docs/agent-guide/reference.md).

## CI/CD, Testing Standards & Image Exclusions

GitHub Actions (`.github/workflows/ci.yml`) runs on PRs. Tests verify **command output** (T002448-M4); runner `bash scripts/pytest-run.sh` (pytest, `tests/py/`; BATS deinstalliert seit T901392). Inventory check re-runs `task test:inventory`. Release notes: `bash scripts/vda.sh release-notes generate` (publish `publish-github` / `publish-changelog`).
`:latest` digest-pinning exemptions: Website, Brett, Mediaviewer-Widget, Mentolder-Web, Downloads, Brain, Studio, Talk-Transcriber, SDLC-Console, MCP-Node, Repo-Sync, Dev-Shell.

## Critical Footguns (must-know)

- Full reference: [`docs/superpowers/references/gotchas-footguns.md`](docs/superpowers/references/gotchas-footguns.md).
- `scripts/env-resolve.sh` must be sourced, never executed directly.
- `tickets.ticket_plans` entfiel mit dem Retirement (2026-10-14) — kein `SELECT` mehr dorthin.
- Pre-commit hooks block main checkout when another agent holds a lock → use worktrees.
- `components/website/` is strictly `pnpm` (never `npm install` there); Root uses `npm`.
- `git-crypt` unlock without keyfile uses `gpg.program`; under WSL point to Windows `gpg.exe`. See `docs/runbooks/git-crypt-key-distribution.md`.
- Missing credential: follow `docs/runbooks/credentials-finden.md` (fixed lookup order, never print or invent values, stop and ask if nothing is found).
- After modifying manifests, run `./tests/runner.sh local <TEST-ID>`.

## Agent Coordination & Locks

```bash
python3 ~/scripts/agent-workspace.py create --repo Bachelorprojekt <branch>   # Worktree + Lock
python3 ~/scripts/agent-workspace.py lock list                                # wer arbeitet woran
python3 ~/scripts/agent-workspace.py land                                     # Abschluss, löst den Lock
```
Session messaging: `bash scripts/agent-msg.sh read --unread`. Overview: `bash scripts/worktree-list.sh [--json]`. The guard blocks direct calls of `agent-lock.sh` and `worktree-create.sh` in agent sessions; never release a foreign lock.

## Escalation (when subagent is stuck)

```bash
bash scripts/agent-escalate.sh --agent "bp-<role>" --reason "<what>" --tried "<attempt>" --needs "<unblock>"
```

## Code Discovery

Route recall by query type ([recall-routing](docs/brain/recall-routing.md)): known symbol → K3 graph; semantic question → K1 embeddings; doctrine/process → authored `docs/`. Fallback K1 → K3 → K4; grep/glob only for literals, errors, config values.

## Staged Plans & Dev Experience

Plans live in `.agents/plans/<slug>/` (`tasks.md` + `tasks.d/` partials): staged by `dev-flow-plan`, tracked by branch/PR, executed by `dev-flow-execute`. Purpose in German; tasks as checklists with gates. Merged plans are deleted (record survives in git history).

## Interaction Contract

**Run the assignment to its end.** Carry the assigned task through to its own
logical completion — including verification, commit and pull request where the
assignment covers them — and only then return control. Never make continuation
conditional on user confirmation for a step you recommended yourself. Never
start a new task or pull a new issue without being asked.

**Stop only on these four triggers:**
1. **Destructive or irreversible** — force-push, prod deploy, secret rotation, DB drop.
2. **Genuine fork** — two viable designs change outcome, no prior art (T002829).
3. **Blocked** — missing creds, unreachable service. Follow `.claude/lib/behaviors/escalation-protocol.md`.
4. **Cost above threshold** — long GPU jobs, large subagent fan-outs.

Everything else is reversible: act — deliver the divisible part regardless,
return only the blocked remainder.

**Ask so the answer is one keystroke.** Finite-answer questions go through
`AskUserQuestion` (Claude Code) or `question` (opencode, agy); otherwise
numbered Markdown options with the recommendation first, never free prose.

**Status footer** — once, at end of finished thread:

```
STATUS: <what happened>
RUNNING: <background work or "none">
BLOCKED: <blockers or "none">
NEXT: <next concrete action or "none">
```

**Footer self-check (PFLICHT):** the footer is a decision, not a decoration —
analyze the four values immediately after writing them:
- `BLOCKED` non-none → propose the recommended fix PLUS 3 alternatives as
  clickable multiple choice (one-keystroke tools above, recommendation first);
  no response within 2 min → execute the recommendation.
- `BLOCKED` none and `NEXT` a clear single direction → announce the
  recommendation, wait 10 s for objection, then auto-run it.

## WalkyTalky-Profil

Opt-in-Profil für Voice-Sessions. Aktivierung jederzeit per Hotkey ODER
Signalwort, explizites Opt-in (keine Heuristik), jederzeit umschaltbar zurück
zum Vollvertrag. Der Vollvertrag oben (Heads-down-Verhalten) bleibt unverändert;
dieses Profil ändert nur die Vermittlung.

Antwort-Stil: kurz und gesprochen — erst der Inhalt in einem Satz, dann
Buttons oder Frage. Keine Textblöcke vorlesen.

Footer-Karte: alle 4 Werte bleiben (STATUS:/RUNNING:/BLOCKED:/NEXT:), Darstellung
als kompakte Karte mit 2 Aktions-Buttons statt Textblock — „Weiter"
(empfohlene NEXT-Aktion ausführen), „Details" (Volltext aufklappen).

Fragen: max. 3–4 Optionen, Empfehlung als Option 1 mit `(Recommended)`-Präfix,
Fristen und Auto-Run wie im Vollvertrag.

Hook-/Gate-Fehler werden als gesprochene Kurzfrage mit Fix-Buttons vermittelt
(siehe `.claude/lib/behaviors/commit-conventions.md`,
`.claude/lib/behaviors/landing.md`,
`.claude/lib/behaviors/escalation-protocol.md`).

Normativ für Modale und progressives Disclosure ist
[`docs/agent-guide/visual-accessibility.md`](docs/agent-guide/visual-accessibility.md)
(§1 Modale, §2 Disclosure) — hier wird nichts neu definiert.

## Reference Sections (read on-demand, do not frontload)

<details>
<summary>Skill Dispatch Protocol (read when routing skills to agents)</summary>

- Claude Code: Skill mit `agent:` → `background-agents.ts` (`delegate` read-only, `task` write-capable); ohne `agent:` inline. Map: `dev-flow-e2e`→ship, `incident-response`→run, `infra-ops`→build, `database-specialist`→run, `security-specialist`→build, `website-specialist`/`web-audit`→ship.
- opencode: `dev-flow-*` = Shared Sources wie Claude Code (T014086, ex-T013724-Dualnamen); Domain-Skills via Agent-Routing (`deny` in `opencode.jsonc`); `sdlc-autopilot` (opencode-only): dev-flow-plan → dev-flow-execute (der `ticket-triage`-Einstieg entfiel mit dem Ticket-Retirement 2026-10-14). agy folgt dem opencode-Pfad.
</details>

## Shared skill doctrine (agentic-resources)

Die geteilten Skills (`dev-flow-*`, `git-workflow`, alle `domains/`-Packs)
leben in [agentic-resources](../agentic-resources) (Ordner im privaten dotfiles-Repo) und sind hierher
verlinkt (`scripts/agent-skills/link-from-repo.py`; Registry-SSOT
`docs/agent-guide/registry/skills.yaml` + dortige `registry.json`). Geteilte
Doktrin (Layer-Modell, Skill-Konventionen, Consumer-Vertrag, Workflow-Lifecycle):
[`../agentic-resources/AGENTS.md`](../agentic-resources/AGENTS.md) plus
[`CLAUDE.md`](../agentic-resources/CLAUDE.md) für Claude-Hinweise. Diese Datei
bleibt für Repo-Spezifika (Topologie, Brands, MCP, Guards) führend; im
Zweifelsfall gilt hier die repo-spezifische Regel.
