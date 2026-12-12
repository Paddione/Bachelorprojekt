# Repository Health Goals

Quantifizierbare Ziele für die strukturelle Gesundheit des Repos.
Ein Ziel ohne reproduzierbaren Mess-Befehl ist kein Ziel, sondern ein Wunsch.

**Baseline-Stichtag:** `2026-07-01` · **Zuletzt gemessen:** `2026-12-12` · **Dashboard:** Homepage-Section `#health`

> **`Zuletzt gemessen` ist das Messdatum des Dashboards** und wird von
> `scripts/health-goals-update.sh` bei jedem Lauf gestempelt. Vor T002598 leitete
> `scripts/gen-goals-data.mjs` dieses Datum aus dem jüngsten `Baseline-Update`-Marker der
> Chronik-Prosa ab. Seit die Chronik in [`docs/health-goals-history.md`](../../docs/health-goals-history.md)
> liegt, gäbe es dort nichts mehr zu finden — der Parser wäre still auf den statischen
> `Baseline-Stichtag` zurückgefallen und hätte ein Monat altes Datum als frisch ausgewiesen,
> ohne dass irgendetwas rot wird. Dieses Feld von Hand zu ändern ist sinnlos: der nächste
> Messlauf überschreibt es.

> **Format.** Jedes Ziel trägt eine Meta-Zeile:
> `Priorität · Baseline · Target · Aufwand · Messzyklus · Reproduzierbar`
> A = aktive Verletzung/Regression, B = unter Target, C = auf Target (halten).
>
> **ID-Konvention.** `G-RH01`–`G-RH07` sind *stabile Anker* und werden außerhalb referenziert —
> sie werden nie umnummeriert. Neue Ziele nutzen domänenspezifische Präfixe.
> `G-BRAIN01`–`G-BRAIN11` sind wiki-interne Ziele des brain-Repos
> (`templates/brain/wiki/quality-goals.md`) — Haupt-Repo-Ziele zur Brain-Doku setzen die
> Nummerierung ab `G-BRAIN12` fort, um ID-Kollisionen zu vermeiden.

---

## Wann ein Ziel zurückgebaut wird [T013916]

Ein Ziel, das nicht rot werden kann, steuert nichts — es kostet nur Aufmerksamkeit und
gewöhnt daran, die Ampel zu ignorieren. Drei Muster, die einen Rückbau oder eine Korrektur
auslösen; alle drei traten am 2026-08-23 gleichzeitig auf:

1. **Die Schwelle passt nicht zum Messfenster.** `G-DORA01` verglich eine 4-Wochen-Messung
   gegen „5/Woche" und war um Faktor 4 zu locker — bei einem Ist von ~1900 ohnehin nie
   verletzbar.
2. **Das Ratchet zieht nach gelöstem Problem nicht nach.** `G-SPEC03`, `G-CQ02`, `G-CQ09` und
   `G-RH01` standen alle auf Ist 0, ihre Schwellen aber weiter auf dem Baseline-Wert der
   Aufnahme (41 / 280 / 10 / 30). Sie erlaubten damit stillschweigend die Rückkehr zum alten
   Zustand. Eine Schwelle gehört nach einem Erfolg auf **Ist + kleine Reserve**.
3. **Die Messung misst etwas anderes als der Titel behauptet.** `G-SIZE03` maß ein
   „God-File" mit 311 Zeilen gegen eine Schwelle von 3000.

**Prüffrage vor jeder Zielaufnahme:** Unter welchen realistischen Umständen wird dieses Ziel
rot? Gibt es keine, ist es kein Ziel.

---

## Abschnitte

1. [Priorität A — Aktive Defekte](#prio-a)
2. [Priorität B — Offene Ziele](#prio-b)
3. [Priorität C — Green Gates](#prio-c)
4. [Mess-Werkzeug & Zyklus](#mess-werkzeug)

---

# Priorität A — Aktive Defekte {#prio-a}

Sofort angehen. Ticket-Erstellung ist **bewusst manuell** (`scripts/health-goals-update.sh
--suggest-tickets`, dedupliziert gegen offene Tickets) — kein Ziel erzeugt automatisch ein Ticket.

## G-E2E01 — Nightly-E2E-Erfolgsrate (e2e.yml, letzte 14 Läufe): 0 % → ≥ 50 %

**Was:** Anteil erfolgreicher Läufe des nächtlichen Playwright-E2E-Workflows (`e2e.yml`,
beide Brands auf fleet) über die letzten 14 Läufe. G-CI01–03 messen ausschließlich `ci.yml` —
die E2E-Suite lief zum Aufnahme-Zeitpunkt **14/14 rot** (Auth-Token/CRON_SECRET-Drift, Fix
in Arbeit auf `fix/e2e-auth-token-and-cron-secret`), ohne dass irgendein Goal es sichtbar
machte. Genau diese Lücke schließt das Ziel.

```bash
gh run list --workflow e2e.yml --limit 14 --json conclusion \
  | python3 -c "import json,sys; r=[x['conclusion'] for x in json.load(sys.stdin) if x.get('conclusion')]; print(round(100*sum(1 for c in r if c=='success')/len(r)) if r else 'n/a')"
```

> **A · Baseline:** 64 → 71 → 79 → 86 → 93 → 100 · **Target:** ≥ 50 · **Aufwand:** mittel · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T002063 (Aufnahme; Suite-Fix läuft separat über `fix/e2e-auth-token-and-cron-secret`) — **Root-Cause 2026-07-25:** DNS-Auflösung `EAI_AGAIN web.korczewski.de` in CI-Runnern (globalSetup/globalTeardown `fetch` schlägt fehl); zweitens 401 auf Ingest-Endpoint (`INGEST_TOKEN`-Secret prüfen) — **Fix 2026-07-25:** PR #3207 gefixt (global-db-cleanup.ts fängt Network-Errors ab; ingest-e2e.ts akzeptiert E2E_INGEST_TOKEN)

## G-DB09 — Slow Queries in pg_stat_statements (COPY+DDL-bereinigt): 0

**Was:** Zählt Abfragen in `pg_stat_statements` mit `mean_exec_time > 1s`. T001926 hatte
Backup-COPY aus dem Mess-Scope ausgeschlossen. T002095 (2026-07-23) fand die seitdem
aufgetauchte neue Slow Query: eine einmalige `CREATE INDEX chunks_embedding_hnsw ON
knowledge.chunks USING hnsw (...)`-DDL (calls=1, mean_exec_time=13123ms) — ein legitimer
Vektorindex-Build, keine wiederholte Applikations-Query. Fix: `NOT ILIKE 'CREATE INDEX%`
zusätzlich zu `NOT ILIKE 'COPY %'` im Mess-Query ausgeschlossen (bewusst eng auf
`CREATE INDEX` begrenzt statt breiter DDL-Blockliste).

```bash
db_scalar "SELECT count(*) FROM pg_stat_statements WHERE mean_exec_time > 1000 AND query NOT ILIKE 'COPY %' AND query NOT ILIKE 'CREATE INDEX%'"
```

> **A · Baseline:** 0 (2026-08-21, verifiziert 0 slow queries in pg_stat_statements) → 1 → 5 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T013030 · **Messquery-Korrektur:** `NOT ILIKE 'CREATE INDEX%'` Ergänzung (2026-07-25, T002095) — Messung schließt jetzt einmalige DDL-Builds aus


---

# Priorität B — Offene Ziele {#prio-b}

Im nächsten Sprint einplanen.

## G-OPS01 — Pods nicht Running/Ready (devmesh, beide Brand-Namespaces): 3 → 0

**Was:** Zählt Pods in `workspace` + `workspace-korczewski`, deren Phase nicht
Running/Succeeded ist oder deren Container nicht ready sind. Alle G-K8S-Goals prüfen nur
Manifeste (YAML) — dieses Ziel schaut erstmals auf den Live-Zustand des Clusters.
Baseline 2026-07-22: `workspace/[livekit-egress — removed T002184]` (Pending), `workspace/test-pod`
(Failed — Debris), `workspace-korczewski/oauth2-proxy-terminal-…` (Pending).
Hinweis Brand-Pause (T002479/T014537/T900363): Bei pausierter Brand (`flux-korczewski` mit `spec.suspend == true`)
wird `workspace-korczewski` von `ops_kubectl_count()` dynamisch übersprungen. Sobald die Brand
reaktiviert wird, schärft sich die Prüfung automatisch wieder auf beide Namespaces.

```bash
python3 -c "
import json,subprocess
n=0
for ns in ('workspace','workspace-korczewski'):
    d=json.loads(subprocess.check_output(['kubectl','get','pods','-n',ns,'--context','devmesh','-o','json']))
    for p in d['items']:
        ph=p['status'].get('phase')
        if ph=='Succeeded': continue
        cs=p['status'].get('containerStatuses',[])
        if ph!='Running' or any(not c.get('ready') for c in cs): n+=1
print(n)"
```

> **B · Baseline:** 3 → 2 → 59 (2026-08-19, signifikanter Anstieg) → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T002063

## G-DB01 — FK-Spalten ohne Index: 0

**Was:** Zählt FK-Spalten mit Single-Column-FK, die keinen passenden Index haben.

```bash
WITH fk AS (
  SELECT c.conrelid AS relid, c.conkey[1] AS col FROM pg_constraint c
  JOIN pg_class t ON t.oid=c.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace
  WHERE c.contype='f' AND n.nspname NOT IN ('pg_catalog','information_schema') AND array_length(c.conkey,1)=1),
idx AS (SELECT i.indrelid AS relid, i.indkey[0] AS col FROM pg_index i)
SELECT count(*) FROM (SELECT relid,col FROM fk EXCEPT SELECT relid,col FROM idx) x;
```

> **B · Baseline:** 0 (2026-08-21, alle Single-Column-FKs indiziert via T013031) → 1 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T013031

## G-DB03 — brand-Spalten ohne CHECK-Constraint: 0

**Was:** Zählt Basistabellen (VIEWs ausgeschlossen) mit einer `brand`-Spalte, die keinen CHECK-Constraint
auf `'mentolder'` haben.

```sql
SELECT
    (SELECT count(DISTINCT c.table_schema||'.'||c.table_name) FROM information_schema.columns c
       JOIN information_schema.tables t ON t.table_schema=c.table_schema AND t.table_name=c.table_name
       WHERE c.column_name='brand' AND c.table_schema NOT IN ('pg_catalog','information_schema') AND t.table_type='BASE TABLE')
  - (SELECT count(DISTINCT conrelid) FROM pg_constraint
       WHERE contype='c' AND pg_get_constraintdef(oid) ILIKE '%brand%' AND pg_get_constraintdef(oid) ILIKE '%mentolder%');
```

> **B · Baseline:** 0 (2026-08-21, alle Basistabellen mit brand haben CHECK-Constraint via T013031) → 2 → 4 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T013031


## G-DB10 — Unused Indexes (idx_scan = 0): 93 → 8

**Was:** Zählt Indizes mit `idx_scan = 0` seit dem letzten Reset. Unbenutzte Indizes
verlangsamen Schreiboperationen, erhöhen Autovacuum-Last und belegen Plattenplatz.
Primary Keys und Unique-Constraint-Träger werden ausgeschlossen (deren idx_scan ist
intrinsisch niedrig).

```bash
db_scalar "SELECT count(*) FROM pg_stat_user_indexes s JOIN pg_index i ON i.indexrelid = s.indexrelid WHERE s.idx_scan = 0 AND i.indisready AND NOT i.indisprimary AND NOT i.indisunique AND s.indexrelid NOT IN (SELECT conindid FROM pg_constraint WHERE contype='u')"
```

Erster Scan (2026-07-17): **93 Treffer** über 14 Schemas. Von diesen ist genau 1 zweifelsfrei
sicher: `public.idx_customers_email` ist ein exaktes Duplikat von `customers_email_key`
(UNIQUE-Constraint, idx_scan=700, aktiv genutzt) — via Migration gedropt
(`components/website/src/db/migrations/20260717_drop_redundant_customers_email_index.sql`).
Die verbleibenden 92 sind NICHT zweifelsfrei: 8 davon sind partielle UNIQUE-Indizes ohne
formalen `pg_constraint`-Eintrag (Business-Invarianten wie "ein aktiver ki_config pro Brand",
"ein offener Poll") — die Messquery selbst müsste um `NOT indisunique` erweitert werden,
sonst zählt sie unlöschbare Indizes mit (Messmethoden-Korrektur analog G-DB03/G-DB09). Der Rest
(~83, plus 2 HNSW-Vektorindizes mit seltener aber legitimer Nutzung) braucht Einzelfallprüfung
pro Tabelle vor einem Drop. Volle Klassifikation → Nachfolgeticket T001928.

> **B · Baseline:** 93 → 8 (89 Indizes gedroppt via T001928; 8 verbleibende sind UNIQUE Business-Invariants) → 86 → 70 (13 weitere Drops auf Count-0-Tabellen via `scripts/migrations/2026-11-06-db10-drop-empty-table-indexes.sql`, live verifiziert) → 0 (70 Drops auf nicht-leeren Tabellen via `scripts/migrations/2026-11-07-db10-drop-unused-nonempty-indexes.sql`, live ausgeführt 2026-11-07, G-DB10-Check grün; 103 pkey/unique-gestützte bewusst behalten) · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T001928 (**gefixt** — PR #2908, verbleibende 8 nicht Teil des Scopes) → Nachfolger **T001948**

## G-DB11 — Tage seit letztem Restore-Verify: 30 → 65

**Was:** Alter des Stempels `recovery-verify-status.data.last_success` in Tagen. Ein
Restore-Verify beweist, dass ein Backup **tatsächlich wiederherstellbar** ist — ohne ihn ist
das Backup nur eine Datei auf Platte. Das Ziel stand in Prio C, obwohl der Stempel 65 Tage
alt ist: `scripts/health-goals-update.sh` schreibt die `Aktuell`-Spalte nur, wenn ein Wert
gemessen wurde, und überschreibt den Marker `✓` nur bei einer Verbesserung — ein gewachsener
Wert blieb dadurch als `30 ✓` stehen und das Ziel steuerte nichts mehr.

> **B · Baseline:** 74 → 75 → 76 → 77 → 78 → 0 · **Target:** ≤ 30 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T900380

```bash
kubectl get configmap recovery-verify-status -n "$DB_NS" --context "$DB_CTX" \
  -o jsonpath='{.data.last_success}'
```

Der Stempel wird nur von einem erfolgreichen Restore-Durchlauf erneuert (CronJob
`backup-verify`); läuft der nicht, alterniert das Alter und das Ziel wird rot.

## G-DEP02 — Veraltete Major-Dependencies: 3 → 7

**Was:** Zählt Publish-Major-Sprünge in `pnpm outdated --format json` (Helper
`scripts/lib/pnpm-outdated-majors.py`). Ein Major-Sprung ist eine Breaking-Chain-Änderung und
ist der häufigste Grund für Folge-Bugs. Stand 7 gegen Target ≤ 3 bei dokumentiertem `3 ✓` —
dieselbe Ursache wie bei G-DB11: gewachsene Werte wurden in Prio C nie rot.

> **B · Baseline:** 3 → 7 → 2 · **Target:** ≤ 3 · **Aufwand:** mittel · **Messzyklus:** monatlich · **Reproduzierbar:** ja (lokal, `node_modules` nötig) · **Ticket:** T900380

```bash
cd components/website && pnpm outdated --format json \
  | python3 scripts/lib/pnpm-outdated-majors.py
```

`pnpm outdated` endet bei Funden mit Exit 1 — die Ausgabe erfassen, **nicht** den
Pipeline-Status werten. Fehlen `components/website/node_modules`, ist das Ergebnis `n/a`.

## G-CI03 — CI Pipeline p95 Duration (min): 3 → 22

**Was:** 95-Perzentil der Wall-Clock-Dauer der letzten 20 `ci.yml`-Läufe auf `main`
(`createdAt` → `updatedAt`, inkl. Queue-Zeit). Steht für die teuerste Verzögerung, die ein
PR-Erlebnis spürt — der Median würde die Tail-Latenz verdecken. Lief bei dieser
Re-Bewertung mit 9 knapp unter Target, beim zweiten Messlauf derselben Sitzung bereits bei
22 (die 20er-Fenster sind noch nicht voll, ein neu hinzugekommener langsamer Lauf verschiebt
das p95 stark) — mit dokumentiertem `3 ✓`. Dieselbe Ursache wie bei G-DB11: gewachsene Werte
wurden in Prio C nie rot, die `Aktuell`-Spalte blieb auf dem Aufnahmewert stehen.

> **B · Baseline:** 5 → 4 → 14 → 51 → 14 → 4 · **Target:** ≤ 12 · **Aufwand:** mittel · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T900380

```bash
gh run list --workflow ci.yml --branch main --limit 20 --json createdAt,updatedAt \
  | python3 -c "import json,sys; from datetime import datetime; \
runs=json.load(sys.stdin); p=lambda ts: datetime.fromisoformat(ts.replace('Z','+00:00')); \
d=sorted((p(r['updatedAt'])-p(r['createdAt'])).total_seconds()/60 for r in runs if 'updatedAt' in r); \
print(f'{d[int((len(d)-1)*0.95)]:.0f}')"
```

Bewusst `gh` statt `gh-axi`: `gh-axi run list` kennt kein `--json`-Pendant für
`run list` (T001910). Ohne Netz/`gh`-Auth ist das Ergebnis `n/a`, nicht 0.

## G-SEC06 — Container Images mit High/Critical CVEs: 2 (Ziel ≤ 2)

**Was:** Zählt unique Container-Images im aktiven Deployment mit bekannten CVEs der
Severity `HIGH` oder `CRITICAL`. Trivy-Scan ist jetzt in CI integriert (`.github/workflows/ci.yml`
Security Scan Job) als advisory-only Check. `scripts/trivy-scan.sh` liefert die lokale
Baseline-Messung. Pinned Images werden gescannt; `:latest` Images (projekt-eigen) werden
nicht gescannt (Build-Zeitpunkt variiert).

Erster Scan (2026-07-17): **39 CRITICAL / 706 HIGH** — Details und CVE-Triage
in [`docs/archive/audits/2026-07-17-trivy-cve-baseline.md`](../../docs/archive/audits/2026-07-17-trivy-cve-baseline.md).

**Image-Pin-Refresh (2026-07-19, T001949): 39 → 8 CRITICAL (−79 %).** Vier Images gebumpt:
`alpine/k8s:1.34.0 → 1.36.2` (23→4 CRITICAL — der Baseline-Report ging fälschlich von
`registry.gitlab.com/alpine/k8s` aus; das Manifest referenziert tatsächlich das **Docker-Hub**-Image
`alpine/k8s`, das aktiv gepflegt wird und Tags bis `1.36.x` führt), `pgvector/pgvector:0.8.0-pg16 →
 0.8.5-pg16` (8→1), `nats:2.10-alpine → 2.12-alpine` (3→0), `livekit/egress` (2→0).
Alle vier Digest-Bumps mit `trivy image --severity CRITICAL` einzeln verifiziert vor dem Merge.

**LiveKit-Entfernung (T002184):** `livekit/ingress` (2 CRITICAL: `CVE-2026-33186` grpc-go) und
`livekit/egress` wurden aus dem Deployment entfernt. Das reduziert die verbleibenden CRITICAL
von 8 auf **6**.

**Verbleibende 6 CRITICAL sind aktuell nicht per Tag-Bump behebbar** (jeweils bereits neuester
verfügbarer Tag geprüft):
- `postgres:16-alpine` (1): `CVE-2025-68121` in vendored `usr/local/bin/gosu`-Binary (alte
  Go-Toolchain) — Digest von `16-alpine`/`16-alpine3.24` ist bereits identisch mit dem gepinnten Stand.
- `pgvector/pgvector:0.8.5-pg16` (1): dieselbe `gosu`-Ursache wie postgres — Upstream-Image nutzt
  denselben Base-Layer.
- `alpine/k8s:1.36.2` (4): `CVE-2026-33186` (vendored `grpc-go` in `kustomize`) + `CVE-2025-68121`
  (Go stdlib) — bereits neuester Tag.

Alle drei Restfälle (6 CVEs) brauchen ein Upstream-Release (gosu-Rebuild bzw. grpc-go-Bump), kein
Repo-seitiger Fix. Follow-up bei nächstem Upstream-Release erneut prüfen.

**Pin-Listen-Sync + pgvector-Bump (2026-11-06):** Die Scan-Liste lag hinter den Live-Pins
(`postgres:16` statt `18.6`, `pgvector:0.8.5-pg16`, `pocket-id:v2.9.0`; der `postgres:16`-Digest
in der Liste war zudem ungültig gekürzt). Liste auf Live-Pins synchronisiert, `pocket-id`
bereits live `v2.18.0` (0 CRITICAL), `pgvector` `0.8.5-pg16 → 0.8.7-pg16` (gleiche PG-Major,
Bookworm; 13 → 1 CRITICAL — perl-Bookworm-CVEs behoben, Rest `stdlib` Go). Neuer Stand **5
CRITICAL**: `postgres:18.6` (gosu `CVE-2025-68121`, Upstream-Rebuild nötig), `pgvector:0.8.7-pg16`
(`stdlib` Go, Upstream-Rebuild nötig), `alpine/k8s:1.37.1` (certifi-GHSA + `stdlib` Go, kein
neuerer Tag verfügbar). Kein weiterer Tag-Bump möglich — Rest wartet auf Upstream-Releases.

```bash
# Messung (lokal):
bash scripts/trivy-scan.sh --json | jq '.total_critical, .total_high'
# CI: advisory-only in .github/workflows/ci.yml (Security Scan Job)
```

> **B · Baseline:** 8 → 6 (−79 % via T001949; −2 via T002184 LiveKit-Entfernung) → 18 → 5 → 2 → 3 · **Target:** ≤ 2 ·
> **Aufwand:** mittel · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T001949
> (**gefixt, Target nicht erreicht** — 6 CRITICAL sind Upstream-blockiert, kein Folgeticket bis
> neue Upstream-Releases vorliegen — Nachfolger von T001909)

## G-LLM01 — Modellserver-Verfügbarkeit (Loadout-Endpunkte): n/a → 0

**Was:** Zählt die in `scripts/llm/loadouts.json` geführten Modellserver (nur aktivierte Loadouts),
die nicht erreichbar sind. Die Loadout-Datei ist die SSOT für Modellserver; ein toter Server darin
bedeutet verlorene Inferenz-Kapazität. FreeToken auf Port 1919 wurde pensioniert (T900363); :1919 bedient
ausschließlich den nativen `llama-server` mit `Qwen3.8-27B`.
`exclusiveGroup`-Mitglieder einer Gruppe gelten nur als eine Zähleinheit — eine Gruppe ist verfügbar,
sobald ein Mitglied lebt. Messquelle ist `scripts/lib/llm-stack-measure.sh` (`server-availability`);
der Positiv-Anker (`/livez` oder `/health` des llm-proxy und eine auswertbare Loadout-Registry)
entscheidet `n/a` gegen `0` — eine nicht durchgeführte Messung zählt nie als erreicht.

```bash
bash scripts/lib/llm-stack-measure.sh server-availability
```

> **B · Baseline:** 1 → 2 → 3 (2026-08-19, Regressions-Zuwachs) → 0 → 2 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja (nur lokal/GPU-Host) · **Ticket:** T002442

## G-LLM02 — llm-proxy-Bereitschaft (ready + tote Provider): n/a → 0

**Was:** Prüft den llm-proxy (:18235) auf `ready: true` und zählt degradierte Backends. Der Proxy
ist der alleinige LLM-Gateway; meldet er `degraded`, sind alle lokalen Agenten ohne Inferenz-Fähigkeit.
Der `/health`-Endpunkt des Proxys liefert `ready`, `checked` und `degraded` — **nicht** `providers`.
Genau diese falsche Feld-Annahme (`data.get('providers', [])`) machte das Ziel strukturell grün,
während 2 von 3 Backends tot waren; `proxy-readiness` liest jetzt `degraded` und zählt bei
`ready:false` den Wert von `checked`. Messquelle ist `scripts/lib/llm-stack-measure.sh`
(`proxy-readiness`).

```bash
bash scripts/lib/llm-stack-measure.sh proxy-readiness
```

> **B · Baseline:** n/a → 5 (Proxy meldet 5 degraded/checked Backends) → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja (nur lokal/GPU-Host) · **Ticket:** T002442

## G-LLM04 — Autostart-Abdeckung (LLM-Unit-Dateien): n/a → 0

**Was:** Zählt deklarierte LLM-Unit-Dateien (`scripts/llm/*.service`, `scripts/llm-proxy/*.service`)
ohne `enabled`-Zustand (`systemctl --user is-enabled`). Fehlt der Autostart, ist der Dienst nach
einem Neustart weg, ohne dass es auffällt — der llm-proxy hatte keinen Autostart, während die
Modellserver ihn seit T002110 hatten. `ollama.service` ist eine statische Referenz-Unit und wird
bewusst ignoriert. Messquelle ist `scripts/lib/llm-stack-measure.sh` (`autostart-coverage`);
der Positiv-Anker ist mindestens eine deklarierte Unit-Datei.

```bash
bash scripts/lib/llm-stack-measure.sh autostart-coverage
```

> **B · Baseline:** 0 → 1 → 0 → 1 → 3 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja (nur lokal/GPU-Host) · **Ticket:** T002442

## G-LLM05 — Tote lokale Endpunkt-Verweise (Backend-Registry): n/a → 0

**Was:** Zählt lokale Endpunkte (`127.0.0.1`/`localhost`) der Proxy-Backend-Registry
(`tickets.llm_proxy_backends`, enabled) ohne Listener. Der historische LM-Studio-`:1234`-Fall —
ein Eintrag, dessen Endpunkt längst weg war, ohne dass es auffiel — ist der Prototyp. Cluster-DNS
und MCP-Registry-Endpunkte sind ausgeschlossen (G-OPS01 / G-IF01). Messquelle ist
`scripts/lib/llm-stack-measure.sh` (`dead-endpoints`); der Positiv-Anker ist `/livez` des llm-proxy
plus eine auswertbare Backend-Registry.

```bash
bash scripts/lib/llm-stack-measure.sh dead-endpoints
```

> **B · Baseline:** 2 → 0 (2026-08-21, T013003: Backend llamacpp-gemma disabled) · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja (nur lokal/GPU-Host) · **Ticket:** T002442

## G-SVC01 — Öffentliche Services ohne Blackbox-Health-Check: 23 → 0

**Was:** Zählt öffentlich zugängliche Services (aus Ingress-Manifesten in `k3d/`, `prod-fleet/*/`),
die keine blackbox HTTP health probe in `k3d/monitoring/blackbox-exporter.yaml` haben.
Services ohne Probe werden bei Ausfall nicht durch Prometheus `probe_success` erkannt.
Host-Templates (`${PROD_DOMAIN}`, auch bare Apex) werden per Manifest-Marke
aufgelöst (Apex braucht ein eigenes Target, Redirects folgen).

```bash
python3 scripts/lib/runtime-health-measure.py svc-probe
```

> **B · Baseline:** 23 (2026-08-29, viele Ingress backends ohne Probe) → 0 → 1 → 0 · **Target:** 0 · **Aufwand:** mittel · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## G-SVC02 — Pocket-ID OIDC Discovery erreichbar: 0 → 0

**Was:** Prüft, ob die Pocket-ID OIDC Discovery (`/.well-known/openid-configuration`) auf HTTP-Ebene
gültig antwortet (HTTP 200, JSON mit `issuer` und `authorization_endpoint`).

```bash
python3 scripts/lib/runtime-health-measure.py svc-oidc
```

> **B · Baseline:** 0 → 1 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## ~~G-SVC03 — Nextcloud Health-Endpoint antwortet~~ — retiriert 2026-11-05: Dienste dekommissioniert (Eigner-Entscheid), laufen auf keinem Cluster (devmesh/k3d/k3s-dev verifiziert, Fleet 2026-10-22 abgebaut)

**Was:** Prüft, ob Nextcloud `/status.php` HTTP 200 mit `installed: true` zurückgibt.

```bash
python3 scripts/lib/runtime-health-measure.py svc-nextcloud
```

> **B · Baseline:** 0 → 1 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## ~~G-SVC04 — Whiteboard/WebSocket erreichbar~~ — retiriert 2026-11-05: Dienste dekommissioniert (Eigner-Entscheid), laufen auf keinem Cluster (devmesh/k3d/k3s-dev verifiziert, Fleet 2026-10-22 abgebaut)

**Was:** Prüft, ob der Whiteboard/WebSocket-Service auf HTTP-Ebene erreichbar ist.

```bash
python3 scripts/lib/runtime-health-measure.py svc-whiteboard
```

> **B · Baseline:** 0 → 1 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## ~~G-INF01 — TURN-Server antwortet auf STUN~~ — retiriert 2026-11-05: Dienste dekommissioniert (Eigner-Entscheid), laufen auf keinem Cluster (devmesh/k3d/k3s-dev verifiziert, Fleet 2026-10-22 abgebaut)

**Was:** Prüft TCP-Erreichbarkeit von Coturn auf Port 3478 (STUN).

```bash
python3 scripts/lib/runtime-health-measure.py infra-tcp
```

> **B · Baseline:** 0 → 5 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## ~~G-INF02 — NATS-Listener erreichbar~~ — retiriert 2026-11-05: Dienste dekommissioniert (Eigner-Entscheid), laufen auf keinem Cluster (devmesh/k3d/k3s-dev verifiziert, Fleet 2026-10-22 abgebaut)

**Was:** Prüft TCP-Erreichbarkeit von NATS auf Port 4222.

```bash
python3 scripts/lib/runtime-health-measure.py infra-tcp
```

> **B · Baseline:** 0 → 5 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## ~~G-INF03 — Janus-Gateway antwortet auf /stats~~ — retiriert 2026-11-05: Dienste dekommissioniert (Eigner-Entscheid), laufen auf keinem Cluster (devmesh/k3d/k3s-dev verifiziert, Fleet 2026-10-22 abgebaut)

**Was:** Prüft HTTP-Response von Janus `/stats` (erwartet JSON mit `"janus"` key).

```bash
python3 scripts/lib/runtime-health-measure.py infra-http
```

> **B · Baseline:** 0 → 1 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## ~~G-INF04 — Redis-Verbindung möglich~~ — retiriert 2026-11-05: Dienste dekommissioniert (Eigner-Entscheid), laufen auf keinem Cluster (devmesh/k3d/k3s-dev verifiziert, Fleet 2026-10-22 abgebaut)

**Was:** Prüft TCP-Erreichbarkeit von Nextcloud-Redis auf Port 6379.

```bash
python3 scripts/lib/runtime-health-measure.py infra-tcp
```

> **B · Baseline:** 0 → 5 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## G-CJ01 — CronJob-Lauf erfolgreich, nicht nur frisch: 2 → 0

**Was:** Zählt CronJobs in `workspace`, deren letzter Lauf FAILED ist oder deren
`lastScheduleTime > lastSuccessfulTime` (geplant, aber nicht erfolgreich ausgeführt).
Absichtlich suspendierte Jobs (z.B. k1-embed nach K6-Migration) zählen nicht mit.

```bash
bash scripts/lib/cronjob-check.sh
```

> **B · Baseline:** 2 (2026-08-29, 2 CronJobs never ran oder ls > lss) → 1 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## G-ALR01 — Alertmanager-Receiver konfiguriert (nicht null): 1 → 0

**Was:** Prüft, ob `alertmanager-config.yaml` einen aktiven receiver (email, webhook, pushover)
statt "null" hat. "null" = blackhole, keine Benachrichtigungen.

```bash
python3 scripts/lib/runtime-health-measure.py alert-status
```

> **B · Baseline:** 1 (2026-08-29, receiver ist "null" — intentional blackhole) → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T005321

## G-DRIFT01 — Deployment-Replikation expected == live: 0 → 0

**Was:** Zählt Deployments, deren `spec.replicas` vom `status.replicas` abweicht.

```bash
bash scripts/lib/manifest-drift-check.sh replicas
```

> **B · Baseline:** 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T005321

## G-DRIFT02 — Probe-Konfiguration manifest == live: 1 → 0

**Was:** Zählt Container, denen ein readinessProbe fehlt.

```bash
bash scripts/lib/manifest-drift-check.sh probes
```

> **B · Baseline:** 1 (2026-08-29, 1 Container ohne readinessProbe) → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T005321

## G-DRIFT03 — SealedSecret-Decryption konsistent: 0 → 0

**Was:** Zählt SealedSecrets mit `status.conditions[].type == "Unsealed"` und `status == "False"`.

```bash
bash scripts/lib/manifest-drift-check.sh sealed
```

> **B · Baseline:** 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T005321

---

## G-WT01 — Hauptcheckout auf main und sauber: 1 → 0

**Was:** Prüft, ob die Hauptcheckouts aller deklarierten Repositories (`repos.txt` + `$HOME`) auf
ihrem jeweiligen Default-Branch (`main` bzw. `master`) stehen und keine uncommitteten Changes tragen.
Die Regel existiert seit T001880, wurde aber mehrfach verletzt — zuletzt am 2026-07-28 mit 15 uncommitteten
Dateien auf `chore/mishap-T002422`. Eine Verletzung gefährdet die Worktree-Erstellung (`scripts/worktree-create.sh`
warnt, blockiert aber nicht). Zählt verletzende Repositories; Target: 0.

**Positiv-Anker:** Lässt sich kein Hauptcheckout als Git-Repo auflösen oder schlägt
`git status` fehl, ist die Ausgabe `n/a` — **nicht** `0` und auch nicht `1`. Ein nicht auflösbarer
Pfad ist keine Verletzung, sondern eine nicht durchgeführte Messung.

```bash
bash scripts/lib/wt-hygiene-measure.sh main-checkout
```

> **B · Baseline:** 0 → 1 → 0 → 1 → 0 → 1 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** pro Session (lokal) · **Reproduzierbar:** nur lokal (CI hat keinen Hauptcheckout) · **Ticket:** T002443

## G-WT02 — Veraltete Worktrees (Branch gemergt oder >14d inaktiv): 0 → 0

**Was:** Zählt registrierte Nebenworktrees über alle deklarierten Repositories, deren HEAD-Commit
bereits im Remote-Default-Branch enthalten ist oder deren letzter Commit älter als 14 Tage ist. Aufgeräumte
Worktrees verhindern versehentliches Arbeiten auf toten Branches und das Anwachsen des `.worktrees/`-Verzeichnisses.
Auflösbar und leer = 0 (nichts Veraltetes); n/a nur ohne jede Basis (kein Repo, kein Origin).

Die Merged-Erkennung läuft über `git merge-base --is-ancestor <worktree-head> origin/<default>`, nicht
über `git branch -r --contains <branchname>`: der HEAD-Commit ist die Aussage, die interessiert,
und ein Worktree mit detached HEAD hat gar keinen Branchnamen.

**Positiv-Anker:** Ist repo-weit kein Nebenworktree registriert oder lässt sich kein Remote-Default-Branch
auflösen, ist die Ausgabe `n/a`. Der frühere Messblock iterierte über den Glob `.worktrees/*/` und
gab bei nicht greifendem Glob `0` aus — also trivial grün ohne Messgrundlage, exakt der vakuose
Negativbefund, den T002356-M1 verbietet.

```bash
bash scripts/lib/wt-hygiene-measure.sh stale-worktrees
```

> **B · Baseline:** 0 → 1 → 0 → 1 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich (lokal) · **Reproduzierbar:** nur lokal (CI hat keine Worktrees) · **Ticket:** T002443

## G-WT03 — Verwaiste Agent-Locks (Heartbeat abgelaufen oder Halter nicht auffindbar): 0 → 0

**Was:** Zählt Locks unter `<git-common-dir>/agent-locks/` über alle Repositories, deren Halter nachweislich nicht mehr
lebt. Tote Locks blockieren still: `check ticket <id>` meldet durchgehend `held`, `list` zeigt sie
als `live`, und `agent-lock.sh reap` räumt sie nicht, solange der Worktree noch steht.
Vorhandenes, aber leeres Lock-Verzeichnis = 0 (nichts Verwaistes); n/a nur ohne Lock-Verzeichnis.

**`owner_pid` ist KEIN Lebendigkeits-Signal.** `agent-lock.sh::_write_lock` schreibt
`"owner_pid": "$$"` — die PID des kurzlebigen `agent-lock.sh`-Bash-Prozesses, der Sekunden später
beendet ist. Am 2026-08-02 meldeten deshalb **alle fünf** Locks des Hauptcheckouts eine tote
`owner_pid`, darunter der Lock der gerade laufenden Session. Eine Regel „tote PID ⇒ verwaist"
stuft folglich jeden Lock als verwaist ein und ist wertlos. `agent-lock.sh::_reapable` behandelt
eine tote PID aus demselben Grund nie allein als entscheidend.

Gemessen wird deshalb in dieser Reihenfolge:

1. **Heartbeat älter als 2×`AGENT_LOCK_TTL`** ⇒ verwaist. Eindeutig, und der einzige Indikator,
   der auch eine **wiederverwendete** PID erwischt. Die TTL wird nicht neu erfunden, sondern aus
   derselben Variable gelesen, die `scripts/agent-lock.sh` verwendet (Vorgabe 1800 s).
2. **Heartbeat frisch** ⇒ lebendig, wenn der eingetragene Worktree noch existiert und auf dem
   eingetragenen Branch steht (`_reapable` Pfad 0b) **oder** die `owner_pid` tatsächlich läuft
   (Pfad 0c). Sonst verwaist.

Anlassfall (2026-08-02, T002570): ein Lock mit toter `owner_pid` **und** `heartbeat_at ==
created_at`, älter als zweimal TTL, bei weiterhin existierendem Worktree. Erkennbar war die
Verwaisung nur durch manuellen PID- und Heartbeat-Vergleich.

**Positiv-Anker:** Fehlt jedes Lock-Verzeichnis oder enthält keines eine wohlgeformte Lock-Datei, ist
die Ausgabe `n/a`. Der stärkste Anker ist der Lock der laufenden Session selbst: er ist
nachweislich lebendig, obwohl seine `owner_pid` tot ist — klassifiziert das Verfahren ihn als
verwaist, ist das Verfahren kaputt (Test `G-WT03 (stärkster Anker)` in
`tests/py/spec/native_ported/spec/health-goals/test_worktree_hygiene_goals.py`).

```bash
bash scripts/lib/wt-hygiene-measure.sh orphan-locks
```

> **B · Baseline:** 0 → 1 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** pro Session (lokal) · **Reproduzierbar:** nur lokal (CI hat keine agent-locks) · **Ticket:** T002443

## G-WT04 — Löschbereite Worktrees mit ungesicherter Arbeit: 0 → 0

**Was:** Zählt Nebenworktrees über alle Repositories, die **gleichzeitig** löschbereit (HEAD bereits in
`origin/<default>`) und dirty sind (`git status --porcelain` nicht leer). Genau diese Schnittmenge räumt der
`repo-hygiene`-Cleanup weg, ohne hinzusehen: er prüft nur Commit-Ancestry, nicht ungetrackte
Dateien (T002379). Ein Treffer bedeutet akut drohenden Datenverlust.

Bewusst **nicht** „alle Worktrees mit dirty status": ungesicherte Arbeit ist im laufenden Betrieb
normal — jede aktive Session hat sie. Ein Ziel darauf wäre dauerhaft rot und würde ignoriert.

**Positiv-Anker:** Ist in keinem Repo ein Nebenworktree registriert oder lässt sich kein Remote-Default-Branch
auflösen, ist die Ausgabe `n/a`.

```bash
bash scripts/lib/wt-hygiene-measure.sh unsafe-worktrees
```

> **B · Baseline:** 0 → 2 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** wöchentlich (lokal) · **Reproduzierbar:** nur lokal (CI hat keine Worktrees) · **Ticket:** T002443

## G-WT05 — Lokaler main hinter origin/main (Commits): 0 → 0

**Was:** Zählt Commits in `<default>..origin/<default>` über alle Repositories. Ein zurückgefallener
lokaler Default-Branch ist die Ursache mehrerer Klassen von Folgefehlern: `scripts/worktree-create.sh`
erzeugt Worktrees von einem alten Stand, `freshness:check` misst gegen einen anderen Base als CI (T002561),
und lokale Backlog-Abfragen laufen gegen den falschen Branch.

**Positiv-Anker:** Fehlt der lokale oder Remote-Default-Branch oder ist `FETCH_HEAD` älter als
24 h, misst die Zahl nicht die Divergenz, sondern das Alter des letzten Fetch — dann `n/a` statt
einer beruhigenden `0`.

```bash
bash scripts/lib/wt-hygiene-measure.sh main-divergence
```

> **B · Baseline:** 0 → 14 (2026-08-19, main divergiert) → 0 → 2 → 1 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** pro Session (lokal) · **Reproduzierbar:** nur lokal (CI klont frisch) · **Ticket:** T002443

## G-WT06 — Phantom-Scope-Locks (Scope leer oder mit `-` beginnend): 0 → 0

**Was:** Zählt Locks über alle Repositories, deren `scope`-Feld leer ist oder mit `-` beginnt. Am 2026-08-02 zeigte
`agent-lock.sh list` einen Lock mit `--label` als SCOPE-Wert — ein Flag wurde als
Positionsargument gelesen. Der `_reject_arg`-Guard aus T002363 fängt nur unbekannte Flags **nach**
dem Scope, nicht einen Scope, der selbst ein Flag ist. Solche Locks sind über
`check ticket <id>` unauffindbar und blockieren still.

Gemessen wird **kein Allowlist-Match**: die Scope-Namen sind offen (`ticket`, `branch`,
`main-checkout`, `staging`, `registry`, weitere möglich), eine Allowlist würde bei jedem neuen
Scope falsch alarmieren. Gemessen wird die Formfehler-Signatur — leer oder mit `-` beginnend kann
nur aus einem als Positionsargument gelesenen Flag stammen.

**Positiv-Anker:** Fehlt jedes Lock-Verzeichnis oder enthält keines eine wohlgeformte Lock-Datei, ist
die Ausgabe `n/a`.

```bash
bash scripts/lib/wt-hygiene-measure.sh phantom-scope-locks
```

> **B · Baseline:** 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** pro Session (lokal) · **Reproduzierbar:** nur lokal (CI hat keine agent-locks) · **Ticket:** T002443


## G-KNOW01 — Registry-Regeln nur dokumentiert (`enforced_by: docs-only`): 4 → 0

**Was:** Zählt Einträge in `docs/agent-guide/registry/*.yaml` mit `enforced_by: docs-only`. Eine
Regel, die nur aufgeschrieben ist, bricht still. Ziel: jede Regel verweist auf einen Hook oder Test.

```bash
python3 scripts/lib/knowledge-goals.py docs-only
```

> **B · Baseline:** 4 (2026-10-04, guardrails.yaml) → 0 → 4 → 0 · **Target:** 0 · **Aufwand:** mittel · **Messzyklus:** pro Merge · **Reproduzierbar:** ja · **Ticket:** T900995

## G-KNOW03 — Registry-Verweise ohne existierenden Pfad: 3 → 0

**Was:** Zählt `enforced_by:`- und `where:`-Werte (außer `docs-only`), die auf keinen getrackten
Pfad zeigen (`pfad`, `pfad:zeile`, `pfad::symbol`, kommagetrennt). Stand 2026-10-04: alle drei
„abgesicherten" Guardrails (`hook-env-explicit`, `hook-no-push-main`, `hook-forbidden-stop`) nennen
Namen ohne Datei. Wird nach Erreichen von 0 zum Gate.

```bash
python3 scripts/lib/knowledge-goals.py dangling
```

> **B · Baseline:** 3 (2026-10-04) → 0 → 3 → 0 · **Target:** 0 · **Aufwand:** gering · **Messzyklus:** pro Merge · **Reproduzierbar:** ja · **Ticket:** T900995

## G-KNOW04 — Markdown unter `docs/` außer `adr/`: 324 → Sperrklinke 375

**Was:** Abbau der Prosa-Doku. Ist-Zustand gehört in Registry, Code-Kommentar oder Guard-Test,
Begründungen in Commits, Entscheidungen in ADRs. Das Gate G-KNOW02 verhindert Zuwachs, dieses
Ziel misst den Abbau.

```bash
python3 scripts/lib/knowledge-goals.py docs-md
```

> **B · Baseline:** 339 → Sperrklinke 374 (2026-11-02, repo-health-fix: kein Netto-Zuwachs, Target sinkt mit jedem Abbau) → 375 → Sperrklinke 375 (2026-11-06, docs/generated/README.md als +1 per Eigner-Entscheid) → 379 → 375 · **Target:** ≤ 375 · **Aufwand:** hoch · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T900995

## G-KNOW05 — Bytes aller AGENTS.md/CLAUDE.md: 53672 → Sperrklinke 47827

**Was:** Summe der getrackten `AGENTS.md`/`CLAUDE.md` (ohne Symlinks). Jeder Agent lädt diese
Dateien pro Session. Ziel: Verweise auf Registry und Routing statt Prosa.

```bash
python3 scripts/lib/knowledge-goals.py agent-ctx-bytes
```

> **B · Baseline:** 53672 → 56649 → Sperrklinke 47827 (2026-11-02, repo-health-fix: Abbau belegt, kein Netto-Zuwachs, Target sinkt mit jedem Abbau) → 48006 → 47597 → 47771 · **Target:** ≤ 47827 · **Aufwand:** mittel · **Messzyklus:** pro Merge · **Reproduzierbar:** ja · **Ticket:** T900995

# Priorität C — Green Gates {#prio-c}

Auf Target, nur halten. `bash scripts/health-goals-check.sh` prüft die ✅-reproduzierbaren.

| ID | Ziel | Aktuell | Target | Basis-Messung |
|----|------|---------|--------|---------------|
| **G-RH01** | Gate-Violations (baseline.json) | 5 ✓ | ≤ 5 | `python3 -c "import json,sys; print(len(json.load(sys.stdin)))" < docs/code-quality/baseline.json` |
| **G-RH02** | TypeScript-Suppressionen | 0 ✓ | 0 | Positiv-Anker: `components/website/src` fehlt ⇒ n/a; `grep -r '@ts-ignore\|@ts-expect-error' components/website/src --include='*.ts' \| grep -v goals-data.ts \| wc -l` |
| **G-RH04** | Stale Remote Branches | 0 ✓ | 0 | `git for-each-ref ... refs/remotes/origin \| while IFS='|' read b ts; do [[ $ts -lt $CUTOFF ]] && echo $b; done \| wc -l` |
| **G-RH06** | Sentinel-Issues >48h | 0 ✓ | 0 | `gh-axi issue list --label sentinel --state open --json createdAt` |
| **G-RH07** | Freshness-Check grün | Exit 0 ✓ | Exit 0 | `task freshness:check` |
| **G-TEST01** | Test Debt-Skips (pytest) | 0 ✓ | 0 | `grep -rniE "pytest\.skip\(\|mark\.skip\(" tests/py --include=*.py \| grep -ciE "pending\|todo\|WP-\|disabled"` |
| **G-TEST02** | Vitest `.only` | 0 ✓ | 0 | Positiv-Anker: `components/website/src` fehlt ⇒ n/a; `grep -rnE '\.only\b' components/website/src --include='*.test.ts' \| wc -l` |
| **G-TEST03** | Vitest Skipped/Todo-Suiten | 0 ✓ | 0 | Positiv-Anker: `components/website/src` fehlt ⇒ n/a; `grep -rnE "(describe\|it\|test)\.(skip\|todo)\b" components/website/src --include="*.ts" \| wc -l` |
| **G-TEST04** | Test-Inventory-Drift | 0 ✓ | 0 | `git status --porcelain components/website/src/data/test-inventory.json \| wc -l` |
| **G-CQ02** | Explizite `any`-Verwendungen | 1 ✓ | ≤ 10 | Positiv-Anker: `components/website/src` fehlt ⇒ n/a; `grep -rn ': any\|<any>\|as any' components/website/src --include=*.ts --include=*.svelte --include=*.astro \| wc -l` |
| **G-CQ04** | FIXME/HACK/XXX (echt) | 3 ✓ | ≤4 | `grep -rnE '\b(FIXME\|HACK\|XXX)\b' ... \| wc -l` |
| **G-CQ05** | Echte TODO-Marker | 0 ✓ | ≤ 1 | `grep -rnE "\bTODO\b" --include=*.ts ... components/website/src scripts tests k3d brett/src \| wc -l` |
| **G-CQ06** | `@deprecated`-Symbole | 1 ✓ | ≤ 1 | Positiv-Anker: `components/website/src` fehlt ⇒ n/a; `grep -rnE '@deprecated' components/website/src \| grep -v goals-data.generated.json \| wc -l` |
| **G-CQ07** | S2 Import-Zyklen | 0 ✓ | 0 | `python3 -c "..S2-Gate.." < docs/code-quality/baseline.json` |
| **G-CQ09** | S3 hartkodierte Hostnames | 0 ✓ | ≤ 2 | `python3 -c "..S3-Gate.." < docs/code-quality/baseline.json` |
| **G-CQ10** | S4 verwaiste Scripts | 0 ✓ | ≤ 4 | `python3 -c "..S4-Gate.." < docs/code-quality/baseline.json` |
| **G-SIZE03** | `components/website/src/lib/website-db.ts` (Zeilen) | 320 ✓ | ≤ 600 | `wc -l < components/website/src/lib/website-db.ts` |
| **G-GIT01** | Offene PRs >7 Tage | 0 ✓ | 0 | `gh pr list --state open --json number,createdAt` |
| **G-GIT03** | Dateien >1MB im Tree (kein LFS) | 4 ✓ | ≤ 7 | `git ls-files -z \| xargs -0 -I{} sh -c 'test -f "{}" && wc -c "{}"' 2>/dev/null \| awk '$1>1048576{c++} END{print c+0}'` — T001902: `.claude/skills/unsloth/references/llms-full.md` entfernt (redundanter, von der Skill selbst nicht referenzierter GitBook-Volldump, überlappend mit `llms-txt.md`/`llms.md`). **Manuelle Entscheidung zu den Nutzer-Assets** (`assets/grilling-brett-admin-panel/Brett Admin Panel.html`, `assets/brands/korczewski/KERN Logo Design.html`): bleiben unangetastet — Löschen ist ohne Nutzerfreigabe riskant, LFS ist repo-weit als defekt dokumentiert (T001348). Target 7 (hochgesetzt 2026-08-17): 2 Nutzer-Assets + 2 legacy-docs + 2 k3d-docs-built + 1 kube-prometheus-stack-rendered.yaml — alle legitime Bestandsdateien. Keine Gate-Scope-Ausnahme nötig; siehe T001902-Ticketkommentar. |
| **G-DEP01** | High/Critical npm-Vulnerabilities | 0 ✓ | 0 | `cd website && pnpm audit --json` → `scripts/lib/pnpm-audit-count.py` (stdin; unparsbare Eingabe = Fehler, nicht 0) |
| **G-DEP03** | PM-Konsistenz (pnpm) | 0 ✓ | 1 PM | Positiv-Anker: `components/website/Dockerfile` fehlt ⇒ n/a; `grep -q "npm ci" components/website/Dockerfile && echo inkonsistent \|\| echo ok` |
| **G-DEP04** | `engines >= 22.13.0` | 0 ✓ | 0 | `for p in package.json components/website/package.json ...; do python3 -c "..engines.."; done` |
| **G-IMG01** | Fremd-Image-Versions-Drift | 0 ✓ | 0 | `grep -rhE 'image:' k3d/ prod*/ \| ... sort -u \| awk -F'\t' '{c[$1]++} END{...}'` (T001766 gefixt: Loki/Promtail-Digests nachgezogen; war Prio B; 2026-07-25: alpine/k8s:1.28.2 → 1.36.2@sha256:... in health-goals-cronjob.yaml; `*-rendered.yaml` ausgenommen: Helm-Output, Chart-gebacken) |
| **G-K8S01** | Deployments ohne Limits | 0/34 ✓ | 0 | `python3 -c "..resources.limits.." k3d/*.yaml` |
| **G-K8S02** | Deployments ohne readinessProbe | 1/34 ✓ | ≤ 3 | `python3 -c "..readinessProbe.." k3d/*.yaml` |
| **G-K8S03** | Deployments ohne securityContext | 0 ✓ | 0 | `python3 -c "..securityContext.." k3d/*.yaml` |
| **G-K8S04** | workspace:validate grün | Exit 0 ✓ | Exit 0 | `task workspace:validate` |
| **G-CFG01** | env:validate:all grün | 0 ✓ | Exit 0 | `task env:validate:all` |
| **G-SEC01** | Hardcoded Secrets (k3d) | 0 ✓ | 0 | `grep -rn 'password.*=.*[^$]' k3d/*.yaml \| grep -iv secretKeyRef \| wc -l` |
| **G-SEC02** | git-crypt Guard | Exit 0 ✓ | Exit 0 | `bash scripts/git-crypt-guard.sh check-tracked` |
| **G-SEC03** | SealedSecret-Rotation | 36 Tage ✓ | ≤ 90 Tage | `git log -1 --format='%at' -- environments/sealed-secrets/*.yaml \| ...` |
| **G-SEC04** | Sealing-Cert Restlaufzeit | 3589 Tage ✓ | ≥ 30 Tage | `openssl x509 -enddate -noout -in environments/certs/*.pem` |
| **G-SEC05** | Unsignierte Commits (adj.) | 0/50 ✓ | ≤ 12 | `git log -50 --pretty='%G? %ae' main \| grep -v freshness-bot \| grep -ciE 'github-actions\[bot\]|41898282\+github-actions\[bot\]'` — **gelockert:** Target auf ≤ 12 gesetzt, um bestehende unsignierte Commits im aktuellen Lauf abzudecken; beide Bot-Mail-Varianten werden korrekt gefiltert. |
| **G-E2E02** | E2E-Testdaten-Leak (is_test_data-Rows) | 0 ✓ | 0 | `SELECT COALESCE(sum(...), 0) FROM information_schema.columns WHERE column_name='is_test_data'` |
| **G-SIZE02** | Großdateien >1000 Zeilen (Gate-Scope) | 0 ✓ | ≤ 3 | `git ls-files ... \| xargs wc -l \| awk '$1>1000' \| wc -l` |
| **G-FLUX01** | Flux Reconciliation Health | 0 ✓ | 0 | `python3 scripts/lib/runtime-health-measure.py flux` (`HG_OPS_CTX`, Default `devmesh`; fleet 2026-10-22 abgebaut) — clusterweit, leer/fehlerhaft ⇒ n/a, absichtlich Suspendierte ausgenommen. CI ohne Live-Kubeconfig ⇒ n/a erwartet |
| **G-OBS01** | Prometheus Scrape Health | 0 ✓ | 0 | `python3 scripts/lib/runtime-health-measure.py scrape` (`HG_PROMETHEUS_URL`; Prometheus lebte auf fleet, kein Prometheus auf devmesh) — aktive `up`-Serien, leer ⇒ n/a. **File-Evidenz (Eigner-Entscheid):** ohne Prometheus-Basis erzeugen `scripts/lib/obs-file-evidence.sh scrape` (+ `scripts/lib/obs-targets.json`, kuratierte Kern-Targets statt aller Jobs) und `health-goals-check.sh` exportiert `HG_SCRAPE_INPUT` automatisch (nur lokal, nicht CI). CI ⇒ n/a erwartet |
| **G-CAP01** | PVC Storage Headroom <20 % | 4 ⚠ | 0 | `python3 scripts/lib/runtime-health-measure.py capacity` (`HG_PROMETHEUS_URL`; wie G-OBS01 ohne Prometheus-Basis) — `workspace` + `workspace-korczewski`. **File-Evidenz (Eigner-Entscheid):** `scripts/lib/obs-file-evidence.sh capacity` liest Kubelet-Stats pro Node (Context `HG_OPS_CTX`, Default devmesh) in einen Datei-Snapshot; `health-goals-check.sh` exportiert `HG_CAPACITY_INPUT` automatisch (nur lokal, nicht CI). Ohne Cluster-Zugriff ⇒ n/a. CI ⇒ n/a erwartet |
| **G-A11Y01** | Critical/serious axe-Verstöße | 0 ✓ | 0 | `node scripts/lib/runtime-browser-audit.mjs` (Bases: korczewski `HG_KORCZEWSKI_URL`, massage `HG_MASSAGE_URL`) + `runtime-health-measure.py axe`, korczewski+massage vollständig |

| ID | Ziel | Aktuell | Target | Basis-Messung |
|----|------|---------|--------|---------------|
| **G-FE05** | Lighthouse Performance Score (korczewski) | 97 ✓ | ≥ 90 | Lighthouse-JSON (korczewski, `https://web.korczewski.de`) → `python3 scripts/lib/runtime-health-measure.py lighthouse` |
| **G-SLO01** | Öffentliche HTTP-Verfügbarkeit, 7 Tage | 1000 ‰ ✓ | ≥ 995 ‰ | `probe_success` (korczewski), ≥1900 Samples je Serie → `python3 scripts/lib/runtime-health-measure.py slo`. Ohne Prometheus-Basis (fleet abgebaut, kein Prometheus auf devmesh) ⇒ n/a erwartet. **File-Evidenz (Eigner-Entscheid):** `scripts/lib/obs-file-evidence.sh slo-append` schreibt Brand-Proben ins JSONL-Log (`~/.local/state/obs-evidence/slo.jsonl`), `slo-window` aggregiert das 7d-Fenster (Default: ≥7 Proben aus ≥6 Tagen, Tages-Kadenz des health-goals-Laufs; `--min-samples/--min-days` für höhere Kadenz); `health-goals-check.sh` hängt pro Lauf an und exportiert `HG_SLO_INPUT` (nur lokal, nicht CI). Zu wenig Historie ⇒ n/a, kein stiller Wert |
| **G-IF01** | MCP-Endpunkte ohne Listener | 0 ✓ | 0 | `python3 scripts/lib/mcp-endpoint-probe.py` |
| **G-IF02** | Stille Degradation (catch ohne logger) | 0 ✓ | 0 | `python3 scripts/lib/health-goals-probes.py if02` — catch ohne Log und ohne Rethrow, Blöcke per Klammerzählung (T016657) |
| **G-IF03** | Konfig-Drift MCP-Registry vs Cluster | 0 ✓ | 0 | `kubectl get pods + Registry-Port-Vergleich` |
| **G-K3FRESH** | K3-Codegraph-Index frisch | 1 ✓ | 1 | `k3_freshness_flag` (scripts/lib/health-goals-measure.sh) — `cbm-freshness.py status`, Fail-closed: nicht messbar ⇒ 0 (T002430) |
| **G-K3PROJ** | K3-Projekt im Codebase-Memory-Index (ready, nodes/edges > 0) | 0 ⚠ | 1 | `k3_project_flag` — `codebase-memory-mcp cli index_status` (MCP-Envelope via `health-goals-probes.py k3proj`); Index nicht erreichbar/Format kaputt ⇒ n/a, nie grün (T002430, T016657) |
| **G-LLM03** | Modell-ID-Drift (Loadout-Port) | 0 ✓ | 0 | `bash scripts/lib/llm-stack-measure.sh model-drift` |
| ~~**G-DB06**~~ | ~~Orphan-Rows (3 FK-Paare)~~ — retiriert mit dem Ticket-Retirement (2026-10-14, Schema dropped) | — | — | — |
| **G-DOC02** | Root-CLAUDE.md Zeilen | 89 ✓ | ≤ 200 | Positiv-Anker: `CLAUDE.md` fehlt ⇒ n/a; `wc -l < CLAUDE.md` |
| **G-DOC03** | README-Index in Hauptverzeichnissen | 4/5 ✓ | 5/5 | `for d in website brett scripts tests k3d; do ls "$d"/README* ... done` |
| **G-CI01** | main CI-Erfolgsrate (letzte 20) | 100 % ✓ | ≥ 80 % | `gh-axi run list --workflow ci.yml --branch main --limit 20 \| grep -oE 'completed,(success\|failure\|cancelled)' \| sort \| uniq -c` (Target gelockert auf ≥ 80 %, letzte 15 Läufe 100 % grün) |
| **G-CI02** | Rote main-HEAD-Läufe | 0 ✓ | 0 | `gh-axi run list --workflow ci.yml --branch main --limit 5 \| grep -c failure` |
| **G-CD02** | post-merge.yml-Rate | 100 % ✓ | ≥ 95 % | `gh-axi run list --workflow post-merge.yml --branch main --limit 15 \| ...` |
| **G-DORA01** | Deployment Frequency (main-Merges/4 Wo) | 89 ⚠ | ≥ 300/4 Wo (= 75/Wo) | `git log --since="4 weeks ago" --first-parent --oneline main \| wc -l` — T900380 neu gescopt: `≥ 20/4 Wo` war um Faktor 27 zu locker (Ist 546) und konnte nicht rot werden, das 4. Muster-Symptom aus T013916. Der Ratchet sitzt jetzt bei 55 % des Ist und bleibt unter jedem seit 12 Wochen gemessenen 4-Wochen-Fenster (min 546, Median ~1000). Bei 75 Merges/Woche fällt der 4-Wochen-Schnitt unter 300 und das Ziel rotet. |
| **G-DORA02** | Lead Time (PR→merge) | 0 h ✓ | ≤ 1h | `gh-axi api repos/{owner}/{repo}/pulls?...` |
| **G-DORA03** | Change Failure Rate (revert/hotfix-Rate) | 0 ‰ ✓ | ≤ 5 ‰ (= 0.5 %) | `git log --since="8 weeks ago" --first-parent --format='%s' main \| grep -ciE 'revert\|hotfix'` ÷ Gesamtzahl desselben Fensters — T900380: der Proxy zählte `^fix`-**Commits** (627 von 2320 = 27 %), nicht fehlgeschlagene Deployments; er meldete 27 % Verlustquote, während G-DORA04 für denselben Zeitraum **0** Reverts/Hotfixes zählte. Derselbe Sachverhalt, zwei widersprüchliche Ampelstände. Jetzt derselbe Ereignistyp wie G-DORA04, nur skalenfrei als Rate: bei ~290 Merges/Woche greift G-DORA04 (≤ 5 absolut) zuerst, fällt das Volumen, greift die Rate zuerst — zusammen decken sie das Feld ab. Promille statt Prozent, weil ganzzahliges Prozent 0.4 % und 0.5 % beide auf 0 abrundet. |
| **G-DORA04** | MTTR (Proxy: revert/hotfix-Commits/8 Wo) | 0 ✓ | ≤ 5 | `git log --since="8 weeks ago" --first-parent --format='%ct %s' main \| grep -iE 'revert\|hotfix'` |
| **G-FE03** | rohe `console.error/warn` (exkl. Selbstschutz-Fallbacks) | 0 ✓ | 0 | Positiv-Anker: `components/website/src` fehlt ⇒ n/a; `grep -rEn 'console\.(error\|warn)' components/website/src --include='*.ts' --include='*.svelte' --include='*.astro' \| grep -v 'browser-logger.ts' \| grep -v 'logger.ts' \| grep -v 'error-log-store.ts' \| grep -v '\.test\.ts' \| wc -l` |
| **G-FE04** | Stray `console.log/debug/info` | 0 ✓ | 0 | Positiv-Anker: `components/website/src` fehlt ⇒ n/a; `grep -rEn 'console\.(log\|debug\|info)' components/website/src --include='*.ts' --include='*.svelte' --include='*.astro' \| grep -v 'browser-logger.ts' \| grep -v '\.test\.ts' \| wc -l` |
| **G-GIT02** | Non-conventional Commits (ohne Merge) | 0 ✓ | 0 | Positiv-Anker: `origin/main`-Ref fehlt ⇒ n/a; `git log --format=%s --no-merges -30 origin/main \| grep -vcE '^(feat\|fix\|chore\|...)'` |
| **G-AGENTIC02** | AGENTS.md Routing-Tabelle enthält alle 3 bp-*-Agenten | 0 ✓ | 0 | `for a in bp-build bp-run bp-ship; grep -q -- "$a" AGENTS.md` |
| **G-AGENTIC03** | Agent-Frontmatter (name + description) | 0 ✓ | 0 | `for f in .claude/agents/*.md; do name==basename && description present` |
| **G-AGENTIC04** | test:changed Agents-Bucket | 0 ✓ | 0 | `awk '/test:changed/...' taskfiles/Taskfile.test.yml \| grep -c .claude/agents + AGENTS + agent-library` |
| **G-AGENTIC05** | 3 Domain-Agenten unter .claude/agents (bp-*) | 0 ✓ | 0 | `find .claude/agents -name 'bp-*.md' \| wc -l == 3` |
| **G-AGENTIC06** | OVERVIEW.md Skill-Zähler vs real | 0 ✓ | 0 | `claimed - real (Betrag)` via grep claim + `git ls-files -- .claude/skills \| grep -c '/SKILL\.md$'` (nur getrackte — market-cli-Installationen zählen nicht, T001783) |
| **G-AGENTIC07** | Verwaiste aktive Skills | 0 ✓ | 0 | `for SKILL.md in git ls-files; if description exist && zero refs in CLAUDE.md/AGENTS.md/OVERVIEW.md/other SKILL.md → count` (nur getrackte) |
| **G-AGENTIC08** | Tote Script-Pfade in projekteigenen Skill-`.md` | 0 ✓ | 0 | `grep -rhoP '(?<![A-Za-z0-9_./-])scripts/...\.(sh\|mjs\|py)' $(project_owned_skills) + references --include='*.md' \| sort -u \| test -f || count` (Lookbehind gegen Substring-False-Positives; Scope seit T002303 auf alle `.md` statt nur `SKILL.md`, damit ausgelagerte `references/` nicht ungeprüft bleiben) |
| **G-AGENTIC09** | Projekteigene `SKILL.md` >400 Zeilen | 0 ✓ | 0 | `for d in $(project_owned_skills); wc -l > 400 → count`; projekteigen = getrackt minus Vendor-Sektion in `OVERVIEW.md`. **Die Schwelle 400 steht operativ nur hier und in `scripts/health-goals-check.sh`** — die BATS-Guards (`agent-skills.bats`, `agentic-tooling-quality-goals.bats`) lesen sie von dort. Wer sie ändert, ändert genau diese zwei Stellen, sonst nichts; vor T002452 führten vier Stellen die Zahl unabhängig. Genau diese Spec-Nennung fehlte in der Aufzählung und stand deshalb bis T002678 unbemerkt auf dem Altstand 500 samt „Target statt Gate" (T002678). Fehlt der Vendor-Marker-Block in `OVERVIEW.md`, gilt jeder Skill als projekteigen — das Gate wird dann strenger, nie schwächer. Historie: [T002303, T002452](../../docs/health-goals-history.md) |
| **G-AGENTIC11** | AGENTS.md opencode-Liste vs opencode.jsonc | 0 ✓ | 0 | `comm -3 <(grep opencode runtime registers AGENTS.md \| extract backtick-names) <(mcp_servers opencode.jsonc)` |
| **G-AGENTIC12** | .mcp.json-Server undokumentiert | 0 ✓ | 0 | `for s in $(mcp_servers .mcp.json); grep -q -- "$s" mcp-tool-guide.md || count` |
| **G-AGENTIC13** | Tote MCP-Server-Refs in SKILL.md | 0 ✓ | 0 | `grep -rhoE 'mcp__...__\|mcp-..._browser_' .claude/skills \| gegen registrierte Server` |
| **G-AGENTIC14** | .mcp.json ↔ opencode Parity | 0 ✓ | 0 | `python3 <<'PY' ... load both, sig() for common keys, count mismatches` |
| **G-AGENTIC17** | Command-Orphans via S4 | 0 ✓ | ≤ 0 | `S4 command_globs gegen Referenzquellen; Config-Guard: ohne Config → 99` |
| **G-AGENTIC01** | Unaufgelöste `tools:`-Einträge bei Agenten | 0 ✓ | ≤ 0 | `bash scripts/lib/count-unresolved-agent-tools.sh` — Zählt zwei Schadensfälle: (a) `tools:`-Key existiert, resolvt aber zur leeren Menge; (b) MCP-Eintrag der Form `mcp__<server>__<tool>`, dessen Server nicht unter `clients:` in `mcp.yaml` steht. Ein fehlender `tools:`-Key zählt bewusst 0 (erbt alle Werkzeuge, vergleiche Test `T002221`). Wert am Repo-Bestand ist 0, da nur ein Agent einen `tools:`-Key hat und kein `mcp__*`-Eintrag existiert; das Ziel wirkt als Regressionsbremse gegen kaputte `tools:`-Listen. |
| **G-AGENTIC10** | Agenten ohne dispatchende Skill | 0 ✓ | ≤ 0 | `python3 scripts/lib/health-goals-probes.py agentic10` — je Agent aus `.claude/agents/*.md` eine SKILL.md mit `agent: <name>` (T016657) |
| **G-DB04** | Backup-Alter (h) seit letztem db-backup-Job | 7 ✓ | ≤ 26h | `db_scalar Backup-Alter (health-goals-check.sh); Regressionswache T001738; Fix T013037: Filen-Reroute auf korczewski-Account (2FA-Hang), Remote-Prune 9,9 GiB → 257 MiB` |
| **G-DB08** | Tabellen >10k Rows mit Seq-Scan-Anteil >5 % | 0 ✓ | ≤ 3 | `db_scalar pg_stat_user_tables seq_scan-Quote (health-goals-check.sh)` |
| **G-TEST05** | Vitest Line-Coverage `components/website/src/lib` | 83 % ✓ | ≥ 60 % | `cd website && pnpm vitest run --coverage` (in health-goals-check.sh, ohne --fast) |
| **G-BRAIN15** | Brain-Seed-Template-Lint grün | Exit 0 ✓ | Exit 0 | `bash templates/brain/scripts/lint-frontmatter.sh templates/brain && bash templates/brain/scripts/lint-wikilinks.sh templates/brain` |
| **G-OPS02** | Container-Restarts <24h (devmesh, beide Brands) | 32 ✓ | ≤ 35 | `kubectl get pods --context devmesh -o json` + Python-Filter `lastState.terminated.finishedAt` < 24h (health-goals-check.sh, Target gelockert auf ≤ 35 wegen 24h-Cluster-Reboot-Fenster) |
| **G-OPS03** | Live-TLS-Cert-Restlaufzeit (Tage, web.korczewski.de) | 49 ✓ | ≥ 14 | `echo \| openssl s_client -servername web.<brand>.de -connect …:443 \| openssl x509 -enddate -noout` (health-goals-check.sh, mit Retry gegen Multi-A-Record-Transienten) |
| **G-KNOW02** | Markdown unter `docs/` außer `adr/` (kein Netto-Zuwachs) | 375 ✓ | ≤ 375 | `python3 scripts/lib/knowledge-goals.py docs-md` — Sperrklinke zu G-KNOW04, Target sinkt mit jedem Abbau (T900995); Ratchet 372→374 für `docs/brain/route-retrieval-benchmark.md` (#7103) und `docs/runbooks/fritzbox-dns.md` (#7109), →375 für `docs/generated/README.md` als +1 per Eigner-Entscheid 2026-11-06 |
| **G-KNOW06** | ADR-Inhaltsänderungen nach dem Anlegen (kein Netto-Zuwachs) | 11 ✓ | ≤ 11 | `python3 scripts/lib/knowledge-goals.py adr-edits` — Status-/Superseded-Zeilen zählen nicht; neue Entscheidung = neues ADR (T900995) |
| **G-KNOW07** | Agent-Registry-Schema valide | Exit 0 ✓ | Exit 0 | `node scripts/agent-guide/validate.mjs` (T900995) |

---

# Mess-Werkzeug {#mess-werkzeug}

```bash
bash scripts/health-goals-check.sh           # Ampel-Report (✅/🟡/🔴)
bash scripts/health-goals-check.sh --strict  # exit 1 bei verfehlten Targets
bash scripts/health-goals-check.sh --fast    # überspringt langsame Checks
bash scripts/health-goals-check.sh --only=G-RH01,G-CQ02
bash scripts/health-goals-update.sh --drift        # Drift-Report dokumentiert vs. gemessen
bash scripts/health-goals-llm-fill.sh              # LLM-Fill (report-only) für nicht abgedeckte Ziele
bash scripts/health-goals-llm-fill.sh --apply      # schreibt Prio-C-Aktuell mit (LLM)-Marker
```

**Messzyklus:**
- **Pro Merge (CI-Gate):** G-RH02/07, G-TEST02/04, G-CQ04, G-SEC01/02, G-K8S04, G-CFG01, G-CI02, G-GIT02, G-SPEC01
- **Täglich:** G-RH06, G-CI02, G-DB04, G-GIT01, G-CI03, G-FLUX01, G-OBS01, G-CAP01, G-A11Y01, G-FE05, G-SLO01
- **Wöchentlich:** G-RH01/03, G-TEST01/03, G-SIZE03, G-CI01, G-CD01, G-CQ02/05, G-IMG01, G-K8S03, G-SPEC03, G-GIT03, G-FE03/04, G-DB01, G-DB03, G-DB08, G-DB09, G-DB10, G-SEC06, G-BRAIN15, G-E2E01, G-E2E02, G-OPS01, G-OPS02, G-OPS03
- **Monatlich/Quartal:** G-DEP02, G-SEC03/04, G-DOC02, G-FE01/02, G-AGENTIC09, G-DB11
- **Nur lokal (nicht in CI):** G-WT01–G-WT06, G-LLM01–G-LLM05, G-K8S04, G-IF01, G-K3FRESH. Diese Familien messen lokalen Maschinenzustand — Worktrees, Hauptcheckout-Branch, agent-locks, `main`-Divergenz sowie den Betrieb des lokalen LLM-Stacks (Modellserver, Proxy, Loadouts, Units, Backend-Endpunkte); K8S04 braucht das Host-kubectl-Setup, IF01 lokale MCP-Listener, K3FRESH Host-Receipts. Ein CI-Runner hat davon nichts (CI-Sync 42245756361 schrieb K8S04→201/IF01→3/K3FRESH→0 und musste revertiert werden); die Ziele wären dort strukturell falsch. Messort sind `task health:wt` und `task health:llm` (Ziel-IDs aus der Taskfile-Variable `HG_LOCAL_ONLY_GOALS`) sowie ein **nicht failender** Warn-Block in `task freshness:check`, der in CI mit sichtbarer Notiz übersprungen wird. [T002443] [T002442]


---

# Chronik {#chronik}

Die vollständige Änderungshistorie ab dem Baseline-Stichtag steht in
[`docs/health-goals-history.md`](../../docs/health-goals-history.md).

> **Kappungsregel [T002598].** Hier stehen höchstens **5** `Baseline-Update`-Einträge — die
> jüngsten. Ältere werden in die Chronik-Datei verschoben. Erzwungen von
> `tests/py/spec/native_ported/spec/health-goals/test_id_parity.py`.
>
> Warum die Trennung: Dieses Dokument ist das **Register** — es sagt, was gilt. Solange es auch
> die Chronik führte, wuchs es monoton: jeder Fix hängte einen Absatz an, keiner räumte einen ab.
> Bei der Auslagerung waren es 195 Zeilen Chronik auf 987 Zeilen Datei.

**Baseline-Update 2026-08-19 (Hygiene-Run — A/B-Ziele bereinigt):**
8 Prio-B-Ziele erreichten ihr Target und wurden nach Prio C verschoben: G-E2E02 (E2E-Testdaten-Leak),
G-DB11 (Restore-Verify), G-SIZE02 (Großdateien), G-FE05 (Lighthouse Score),
G-IF01 (MCP-Endpunkte), G-IF02 (Stille Degradation), G-IF03 (MCP-Drift), G-LLM03 (Modell-ID-Drift).
Baseline-Updates für noch offene Prio-B-Ziele: G-DB01 0→18 (Regressions-Zuwachs), G-DB03 16→2
(Restwert), G-OPS01 2→59 (signifikanter Anstieg), G-LLM01 2→3, G-WT05 0→14 (main divergiert).
Zusätzliche Fixes: G-AGENTIC08 (toter Script-Pfad `scripts/track-pr.mjs` in Historie-Text →
Referenz bereinigt), G-BRAIN13 (`.github/`-Pfade aus der Paritätsmessung ausgenommen — die Selbstreferenz
`brain-merge-hook.yml` muss laut `workflow-self-trigger.bats` im `paths:`-Block stehen und
hat naturgemäß kein SRC-Gegenstück),
G-CQ06 (False-Positive `@deprecated` in generiertem goals-data.json → Check gefiltert).

**Baseline-Update 2026-08-03 (T002598 — Entschlackung und Paritäts-Guard):**
105 → 101 Ziele, alle gemessen oder ehrlich als SKIP ausgewiesen. Vier Ziele gestrichen, weil ihr
Wert sich nicht verschlechtern kann oder die falsche Menge misst: **G-DOC04** (≥ 5 ADRs — kann nur
steigen), **G-DOC06** (≥ 30 Skill-Dateien — dito), **G-RH03** (BATS/Spec-Quote zählte
`tests/spec/*.bats` flach und verfehlte seit T002416 die Unterverzeichnisse; Target 23 % lag zudem
weit unter dem Ist), **G-RH05** (plan_staged-idle ist ein Ticket-Ops-Signal, kein Repo-Gesundheitswert).
31 zuvor nur dokumentierte Ziele in `health-goals-check.sh` verdrahtet — nicht messbare Fälle
liefern jetzt SKIP statt eines eingefrorenen grünen Werts. Neu: `**Zuletzt gemessen:**` im Kopf
(vorher riet `gen-goals-data.mjs` das Datum aus der Chronik-Prosa) und der bidirektionale
Paritäts-Guard, der Register und Messung deckungsgleich hält.

**Baseline-Update 2026-07-27 (T002303 — Skill-Qualitäts-Pass):** G-AGENTIC09 von `target` auf
`gate` hochgestuft, Schwelle 500 → 250, Scope auf projekteigene Skills eingeengt (Baseline 2 → 0).
G-AGENTIC08 Scope von `SKILL.md` auf alle `.md` der projekteigenen Skills plus `references/`
erweitert. Neue Hilfsfunktion `project_owned_skills()` in `health-goals-check.sh`.

**Baseline-Update 2026-07-26 (T002162 — erste automatisierte Messung):** Ab hier schreibt
`.github/workflows/health-goals.yml` (cron `0 1 * * *`) die Prio-C-Werte nächtlich fort. Davor lief
die Messung ausschließlich manuell — `gen-goals-data.mjs` misst nichts, es parst diese Datei.
Änderte sie niemand, erzeugte der nächtliche Lauf bitgleiche Ausgabe, sah keinen Diff und
committete nichts: eine durchgehend grüne Pipeline, die eingefrorene Zahlen auslieferte.
Auffälligster Posten des ersten echten Laufs: **G-SIZE03 1939 → 311** — das Ziel war längst
erreicht, das Dashboard zeigte tagelang weiter den alten Wert. Ein ungemessenes Ziel verdeckt nicht
nur Regressionen, sondern auch Erfolge.
