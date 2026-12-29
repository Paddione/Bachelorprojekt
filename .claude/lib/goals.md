# Repository Health Goals

Quantifizierbare Ziele für die strukturelle Gesundheit des Repos.
Ein Ziel ohne reproduzierbaren Mess-Befehl ist kein Ziel, sondern ein Wunsch.

**Baseline-Stichtag:** `2026-07-01` · **Zuletzt gemessen:** `2026-12-29` · **Dashboard:** Homepage-Section `#health`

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
> **ID-Konvention.** Neue Ziele nutzen domänenspezifische Präfixe. Stillgelegte IDs werden nicht
> wiederverwendet (Liste: dotfiles `scripts/health-retired.json`).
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

4. **Das Ziel war einen Monat lang nie rot.** Am 2026-12-24 fielen so 98 der damals 114 Ziele
   dieses Registers weg (Eigner-Entscheid, dotfiles-Goal `health-goals-ausduennen`).

**Verfehlt ist rot.** Eine Zwischenstufe „im Plan“ gibt es nicht mehr, auch nicht ohne Baseline.
Karenzzeiten und „dauerhaft nicht messbar“ wertet der Collector auf dem Host aus
(dotfiles `scripts/health_grace.py`).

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

## G-E2E01 — Nightly-E2E-Erfolgsrate (e2e.yml, letzte 14 Läufe): 0 % → ≥ 90 %

**Was:** Anteil erfolgreicher Läufe des nächtlichen Playwright-E2E-Workflows (`e2e.yml`,
beide Brands auf fleet) über die letzten 14 Läufe. G-CI01–03 messen ausschließlich `ci.yml` —
die E2E-Suite lief zum Aufnahme-Zeitpunkt **14/14 rot** (Auth-Token/CRON_SECRET-Drift, Fix
in Arbeit auf `fix/e2e-auth-token-and-cron-secret`), ohne dass irgendein Goal es sichtbar
machte. Genau diese Lücke schließt das Ziel.

```bash
gh run list --workflow e2e.yml --limit 14 --json conclusion \
  | python3 -c "import json,sys; r=[x['conclusion'] for x in json.load(sys.stdin) if x.get('conclusion')]; print(round(100*sum(1 for c in r if c=='success')/len(r)) if r else 'n/a')"
```

> **A · Baseline:** 71 → 79 → 86 → 93 → 100 → 93 · **Target:** ≥ 90 · **Aufwand:** mittel · **Messzyklus:** wöchentlich · **Reproduzierbar:** ja · **Ticket:** T002063 (Aufnahme; Suite-Fix läuft separat über `fix/e2e-auth-token-and-cron-secret`) — **Root-Cause 2026-07-25:** DNS-Auflösung `EAI_AGAIN web.korczewski.de` in CI-Runnern (globalSetup/globalTeardown `fetch` schlägt fehl); zweitens 401 auf Ingest-Endpoint (`INGEST_TOKEN`-Secret prüfen) — **Fix 2026-07-25:** PR #3207 gefixt (global-db-cleanup.ts fängt Network-Errors ab; ingest-e2e.ts akzeptiert E2E_INGEST_TOKEN)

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

## G-CI03 — CI Pipeline p95 Duration (min): 3 → 22

**Was:** 95-Perzentil der Wall-Clock-Dauer der letzten 20 `ci.yml`-Läufe auf `main`
(`createdAt` → `updatedAt`, inkl. Queue-Zeit). Steht für die teuerste Verzögerung, die ein
PR-Erlebnis spürt — der Median würde die Tail-Latenz verdecken. Lief bei dieser
Re-Bewertung mit 9 knapp unter Target, beim zweiten Messlauf derselben Sitzung bereits bei
22 (die 20er-Fenster sind noch nicht voll, ein neu hinzugekommener langsamer Lauf verschiebt
das p95 stark) — mit dokumentiertem `3 ✓`. Dieselbe Ursache wie bei G-DB11: gewachsene Werte
wurden in Prio C nie rot, die `Aktuell`-Spalte blieb auf dem Aufnahmewert stehen.

> **B · Baseline:** 6 → 4 → 5 → 4 → 3 → 4 · **Target:** ≤ 8 · **Aufwand:** mittel · **Messzyklus:** täglich · **Reproduzierbar:** ja · **Ticket:** T900380

```bash
gh run list --workflow ci.yml --branch main --limit 20 --json createdAt,updatedAt \
  | python3 -c "import json,sys; from datetime import datetime; \
runs=json.load(sys.stdin); p=lambda ts: datetime.fromisoformat(ts.replace('Z','+00:00')); \
d=sorted((p(r['updatedAt'])-p(r['createdAt'])).total_seconds()/60 for r in runs if 'updatedAt' in r); \
print(f'{d[int((len(d)-1)*0.95)]:.0f}')"
```

Bewusst `gh` statt `gh-axi`: `gh-axi run list` kennt kein `--json`-Pendant für
`run list` (T001910). Ohne Netz/`gh`-Auth ist das Ergebnis `n/a`, nicht 0.

## G-SEC06 — Unwaived Critical CVEs in gepinnten Container-Images: 0 (Ziel 0)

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

> **B · Baseline:** 8 → 6 (−79 % via T001949; −2 via T002184 LiveKit-Entfernung) → 18 → 5 → 2 → 3 → 0 (2026-12-26: SOTA expiring .trivyignore.yaml für upstream-blockierte CVEs) · **Target:** 0 ·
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

# Priorität C — Green Gates {#prio-c}

Auf Target, nur halten. `bash scripts/health-goals-check.sh` prüft die ✅-reproduzierbaren.

| ID | Ziel | Aktuell | Target | Basis-Messung |
|----|------|---------|--------|---------------|
| **G-CAP01** | PVC Storage Headroom <20 % | 4 ⚠ | 0 | `python3 scripts/lib/runtime-health-measure.py capacity` (Prometheus auf devmesh über den API-Server) — `workspace` + `workspace-korczewski` |

| ID | Ziel | Aktuell | Target | Basis-Messung |
|----|------|---------|--------|---------------|
| **G-SLO01** | Öffentliche HTTP-Verfügbarkeit, 7 Tage | 1000 ‰ ✓ | ≥ 995 ‰ | `probe_success` (korczewski), ≥1900 Samples je Serie → `python3 scripts/lib/runtime-health-measure.py slo` (Prometheus auf devmesh über den API-Server) |
| **G-K3FRESH** | K3-Codegraph-Index frisch | 1 ✓ | 1 | `k3_freshness_flag` (scripts/lib/health-goals-measure.sh) — `cbm-freshness.py status`, Fail-closed: nicht messbar ⇒ 0 (T002430) |
| ~~**G-DB06**~~ | ~~Orphan-Rows (3 FK-Paare)~~ — retiriert mit dem Ticket-Retirement (2026-10-14, Schema dropped) | — | — | — |
| **G-CI02** | Rote main-HEAD-Läufe | 0 ✓ | 0 | `gh-axi run list --workflow ci.yml --branch main --limit 5 \| grep -c failure` |
| **G-AGENTIC07** | Verwaiste aktive Skills | 0 ✓ | 0 | `for SKILL.md in git ls-files; if description exist && zero refs in CLAUDE.md/AGENTS.md/OVERVIEW.md/other SKILL.md → count` (nur getrackte) |

---

# Mess-Werkzeug {#mess-werkzeug}

```bash
bash scripts/health-goals-check.sh           # Ampel-Report (✅/🟡/🔴)
bash scripts/health-goals-check.sh --strict  # exit 1 bei verfehlten Targets
bash scripts/health-goals-check.sh --fast    # überspringt langsame Checks
bash scripts/health-goals-check.sh --only=G-CI02,G-SEC06
bash scripts/health-goals-update.sh --drift        # Drift-Report dokumentiert vs. gemessen
bash scripts/health-goals-llm-fill.sh              # LLM-Fill (report-only) für nicht abgedeckte Ziele
bash scripts/health-goals-llm-fill.sh --apply      # schreibt Prio-C-Aktuell mit (LLM)-Marker
```

**Messzyklus:**
- **Täglich im Nightly (`health-goals.yml`):** G-E2E01, G-CI02, G-CI03, G-SEC06, G-AGENTIC07
- **Laufend auf dem Host (nicht in CI):** G-WT01–G-WT05, G-LLM01, G-K3FRESH, G-OPS01, G-CJ01, G-CAP01, G-SLO01. Diese Ziele messen Maschinen- und Cluster-Zustand, den ein CI-Runner nicht sieht. Messort sind der Collector (`dotfiles scripts/repo_health_collect.py`), `task health:wt` und `task health:llm` (Ziel-IDs aus `HG_LOCAL_ONLY_GOALS`) sowie ein **nicht failender** Warn-Block in `task freshness:check`. [T002443] [T002442]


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

**Baseline-Update 2026-12-24 (Ausdünnung und Härtung):** 16 Ziele bleiben. Schwellen auf Ist plus
Reserve: G-E2E01 50 → 90 %, G-CI03 12 → 8 min. G-OPS01, G-CJ01, G-CAP01 und G-SLO01 misst nur noch
der Host. Der Nightly bricht ab, wenn eines seiner Ziele nicht messbar ist.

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
