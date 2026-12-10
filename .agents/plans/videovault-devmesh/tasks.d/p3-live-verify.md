# p3 — Live-Verifikation (nach Merge + Flux-Reconcile)

## Tasks

- [ ] Flux `devmesh-workspace` auf neue Revision, Probe `G-VV01` = 0, Server-Log mit angewendeten Migrationen.
- [ ] `curl --resolve videovault.devmesh.korczewski.de:443:10.10.10.2 -o /dev/null -w '%{http_code}'` → 302 auf `auth.devmesh.korczewski.de`, TLS ohne `-k`.
- [ ] Playwright-Suite `components/VideoVault/e2e/playwright` gegen `kubectl port-forward svc/videovault` (`BASE_URL`, `PW_SKIP_WEB_SERVER=1`), Persistenz-Check über Reload per API.
- [ ] Goal-PROGRESS auf 100 % mit Belegen.

## Target files

- keine (Verifikation)
