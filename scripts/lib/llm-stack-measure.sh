#!/usr/bin/env bash
# llm-stack-measure.sh — einzige Messquelle für die G-LLM01 [T002442]
#
# Betriebszustand des lokalen LLM-Stacks. Jedes Subkommando gibt GENAU EINEN Wert auf
# stdout aus: eine nicht-negative Ganzzahl oder `n/a`. Exit 0 auch bei `n/a` — der
# Aufrufer unterscheidet über den WERT, nicht über den Status. Nur ein unbekanntes
# Subkommando beendet mit Exit 2.
#
#   server-availability  G-LLM01  exclusiveGroups ohne erreichbares Mitglied + gruppenlose
#                                 Loadout-Ports ohne Listener
#
# POSITIV-ANKER (T002356-M1): Jedes Subkommando prüft ZUERST seine Messgrundlage und gibt
# `n/a` aus, wenn sie fehlt. Eine nicht durchgeführte Messung darf niemals als `0`
# erscheinen — `scripts/health-goals-check.sh` zählt `n/a` als übersprungen, nicht als
# erreicht. Genau dieser Fehler (leere Liste ⇒ 0 ⇒ trivial grün) war der Anlass für T002442.
#
# HOST-ANKER: /livez des
# llm-proxy. Antwortet er nicht, ist die lokale LLM-Seite als Ganzes aus und die Messung
# meldet `n/a` statt einer Fehlerzahl. Bewusst /livez und nicht /health: /health beantwortet
# Readiness und meldet 503, sobald ein Prio-1-Backend tot ist — als Host-Anker gelesen würde
# ein degradierter Proxy das Ziel fälschlich stummschalten (T002281).
#
# KEIN `except: pass` ÜBER DEN GANZEN MESSKÖRPER: Ein Parse- oder Formfehler führt zu `n/a`,
# ein leeres Ergebnis nach erfolgreichem Parsen zu `0` — beide Fälle bleiben getrennt. Der
# Bestandsbefehl vermischte sie und deckte damit seinen eigenen AttributeError zu.
#
# Umgebungsvariablen — Overrides für Tests und Produktionsvorgaben:
#   LLM_PROXY_URL              llm-proxy-Basis-URL        (Vorgabe: http://127.0.0.1:18235)
#   LLM_MEASURE_LOADOUTS       Loadout-Registry-JSON      (Vorgabe: scripts/llm/loadouts.json)

set -uo pipefail

LLM_PROXY_URL="${LLM_PROXY_URL:-http://127.0.0.1:18235}"
LOADOUTS="${LLM_MEASURE_LOADOUTS:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/llm/loadouts.json}"

na() { printf 'n/a\n'; exit 0; }

# ── Gemeinsame Anker ──────────────────────────────────────────────────────────

# Host-Anker: /health oder /livez muss antworten. Rückgabe 1, wenn nicht.
_host_live() {
  curl -s -m 5 -o /dev/null -w '%{http_code}' "$LLM_PROXY_URL/health" 2>/dev/null | grep -q '^200$' || \
  curl -s -m 5 -o /dev/null -w '%{http_code}' "$LLM_PROXY_URL/livez" 2>/dev/null | grep -q '^200$'
}

# ── G-LLM01 — Modellserver-Verfügbarkeit ─────────────────────────────────────
cmd_server_availability() {
  _host_live || na
  python3 - "$LOADOUTS" <<'PY' || na
import json, sys, urllib.request
path = sys.argv[1]
try:
    with open(path) as f:
        data = json.load(f)
except Exception:
    print('n/a'); sys.exit(0)
loadouts = data.get('loadouts') if isinstance(data, dict) else None
if not isinstance(loadouts, list) or not loadouts:
    print('n/a'); sys.exit(0)
# Messgrundlage: mindestens ein Eintrag mit Port (nur aktivierte Loadouts).
ports = [l for l in loadouts if isinstance(l, dict) and l.get('port') and l.get('enabled') is not False]
if not ports:
    print('n/a'); sys.exit(0)

def alive(port):
    try:
        req = urllib.request.Request(f'http://127.0.0.1:{port}/health')
        return urllib.request.urlopen(req, timeout=5).status == 200
    except Exception:
        return False

# Gruppen: verfügbar, wenn mindestens ein Mitglied lebt. Gruppiert nach exclusiveGroup.
groups = {}
for l in ports:
    g = l.get('exclusiveGroup')
    groups.setdefault(g, []).append(l)

dead = 0
for g, members in groups.items():
    if g is None:
        # Gruppenlos: einzeln pro Port zählen.
        for m in members:
            if not alive(m['port']):
                dead += 1
    else:
        if not any(alive(m['port']) for m in members):
            dead += 1
print(dead)
PY
}

case "${1:-}" in
  server-availability) cmd_server_availability ;;
  -h|--help)
    sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'
    ;;
  *)
    echo "llm-stack-measure.sh: unbekanntes Subkommando '${1:-}'" >&2
    echo "erwartet: server-availability" >&2
    exit 2
    ;;
esac
