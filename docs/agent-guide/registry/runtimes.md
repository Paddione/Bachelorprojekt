# OpenCode / Orchestrator Runtimes

Moved from `AGENTS.md` (C1b diet, T900560) — read on-demand, do not frontload.

SSOT `.opencode/agent-models.jsonc`; Claude Code domain agents: `.claude/agents/*.md` (`.agents/agents` symlink).

| Agent | Model | Use case |
|-------|-------|----------|
| `orchestrator` | `opencode-go/muse-spark-1.3-contributor` (1M ctx, Slim orchestrator, write) | Primary — plans on Muse Spark via Go; dispatches `local-nvfp4`/:1921, `local`/:1919 + `vllm-4b`/:8123 workers [T900929] |
| `qwen4-nvfp4` | `qwen4-freetoken/Qwen4-35B-A3B-NVFP4` (131072 NVFP4 KV, DFlash 2, Vision, primary, write) | Direct agentic engineering primary on FreeToken `:1921` (`reasoning high`, `temperature 0.6`, `top_p 0.95`) |
| `local-nvfp4` | `qwen4-freetoken/Qwen4-35B-A3B-NVFP4` (131072 NVFP4 KV, DFlash 2, Vision, subagent, write) | Dispatchable local worker on FreeToken `:1921` (`reasoning low`, single slot queued, `budget_tokens` per packet) |
| `local` | `qwen4-local/qwen4-35b-a3b-abliterated` (131072 served KV, llama.cpp :1919, MTP + Vision) | Higher-capability local subagent; `write=deny`, `edit=allow`; sequential, `budget_tokens` per packet |
| `exe-muse` | `opencode-go/muse-spark-1.3-contributor` (1M ctx, subagent, write; chat rail, auth.json) | Execution worker for oversized/under-specified work; dispatched by `orchestrator`/bp-* primaries |
| `bp-build` | `qwen4-local/qwen4-35b-a3b-abliterated` (131072, primary, write) | Build-Primary: Manifeste, Overlays, Taskfile, Secrets [T900858] |
| `bp-run` | `qwen4-local/qwen4-35b-a3b-abliterated` (131072, primary, write) | Run-Primary: Live-Ops via task workspace:*/kubectl, Postgres-Reads [T900858] |
| `bp-ship` | `opencode-go/muse-spark-1.3-contributor` (1M ctx, primary, write; chat rail, auth.json) | Ship-Primary: BATS/Playwright, Website, Test-Inventar [T900858] |
| `reviewer` | `qwen4-local/qwen4-35b-a3b-abliterated` (subagent, read-only) | Review-Rolle (read/grep/tests); Edits wendet der Orchestrator an [T900074] |
| `plan-worker-self` | `qwen4-local/qwen4-35b-a3b-abliterated` (primary, write; :1919) | plan-runner-Fallback wenn alle Worker-Slots belegt und `:1919` erreichbar; ein Partial in einem Lauf [T900504, T016656] |
| `plan-worker-muse` | `opencode-go/muse-spark-1.3-contributor` (primary, write) | plan-runner-Cloud-Track via `dispatch_cloud` (`--cloud-slots`, Default 1); der Direkt-Track braucht keinen Agenten (In-Process-Worker gegen vLLM :8123) [T016656] |
| `explore` / `general` | built-in | Read-only exploration / research |

Dispatch: `task local-nvfp4` (`:1921` FreeToken NVFP4) oder `task local` (`:1919` llama.cpp) für lokale Implementation + `task exe-muse` für Cloud-Eskalation (T900751). SSOT `.opencode/agent-models.jsonc`; Historie `docs/agent-guide/registry/retired.md`.
