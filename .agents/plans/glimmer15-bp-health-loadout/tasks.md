---
slug: glimmer15-bp-health-loadout
goal: glimmer15-bp-health-loadout
health_goals: [G-LLM01, G-LLM03]
branch: feature/glimmer15-bp-health-loadout
status: completed
---

# Plan: glimmer15-uncensored Loadout in Bachelorprojekt für G-LLM01/G-LLM03

## File Structure
- `scripts/llm/loadouts.json` (`glimmer15-uncensored` Eintrag auf `:1920`, `exclusiveGroup: chat-gpu`, `managed: external`, kanonisch serialisiert)
- `.agents/goals/glimmer15-bp-health-loadout/{GOAL,PROGRESS}.md`

## Tasks
1. `glimmer15-uncensored` über `scripts/llm-proxy/loadouts.mjs` (`writeLoadouts`) in `scripts/llm/loadouts.json` aufnehmen; betroffene Specs prüfen (`test_llm_obs_devmesh_primary.py`, `test_loadout_model_files_exist.py`, `test_loadouts_format.py`, `loadouts.test.mjs`).
2. `task llm:loadouts:check`, `task test:changed` und Live-Messung (`llm-stack-measure.sh server-availability` + `model-drift` == `0`) belegen.
3. Goal auf `100 %` setzen, committen und per `agent-workspace.py land` auf `main` landen.
