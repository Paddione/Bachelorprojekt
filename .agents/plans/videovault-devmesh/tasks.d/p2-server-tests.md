# p2 — Server-Suite lokal lauffähig

Befund: `npm run test:server` scheitert, wenn Host-Port 5433 belegt ist (hier durch einen `kubectl port-forward`); Port war hart kodiert.

## Tasks

- [ ] `VIDEOVAULT_TEST_DB_PORT` (Default 5433) in `server/test/globalSetup.ts` und `vitest.server.config.ts`.
- [ ] Gate: `VIDEOVAULT_TEST_DB_PORT=55433 npm run test:server` grün, `npm run check` und `npm run test:client` grün.

## Target files

- `components/VideoVault/server/test/globalSetup.ts`
- `components/VideoVault/vitest.server.config.ts`
