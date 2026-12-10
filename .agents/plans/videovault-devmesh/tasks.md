---
title: "videovault-devmesh — VideoVault im devmesh wieder in Betrieb (Goal videovault-devmesh-revival)"
domains: [infra, videovault]
status: active
goal: videovault-devmesh-revival
health_goals: [G-VV01]
file_locks: []
shared_changes: false
batch_id: null
parent_feature: null
depends_on_plans: []
---

# videovault-devmesh — Implementation Plan

Zweck: VideoVault läuft seit dem mentolder-Abriss (#7055) nirgends. Es kommt als Component
`dev-local/components/videovault` (Muster `dev-local/components/brain`) in das devmesh-Profil
`core` zurück: Deployment + Service + Uploads-PVC aus `k3d/`, devmesh-eigener oauth2-proxy
gegen `auth.${PROD_DOMAIN}`, Ingress `videovault.${DEVMESH_DOMAIN}`. Live vorhanden und
unverändert genutzt: `workspace-secrets` (`VIDEOVAULT_DB_PASSWORD`, `POCKET_ID_VIDEOVAULT_SECRET`),
DB/Rolle `videovault` auf `shared-db`, Pocket-ID-Client `videovault` mit devmesh-Callback.
Schema legt der Server beim Start selbst an (`server/migrate.ts`).

## File Structure

| Datei | Ist-Zeilen | Status |
|---|---|---|
| `dev-local/components/videovault/kustomization.yaml` | — | neu (Component, Ressourcen + Storage-Patch) |
| `dev-local/components/videovault/oauth2-proxy.yaml` | — | neu (devmesh-oauth2-proxy, Muster brain) |
| `dev-local/components/videovault/ingress.yaml` | — | neu |
| `dev-local/core/kustomization.yaml` | 257 | ändern (Component einhängen) |
| `tests/py/spec/devmesh/test_devmesh_dev_tools.py` | 65 | erweitern (Render-Test) |
| `components/VideoVault/server/test/globalSetup.ts` | 130 | ändern (Test-DB-Port per Env) |
| `components/VideoVault/vitest.server.config.ts` | 27 | ändern (Test-DB-Port per Env) |

## Partials

| id | file | role | target_files | depends_on |
|----|------|------|--------------|------------|
| p1 | tasks.d/p1-component.md | impl | `dev-local/components/videovault/*`, `dev-local/core/kustomization.yaml` |  |
| p2 | tasks.d/p2-server-tests.md | impl | `components/VideoVault/server/test/globalSetup.ts`, `components/VideoVault/vitest.server.config.ts` |  |
| p3 | tasks.d/p3-live-verify.md | verify | — | p1, p2 |
| p4 | tasks.d/p4-render-test.md | tests | `tests/py/spec/devmesh/test_devmesh_dev_tools.py` |  |

Reihenfolge der Ausführung: p4-Rot-Lauf zuerst, dann p1/p2, p3 nach Merge.

## Rot-Test (STRUCT2)

```bash
python3 -m pytest tests/py/spec/devmesh/test_devmesh_dev_tools.py -q -k videovault
```

expected: FAIL (kein `Deployment/videovault` im core-Render) — nach p2 grün.

## Finaler Verify-Task (STRUCT3, letzter Task)

```bash
task test:changed
task freshness:regenerate
task freshness:check
```

## Entscheidungen (Brainstorming)

1. Eigner (2026-12-10): devmesh statt Prod, Postgres + Uploads-PVC, Abnahme per Live-E2E.
2. k3d-Manifeste `videovault.yaml`/`videovault-uploads-pvc.yaml` werden referenziert, nicht kopiert; `k3d/oauth2-proxy-videovault.yaml` (localhost-Werte) bleibt k3d-only, devmesh bekommt eigene Proxy-Datei wie brain.
3. Deployment auf `storage=true`-Knoten pinnen (local-path RWO, Muster shared-db/pocket-id).
4. Live-E2E läuft per `kubectl port-forward` auf `svc/videovault` (umgeht nur den SSO-Login); Ingress/TLS/Login separat per curl belegt.
