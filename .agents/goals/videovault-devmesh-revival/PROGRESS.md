# Progress: videovault-devmesh-revival

Prozent: 100 %

## Erledigt
- 2026-12-10: Goal angelegt (setgoal-Runde, Eigner-Entscheidungen D1–D3).
- 2026-12-10: Kriterium 1 (Typecheck + Unit-Suites) — Beleg: `npm run check` (`tsc`, Exit 0), `npm run test:client` (48 Dateien, 527 Tests grün; CI Run `48543659254`), `VIDEOVAULT_TEST_DB_PORT=55433 npm run test:server` (8 Dateien, 51 Tests grün, inkl. neuer Regressionstests `persistence.test.ts`).
- 2026-12-10: Kriterium 2 (Deployment Ready + DB-Schema) — Beleg: Probe `G-VV01` liefert `0`, Pod `videovault-85ffb84c69-699kw` Running `1/1` (`ghcr.io/paddione/videovault@sha256:2601ca9c...`), PVC `videovault-uploads-pvc` Bound (20Gi), alle 8 Migrationen (`0000`–`0007`) angewendet (`Database connection verified`), `/api/health` (`db: "connected"`) und `/api/db/health` (`healthy: true`) HTTP 200 ohne DB-Fehler.
- 2026-12-10: Kriterium 3 (TLS + OIDC-Login) — Beleg: `curl -sS -o /dev/null -w "HTTP %{http_code} -> %{redirect_url}\n" https://videovault.devmesh.korczewski.de/` ohne `-k` (sowie `--resolve` auf `10.10.10.3`/`10.10.10.4`/`10.1.0.43`) liefert `HTTP 302` auf `https://auth.devmesh.korczewski.de/authorize?...&client_id=videovault&redirect_uri=https%3A%2F%2Fvideovault.devmesh.korczewski.de%2Foauth2%2Fcallback`.
- 2026-12-10: Kriterium 4 (Funktionsumfang + Persistenz über Reload live belegt) — Beleg: Live-Playwright-Verifikation gegen devmesh `svc/videovault` grün für Import/Scan (`POST /api/videos/bulk_upsert` + `POST /api/roots` + Scan/Drop-UI), Thumbnails (`naturalWidth > 0`), Filter + Presets (Kategorien, Suche, Advanced Filters, Presets-CRUD auf Postgres), Bulk-Ops (Auswahl-Toolbar + Batch-Rename-Modal), Player (`player-surface`, `<video>`, Titel, Controls), Kategorien/Tags (Tag-Editor, PATCH-Persistenz, `/tags`, `/duplicates`), Datei-Ops (New/Delete Folder, Rename-Modal, `/browse`) sowie Reload-Persistenz im frischen Browser-Context ohne `localStorage`; Repo-Playwright-Specs `smoke.spec.ts` + `app.spec.ts` + `help-screen.spec.ts` (15/15 grün). Dabei 3 Live-Blocker gefunden und behoben: `#7381` (PR #7382, `1b63c0b057`, `bulk_upsert` `processingStatus=completed` + `excluded`-Spalten), `#7383` (PR #7384, `2b274dd8ac`, `VideoPlayerModal` `useCallback` vor Early-Return), `#7385` (PR #7386, `c9bed0e9b9`, React-Deduplizierung in `vite.config.ts` + `Dockerfile`, Image-Build Run `48543659254`).
- 2026-12-10: Kriterium 5 (Merge auf `main` + Flux-Revision) — Beleg: PR #7380 (`f1329c05f2`, devmesh-Component), PR #7382 (`1b63c0b057`), PR #7384 (`2b274dd8ac`), PR #7386 (`c9bed0e9b9`) auf `main`; `Render Devmesh Artifact` Run `48501788843` grün; `kubectl --context devmesh -n flux-system get kustomization devmesh-workspace` Ready `True` auf `v0.0.117@sha256:a5d5e90477e8a70348ac9fc7b7a304a77c26352379d75c74ff7fd632f227eb0d`; `Build VideoVault` Run `48543659254` grün.

## Nächste Schritte
- Keine.

## Offene Punkte
- Keine.
