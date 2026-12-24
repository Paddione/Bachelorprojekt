#!/usr/bin/env bash
# health-goals-measure.sh — Mess-Helfer fuer scripts/health-goals-check.sh (T900380)
#
# Ausgelagerte Funktionsdefinitionen des Ampel-Reports. Der Report selbst (row-,
# want() und die Mess-Aufrufe) bleibt in health-goals-check.sh; hier steht nur,
# WIE gemessen wird.
#
# Wird per `source` in dieselbe Shell geladen — die Helfer teilen sich damit FAST,
# QUIET, ONLY und die unten gesetzten Namespace-Variablen mit dem Checker. Es sind
# ausschliesslich Definitionen und Variablen-Vorgaben, keine Ausfuehrung.
#
# Aufrufer: scripts/health-goals-check.sh (source, Zeile nach dem Flag-Parsing).
# Nicht eigenstaendig ausfuehrbar und nicht testbar ohne den Checker.

# ── Cluster-Runtime-Mess-Helfer (read-only; SKIP bei --fast oder Cluster unerreichbar) ──
OPS_CTX="${HG_OPS_CTX:-devmesh}"; OPS_NS_LIST="${HG_OPS_NS:-workspace workspace-korczewski}"
ops_kubectl_count() { # $1=not_ready — zählt über alle OPS-Namespaces
  [ "$FAST" = 1 ] && { echo "-"; return; }
  command -v kubectl >/dev/null 2>&1 || { echo "-"; return; }
  python3 - "$1" "$OPS_CTX" $OPS_NS_LIST <<'PY' 2>/dev/null || echo "-"
import json,subprocess,sys
ctx=sys.argv[2]; n=0
for ns in sys.argv[3:]:
    if ns == "workspace-korczewski" and subprocess.run(
        ["kubectl","get","kustomization","flux-korczewski","-n","flux-system","--context",ctx,"--request-timeout=5s","-o","jsonpath={.spec.suspend}"],
        capture_output=True,text=True).stdout.strip().lower() == "true": continue
    d=json.loads(subprocess.check_output(
        ["kubectl","get","pods","-n",ns,"--context",ctx,"--request-timeout=10s","-o","json"],
        stderr=subprocess.DEVNULL))
    for p in d["items"]:
        ph=p["status"].get("phase")
        cs=p["status"].get("containerStatuses",[])
        # Mishap-Rollup T012445 (#8): Job-Pods sind historische Debris, keine
        # Live-Degradation — ein durchgelaufener Cron-Job hinterlaesst Failed/
        # NotReady-Pods, die den G-OPS01-Zielwert dauerhaft aufblaehten.
        owners=p["metadata"].get("ownerReferences") or []
        if any(o.get("kind")=="Job" for o in owners): continue
        if ph=="Succeeded": continue
        if ph!="Running" or any(not c.get("ready") for c in cs): n+=1
print(n)
PY
}
e2e_success_rate() { # G-E2E01 — %-Erfolgsrate der letzten 14 e2e.yml-Läufe
  [ "$FAST" = 1 ] && { echo "-"; return; }
  command -v gh >/dev/null 2>&1 || { echo "-"; return; }
  local out; out=$(gh run list --workflow e2e.yml --limit 14 --json conclusion 2>/dev/null)
  [ -n "$out" ] || { echo "-"; return; }
  echo "$out" | python3 -c "
import json,sys
r=[x['conclusion'] for x in json.load(sys.stdin) if x.get('conclusion')]
print(round(100*sum(1 for c in r if c=='success')/len(r)) if r else '-')" 2>/dev/null || echo "-"
}
runtime_measure() { # fail-closed helper; fixture paths can be injected by tests/CI
  [ "$FAST" = 1 ] && { echo "-"; return; }
  # Bash expandiert ALLE Woerter einer Anweisung, BEVOR `local` die Variablen
  # anlegt. Weder `local a=… b="${a}…"` noch `local a=… b="${!a}"` ist daher
  # moeglich: der Verweis sieht die eigene Zuweisung nicht und bricht unter
  # `set -u` mit "unbound variable" bzw. "invalid indirect expansion" ab — die
  # Messung liefert dann still nichts und das Ziel meldet "unerfuellt" (das
  # Muster aus T013916, hier real aufgetreten: T900380). Drei Anweisungen, jede
  # liest nur bereits Zugewiesenes.
  local mode="$1" args=() suffix input_var input
  suffix="${1//-/_}"; input_var="HG_${suffix^^}_INPUT"; input="${!input_var:-}"
  [ -n "$input" ] && args=(--input "$input")
  # Prometheus auf devmesh über den Service-Proxy des API-Servers, ohne Port-Forward.
  HG_PROMETHEUS_KUBECTL="${HG_PROMETHEUS_KUBECTL-1}" \
    python3 scripts/lib/runtime-health-measure.py "$mode" "${args[@]}" 2>/dev/null || echo "-"
}
# ── LLM-Helfer (T002442: LLM-Stack-Betrieb) ──
# (die row-Aufrufe der G-LLM-Ziele stehen im Checker)
# Die Messlogik lebt ausschliesslich in scripts/lib/llm-stack-measure.sh — vorher standen
# dieselben Python-Bloecke doppelt (hier und in .claude/lib/goals.md) und drifteten auseinander.
#
# Das Skript meldet `n/a`, wenn die Messgrundlage fehlt; `row` erwartet dafuer `-` und zaehlt
# den Fall als uebersprungen statt als erreicht. llm_measure uebersetzt das wie wt_measure.
llm_measure() { # <subcommand>
  local v
  v="$(bash scripts/lib/llm-stack-measure.sh "$1" 2>/dev/null)" || { echo "-"; return; }
  case "$v" in
    ''|*[!0-9]*) echo "-" ;;
    *)           echo "$v" ;;
  esac
}
# ── Worktree-Helfer (T002443: Worktree- und Session-Hygiene) ──
# (die row-Aufrufe der G-WT-Ziele stehen im Checker)
# Die Messlogik lebt ausschliesslich in scripts/lib/wt-hygiene-measure.sh. Vorher standen
# dieselben Befehle doppelt — hier und als Shell-Block in .claude/lib/goals.md — und drifteten
# auseinander. Beide Stellen rufen jetzt nur noch dieses Skript auf.
#
# Das Skript meldet `n/a`, wenn die Messgrundlage fehlt; `row` erwartet dafuer `-` und zaehlt
# den Fall als uebersprungen statt als erreicht. Genau diese Uebersetzung leistet wt_measure —
# ein leerer oder nicht-numerischer Wert darf NIE als 0 durchgehen.
wt_measure() { # <subcommand>
  local v
  v="$(bash scripts/lib/wt-hygiene-measure.sh "$1" 2>/dev/null)" || { echo "-"; return; }
  case "$v" in
    ''|*[!0-9]*) echo "-" ;;
    *)           echo "$v" ;;
  esac
}
# --- Helfer: Trivy-Image-CVEs (G-SEC06) --------------------------------------
# Doku-Methode (goals.md): scripts/trivy-scan.sh über die gepinnte Image-Liste,
# gezählt werden CRITICAL mit --ignore-unfixed. Die alte Inline-Pipeline übergab
# alle Live-Images auf einmal an `trivy image` (nimmt nur EIN Image pro Aufruf)
# und scheiterte damit strukturell immer (usage error → n/a). Fail-closed: ohne
# trivy/jq oder ohne Scan-Basis → '-', kein trivial-grünes 0.
trivy_image_cves() { # G-SEC06 — CRITICAL-CVEs der gepinnten Images
  [ "$FAST" = 1 ] && { echo "-"; return; }
  command -v trivy >/dev/null 2>&1 || { echo "-"; return; }
  command -v jq >/dev/null 2>&1 || { echo "-"; return; }
  local out total
  out=$(timeout 280 bash scripts/trivy-scan.sh --json 2>/dev/null) || { echo "-"; return; }
  total=$(printf '%s' "$out" | jq '.total_critical' 2>/dev/null) || { echo "-"; return; }
  [[ "$total" =~ ^[0-9]+$ ]] && echo "$total" || echo "-"
}

# --- Helfer: gh-abhängige Messungen ------------------------------------------
# gh ist netzabhängig und kann hängen. Ohne Binary, ohne Auth oder bei Timeout gibt
# es SKIP statt einer Zahl.
_gh_ready() { command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; }
gh_json() { # <timeout-s> <gh-args…> — leer bei jedem Fehlschlag
  local t="$1"; shift
  _gh_ready || return 1
  timeout "$t" gh "$@" 2>/dev/null || return 1
}

# k3_freshness_flag — K3-Index-Frische aus den cbm-freshness Receipts
# (G-K3FRESH, T002430). 1 = Verdict "fresh", 0 = alles andere (stale/unknown,
# Fail-closed: eine gescheiterte Probe darf nie gruen sehen). "-" nur, wenn
# der Helper selbst nicht ausfuehrbar/nicht parsebar ist (nicht messbar,
# kein Fehlersignal — das unterscheidet Defekt von Zustand [T002648-Muster]).
# T016657: geprueft wird der kanonische Hauptcheckout (Elternverzeichnis des
# gemeinsamen git-Dirs), nicht der zufaellige Agent-Worktree, aus dem der Check
# laeuft. CBM_FRESHNESS_BIN ueberschreibt den Helper (Fixture-Seam) und bekommt
# dieselben Argumente.
k3_main_root() {
  local common
  common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || common=""
  case "$common" in
    */.git) dirname "$common" ;;
    *) git rev-parse --show-toplevel 2>/dev/null || pwd ;;
  esac
}
k3_freshness_flag() {
  local out helper=("${CBM_FRESHNESS_BIN:-}")
  [ -n "${CBM_FRESHNESS_BIN:-}" ] || helper=(python3 "$(dirname "${BASH_SOURCE[0]}")/../mcp/cbm-freshness.py")
  out="$("${helper[@]}" status --repo "$(k3_main_root)" \
      --project "${CBM_PROJECT:-home-patrick-Bachelorprojekt}" \
      --timeout "${CBM_FRESHNESS_TIMEOUT:-30}" 2>/dev/null)" || true
  [ -n "$out" ] || { echo '-'; return; }
  printf '%s' "$out" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
    print(1 if d.get("status") == "fresh" else 0)
except Exception:
    print("-")' 2>/dev/null || echo '-'
}

