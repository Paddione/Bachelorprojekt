# Goal: videovault-devmesh-revival

health_probe: {"id":"G-VV01","title":"VideoVault im devmesh bereit","cmd":"kubectl --context devmesh -n workspace get deploy videovault -o jsonpath='{.status.readyReplicas}' 2>/dev/null | grep -qx 1 && echo 0 || echo 1","target":0}
plan_refs: [.agents/plans/videovault-devmesh/tasks.md]

## Objective
VideoVault läuft wieder dauerhaft unter `videovault.devmesh.korczewski.de` hinter oauth2-proxy/Pocket ID, mit Postgres-Persistenz und Uploads-PVC. Alle im README genannten Funktionen sind dort benutzbar und per Playwright-E2E gegen die Live-Instanz belegt.

## Ist-Befunde
- B1 Code: `components/VideoVault` (React/Vite-Client, Express-Server, Drizzle), Player-Paket `packages/videovault-player`; Manifeste `k3d/videovault.yaml`, `k3d/videovault-uploads-pvc.yaml`, `k3d/oauth2-proxy-videovault.yaml`.
- B2 `Build VideoVault` auf `main` grün (Run 46128105162, 2026-11-28).
- B3 Seit #7055 (2026-11-01, mentolder-Abriss) nirgends deployt: `videovault.mentolder.de` → 404, `videovault.korczewski.de` → TLS-Mismatch (Prod-DNS tot), devmesh `workspace` ohne videovault-Deployment.
- B4 devmesh-Manifeste kommen aus `dev-local/` (Flux `devmesh-workspace`, OCI `ghcr.io/paddione/devmesh-manifests`); Vorbild für einen aus mentolder-Prod umgezogenen Dienst: `dev-local/components/brain`.
- B5 `shared-db` läuft im devmesh `workspace`.
- B6 Vorgänger-Goals (`videovault-docker-build`, `bp-videovault-typkopplung`, `od2-videovault-split`) sind auf 100 %, keine Überschneidung mit aktiven Goals.

## Entscheidungen
- D1 Ziel-Umgebung devmesh (Eigner, 2026-12-10).
- D2 Persistenz Postgres (DB auf `shared-db`) + Uploads-PVC (Eigner, 2026-12-10).
- D3 Abnahme per Playwright-E2E gegen die Live-Instanz plus Unit/Typecheck (Eigner, 2026-12-10).
- D4 Umsetzung als neue Component `dev-local/components/videovault` nach brain-Muster, Wiederverwendung der k3d-Manifeste wo möglich (eigene Festlegung).
- D5 Health als neue Probe `G-VV01`, weil kein vorhandenes `G-*` einen devmesh-Dienst einzeln prüft (eigene Festlegung).

## Erfolgskriterien
1. Typecheck und Unit-Suites von VideoVault grün — Nachweis: `npm run check` und `npm run test:client` + `npm run test:server` in `components/VideoVault`, Exit 0.
2. Deployment `videovault` im devmesh `workspace` Ready, DB-Schema angewendet — Nachweis: Probe `G-VV01` liefert `0`, Server-Log ohne DB-Fehler.
3. Ingress mit gültigem TLS hinter Login — Nachweis: `curl --resolve videovault.devmesh.korczewski.de:443:10.10.10.2` ohne `-k` liefert 302 auf Pocket ID.
4. Funktionsumfang live belegt — Nachweis: Playwright-Lauf gegen die Live-Instanz grün für Import/Scan, Filter + Presets, Bulk-Ops, Player, Kategorien, Thumbnails, Datei-Ops; Persistenz über Reload belegt.
5. Änderungen auf `main` gemergt, Flux-Revision im devmesh enthält sie — Nachweis: Merge-Commit + `kubectl get kustomization devmesh-workspace` Ready mit neuer Revision.

## Nicht-Ziele
- Kein öffentlicher Prod-Deploy (korczewski.de/mentolder.de), keine DNS-Arbeit beim Registrar.
- Kein Feature-Neubau oder Redesign über die README-Funktionen hinaus.

## Abhängigkeiten
- devmesh-Cluster und Flux `devmesh-workspace` erreichbar, Pocket ID im devmesh.
