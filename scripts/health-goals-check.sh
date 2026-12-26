#!/usr/bin/env bash
# health-goals-check.sh — Ampel-Report für die reproduzierbaren Ziele aus .claude/lib/goals.md
#
# Prüft die als "Reproduzierbar: ✅" markierten Health-Ziele gegen ihre Targets und gibt
# einen Ampel-Report aus. Zwei Klassen:
#   GATE   — Policy-/Halte-Ziele, die grün sein MÜSSEN (Verstoß ⇒ exit 1)
#   TARGET — Reduktionsziele "in Arbeit" (zeigen Fortschritt; exit 1 nur mit --strict)
#
# Nicht abgedeckt: die als "Reproduzierbar: eingeschränkt" markierten Ziele (Shallow-Clone-
# DORA, netz-/datumsabhängige Audits, gleitende CI-Fenster, Tool-Setup-/Cluster-Checks).
# Siehe .claude/lib/goals.md → "Mess-Disziplin".
#
# Usage: bash scripts/health-goals-check.sh [--strict] [--fast] [--quiet] [--only=ID,ID]
#   --strict   auch verfehlte TARGETs ⇒ exit 1
#   --fast     überspringt langsame Checks (task env:validate, kustomize-Parse)
#   --quiet    nur die Zusammenfassung
#   --only=…   nur die genannten Ziel-IDs prüfen (kommagetrennt, z.B. --only=G-CI02,G-SEC06)
#
# HG_RUN_COMPLETE_FILE=<path>  wenn gesetzt, wird nach dem letzten Messlauf "complete" geschrieben
#                        (nur ein vollständig durchgelaufener Lauf ist ein gültiges Messpaket)
# HG_VALUES_FILE=<path>  wenn gesetzt, hängt jede gemessene (nicht übersprungene) Zeile als
#                        "<id> <actual> <cmp> <target>" an <path> an — Rohdaten für
#                        scripts/health-goals-update.sh, ohne dieses Skripts Report-Verhalten
#                        zu ändern.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$REPO_ROOT" || { echo "Bachelorprojekt-Root nicht auflösbar: $REPO_ROOT" >&2; exit 2; }

STRICT=0; FAST=0; QUIET=0; ONLY=""
for a in "$@"; do case "$a" in
  --strict) STRICT=1 ;;
  --fast)   FAST=1 ;;
  --quiet)  QUIET=1 ;;
  --only=*) ONLY=",${a#*=}," ;;
  -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) echo "unbekanntes Flag: $a" >&2; exit 2 ;;
esac; done

# Mess-Helfer (Defln. + Variablen-Vorgaben, keine Ausfuehrung) [T900380]: ausgelagert,
# damit die row()-Zeilen das S1-Budget nicht mit Logik aufzehren.
. "$(dirname "${BASH_SOURCE[0]}")/lib/health-goals-measure.sh"

# T013306: row() filtert erst die REPORTING-Zeile — die $(…)-Messsubstitution
# wäre trotzdem gelaufen, ein gezielter --only-Rescan hätte also Vollscan-Kosten
# (Vitest-Coverage, pnpm audit/outdated, kubectl, gh). want() wird als Präfix an
# den TEUREN Messstellen verwendet; reine Datei-Zähler bleiben unguarded.
want() { [ -z "$ONLY" ] || [[ "$ONLY" == *",$1,"* ]]; }

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
  C_G=$'\e[32m'; C_Y=$'\e[33m'; C_R=$'\e[31m'; C_D=$'\e[2m'; C_B=$'\e[1m'; C_X=$'\e[0m'
else C_G=; C_Y=; C_R=; C_D=; C_B=; C_X=; fi

PASS=0; OPEN=0; GATEFAIL=0; SKIP=0

# row <kind> <id> <actual> <cmp> <target> <desc...>
#   kind: gate | target ; cmp: le | ge | eq ; actual="-" ⇒ SKIP (nicht messbar)
row() {
  local kind="$1" id="$2" actual="$3" cmp="$4" target="$5"; shift 5; local desc="$*"
  if [ -n "$ONLY" ] && [[ "$ONLY" != *",$id,"* ]]; then return; fi
  local ok status icon
  if [ "$actual" = "-" ]; then
    SKIP=$((SKIP+1)); status="${C_D}SKIP${C_X}"; icon="·"
    [ "$QUIET" = 0 ] && printf "  %s %-9s %s%-22s%s %s\n" "$icon" "$id" "$C_D" "n/a" "$C_X" "$desc (nicht messbar)"
    return
  fi
  # T900380: ein nicht-numerischer Messwert (leer, mehrzeilig, Text) ist KEIN
  # Ergebnis. Ohne diesen Guard fiel er in den `*) ok=0`-Zweig und erschien als
  # 🟡 mit LEERER Zahl — nicht unterscheidbar von einer echten Verletzung. Genau
  # das war der stille Ausfall von runtime_measure (T013916-Muster 3): alle 15
  # Ziele meldeten "unerfuellt", ohne dass ein Messfehler sichtbar wurde.
  case "$actual" in
    ''|*[!0-9]*)
      printf "  WARNUNG: %s liefert einen nicht-numerischen Messwert ('%s') — als n/a gezaehlt, nicht als Verletzung\n" \
        "$id" "$(printf '%s' "$actual" | tr '\n' ' ')" >&2
      SKIP=$((SKIP+1))
      [ "$QUIET" = 0 ] && printf "  %s %-9s %s%-22s%s %s\n" "·" "$id" "$C_D" "n/a" "$C_X" "$desc (Messwert unbrauchbar)"
      return ;;
  esac
  case "$cmp" in
    le) [ "$actual" -le "$target" ] && ok=1 || ok=0 ;;
    ge) [ "$actual" -ge "$target" ] && ok=1 || ok=0 ;;
    eq) [ "$actual" -eq "$target" ] && ok=1 || ok=0 ;;
    *)  ok=0 ;;
  esac
  [ -n "${HG_VALUES_FILE:-}" ] && printf '%s %s %s %s\n' "$id" "$actual" "$cmp" "$target" >> "$HG_VALUES_FILE"
  local cmpsym; case "$cmp" in le) cmpsym="≤" ;; ge) cmpsym="≥" ;; eq) cmpsym="=" ;; esac
  local valstr; valstr=$(printf "%s (Ziel %s%s)" "$actual" "$cmpsym" "$target")
  if [ "$ok" = 1 ]; then
    PASS=$((PASS+1)); icon="${C_G}✅${C_X}"
  elif [ "$kind" = gate ]; then
    GATEFAIL=$((GATEFAIL+1)); icon="${C_R}🔴${C_X}"
  else
    OPEN=$((OPEN+1)); icon="${C_Y}🟡${C_X}"
  fi
  [ "$QUIET" = 0 ] && printf "  %b %-9s %-22s %s\n" "$icon" "$id" "$valstr" "$desc"
}

[ "$QUIET" = 0 ] && printf "%sRepository-Health — reproduzierbare Ziele (.claude/lib/goals.md)%s\n\n" "$C_B" "$C_X"

# ── GATES (müssen grün sein) ───────────────────────────────────────────────────
[ "$QUIET" = 0 ] && printf "%sGATES (Policy/Halten)%s\n" "$C_B" "$C_X"
row gate G-AGENTIC07 "$(
  c=0
  # SSOT: agentic-resources-Repo, lokal materialisiert:
  # .claude/skills ist ein Symlink-Spiegel. -R folgt den Skill-Links.
  for f in .opencode/skills/*/SKILL.md; do
    [ -f "$f" ] || continue
    d=$(echo "$f" | sed 's#.opencode/skills/##;s#/SKILL.md##'); base=$(basename "$d")
    awk 'BEGIN{f=0}/^---$/{f++;next} f==1&&/^description:/{print 1;exit}' "$f" | grep -q 1 || continue
    n=$( { grep -rl -- "$base" CLAUDE.md AGENTS.md .opencode/skills/OVERVIEW.md 2>/dev/null
           grep -Rl --include=SKILL.md -- "$base" .opencode/skills 2>/dev/null | grep -v "$d/SKILL.md"; } | sort -u | wc -l)
    [ "$n" -eq 0 ] && c=$((c+1))
  done; echo $c
)" eq 0 "Verwaiste aktive Skills (keine Referenzquelle, nur materialisierte)"
want G-CI02 && row gate   G-CI02 "$([ "$FAST" = 1 ] && echo '-' || { o=$(gh_json 60 run list --workflow ci.yml --branch main --limit 5 --json conclusion) && python3 -c "import json,sys; print(sum(1 for x in json.loads(sys.argv[1]) if x.get('conclusion')=='failure')) if sys.argv[1] else print('-')" "$o" 2>/dev/null || echo '-'; })" eq 0 "Rote main-HEAD-Laeufe (letzte 5)"

# ── TARGETS ────────────────────────────────────────────────────────────────────
[ "$QUIET" = 0 ] && printf "\n%sTARGETS%s\n" "$C_B" "$C_X"
want G-E2E01 && row target G-E2E01 "$(e2e_success_rate)" ge 90 "Nightly-E2E-Erfolgsrate e2e.yml (%, letzte 14 Läufe)"
want G-CI03 && row target G-CI03 "$(
  if [ "$FAST" = 1 ]; then echo "-"; else
    # gh-axi hat kein --json-Pendant fuer `run list` (nur --fields) — hier bewusst `gh` direkt,
    # siehe .claude/skills/references/gh-axi.md ("Wann gh statt gh-axi").
    gh_ok=0; out=$(gh run list --workflow ci.yml --branch main --limit 20 --json createdAt,updatedAt 2>/dev/null) || gh_ok=1
    if [ "$gh_ok" = 1 ] || [ -z "$out" ]; then echo "-"; else
      echo "$out" | python3 -c "
import json,sys
from datetime import datetime
runs=json.load(sys.stdin)
def parse(ts):
    return datetime.fromisoformat(ts.replace('Z','+00:00'))
durations=[(parse(r['updatedAt'])-parse(r['createdAt'])).total_seconds()/60 for r in runs if 'updatedAt' in r]
durations.sort(); p95=durations[int((len(durations)-1)*0.95)] if durations else 0; print(f'{p95:.0f}')
" 2>/dev/null || echo "-"
    fi
  fi
)" le 8 "CI Pipeline p95 Duration (min, letzte 20 Runs auf main)"

# G-SEC06 läuft im Nightly; lokal nur mit installiertem Trivy.
if [ "$FAST" = 0 ] && command -v trivy >/dev/null 2>&1; then
  want G-SEC06 && row target G-SEC06 "$(trivy_image_cves)" le 0 "Unwaived CRITICAL CVEs gepinnter Images (trivy-scan.sh, ignore-unfixed + .trivyignore.yaml)"
else
  row target G-SEC06 "-" le 0 "Container CVEs (erfordert Trivy — nicht messbar)"
fi

# Live-Betrieb: misst nur der Host (HG_LOCAL_ONLY_GOALS), ein CI-Runner erreicht devmesh nicht.
want G-OPS01 && row target G-OPS01 "$(ops_kubectl_count not_ready)" le 0 "Pods nicht Running/Ready, exkl. Job-Pods (devmesh, beide Brand-Namespaces)"
want G-CJ01 && row target G-CJ01 "$(bash scripts/lib/cronjob-check.sh 2>/dev/null || echo -)" le 0 "CronJob-Lauf erfolgreich, nicht nur frisch"
want G-CAP01 && row target G-CAP01 "$(runtime_measure capacity)" le 0 "Produktive PVCs mit weniger als 20% freiem Speicher"
want G-SLO01 && row target G-SLO01 "$(runtime_measure slo)" ge 995 "7-Tage-Verfügbarkeit beider Brand-Health-Endpunkte (Promille)"
want G-LLM01 && row target G-LLM01 "$(llm_measure server-availability)" le 0 "Modellserver-Verfügbarkeit (exclusiveGroup-bewusst, /livez-Anker)"

# Fail-closed: 0 heißt nicht frisch, "-" heißt nicht messbar.
want G-K3FRESH && row target G-K3FRESH "$(k3_freshness_flag)" eq 1 "K3-Index frisch laut cbm-freshness-Receipts"

want G-WT01 && row target G-WT01 "$(wt_measure main-checkout)"       le 0 "Hauptcheckout auf main und sauber (binär: 0=ok)"
want G-WT02 && row target G-WT02 "$(wt_measure stale-worktrees)"     le 0 "Veraltete Worktrees (HEAD gemergt oder >14d inaktiv)"
want G-WT03 && row target G-WT03 "$(wt_measure orphan-locks)"        le 0 "Verwaiste Agent-Locks (Heartbeat abgelaufen oder Halter weg)"
want G-WT04 && row target G-WT04 "$(wt_measure unsafe-worktrees)"    le 0 "Löschbereite Worktrees mit ungesicherter Arbeit"
want G-WT05 && row target G-WT05 "$(wt_measure main-divergence)"     le 0 "Lokaler main hinter origin/main (Commits)"

# Der Guard tests/py/spec/native_ported/spec/health-goals/test_id_parity.py hält goals.md und
# diese Datei deckungsgleich. Nicht ermittelbar heißt "-" (SKIP), nie 0.

# ── Zusammenfassung ────────────────────────────────────────────────────────────
TOTAL=$((PASS+OPEN+GATEFAIL+SKIP))
printf "\n%s──────────────────────────────────────────%s\n" "$C_D" "$C_X"
printf "%bZusammenfassung%b (%d geprüft): %s%d ✅ erreicht%s · %s%d 🟡 offen%s · %s%d 🔴 Gate-Verstoß%s · %s%d · übersprungen%s\n" \
  "$C_B" "$C_X" "$TOTAL" "$C_G" "$PASS" "$C_X" "$C_Y" "$OPEN" "$C_X" "$C_R" "$GATEFAIL" "$C_X" "$C_D" "$SKIP" "$C_X"

[ -z "${HG_RUN_COMPLETE_FILE:-}" ] || printf 'complete\n' > "$HG_RUN_COMPLETE_FILE"
if [ "$GATEFAIL" -gt 0 ]; then
  printf "%b✗ %d Gate-Ziel(e) verletzt — Repo-Health regrediert.%b\n" "$C_R" "$GATEFAIL" "$C_X"; exit 1
fi
if [ "$STRICT" = 1 ] && [ "$OPEN" -gt 0 ]; then
  printf "%b✗ --strict: %d Target-Ziel(e) noch offen.%b\n" "$C_Y" "$OPEN" "$C_X"; exit 1
fi
printf "%b✓ Alle Gate-Ziele grün.%b\n" "$C_G" "$C_X"; exit 0
