#!/bin/sh
# scripts/devmesh/pocket-id-secret-hash-sync.sh — versiegelte OIDC-Client-Secrets in Pocket ID eintragen.
#
# Laeuft im CronJob pocket-id-secret-hash-sync (dev-local/core/pocket-id-secret-hash-sync.yaml,
# per configMapGenerator eingebunden). Hintergrund: der Seed-Job legt fehlende Clients per API an,
# Pocket ID erzeugt dabei ein eigenes Secret, das der Seed nach workspace-secrets schreibt. Auf
# devmesh gehoert workspace-secrets einem SealedSecret; der Controller setzt den Wert zurueck und
# jeder Login endet in `invalid_client`. Dieses Skript macht den sha256 des versiegelten Werts zum
# einzigen Credential des Clients (Pocket ID v2.x: oidc_clients.credentials.secrets[] mit alg sha256,
# hash hex, prefix = erste 4 Zeichen). Alle anderen Eintraege (von Pocket ID erzeugte Secrets, Hashes
# vor einer Rotation des SealedSecrets) werden entfernt, damit Rotation alte Werte wirklich sperrt.
# Idempotent: steht nur der aktuelle Hash drin, bleibt die Zeile unveraendert (ok).
#
# Env:  PGHOST/PGUSER/PGDATABASE/PGPASSWORD fuer psql (DB pocket_id)
#       <SECRET_KEY> je Zeile in CLIENTS (leer -> Client wird uebersprungen)
#       SYNC_DB_WAIT_ATTEMPTS (30), SYNC_DB_WAIT_SLEEP (2)
# Exit: 0 alles synchron; 1 DB nicht erreichbar, Schema unbekannt oder Client fehlt in Pocket ID.
# Nie Secrets oder Hashes ausgeben. Keine Dollar-Klammer-Ausdruecke: Flux postBuild ersetzt sie auch in ConfigMaps.
set -eu

# Client-ID  Secret-Key in workspace-secrets. Muss die ROWS von k3d/pocket-id-client-seed.yaml
# abdecken (Gate: tests/py/spec/devmesh/test_pocket_id_secret_hash_sync.py).
CLIENTS='
docs POCKET_ID_DOCS_SECRET
downloads POCKET_ID_DOWNLOADS_SECRET
mailpit-admin POCKET_ID_MAIL_SECRET
brett POCKET_ID_BRETT_SECRET
comfy POCKET_ID_COMFY_SECRET
mediaviewer-widget POCKET_ID_MEDIAVIEWER_SECRET
videovault POCKET_ID_VIDEOVAULT_SECRET
studio POCKET_ID_STUDIO_SECRET
traefik-dashboard POCKET_ID_TRAEFIK_SECRET
recovery POCKET_ID_RECOVERY_SECRET
session-hub POCKET_ID_SESSION_HUB_SECRET
brainstorm POCKET_ID_BRAINSTORM_SECRET
vaultwarden POCKET_ID_VAULTWARDEN_SECRET
nextcloud POCKET_ID_NEXTCLOUD_SECRET
grafana POCKET_ID_GRAFANA_SECRET
website POCKET_ID_WEBSITE_SECRET
rustdesk-web POCKET_ID_RUSTDESK_WEB_SECRET
brain POCKET_ID_BRAIN_SECRET
terminal-sidekick POCKET_ID_TERMINAL_SECRET
owner POCKET_ID_OWNER_SECRET
opencode POCKET_ID_OPENCODE_SECRET
fritz POCKET_ID_FRITZBOX_SECRET
web-korczewski POCKET_ID_WEB_KORCZEWSKI_SECRET
cbm-lens POCKET_ID_CBM_LENS_SECRET
massage-korczewski POCKET_ID_MASSAGE_KORCZEWSKI_SECRET
'

attempts=$(printenv SYNC_DB_WAIT_ATTEMPTS || echo 30)
pause=$(printenv SYNC_DB_WAIT_SLEEP || echo 2)

# Startup-Netzwerk-Race (T900240): frische Job-Pods erreichen Services erst nach dem CNI-Sync.
i=0
until psql -X -At -c 'select 1' >/dev/null 2>&1; do
  i=$((i + 1))
  if [ "$i" -ge "$attempts" ]; then
    echo "hash-sync: Datenbank nicht erreichbar nach $attempts Versuchen" >&2
    exit 1
  fi
  sleep "$pause"
done

schema=$(psql -X -At -c "select count(*) from information_schema.columns where table_name = 'oidc_clients' and column_name = 'credentials'")
if [ "$schema" != "1" ]; then
  echo "hash-sync: oidc_clients.credentials fehlt (Pocket-ID-Schema geaendert?) -- Abbruch" >&2
  exit 1
fi

missing=0
echo "$CLIENTS" | {
  while read -r cid key; do
    [ -n "$cid" ] || continue
    val=$(printenv "$key" || true)
    if [ -z "$val" ]; then
      echo "skip $cid (kein Secret $key)"
      continue
    fi
    h=$(printf '%s' "$val" | sha256sum | cut -d' ' -f1)
    pf=$(printf '%s' "$val" | cut -c1-4)
    state=$(psql -X -At -v ON_ERROR_STOP=1 -v cid="$cid" -v h="$h" -v pf="$pf" <<'SQL'
with c as (
  select id, credentials from oidc_clients where id = :'cid'
), k as (
  select (select s from jsonb_array_elements(coalesce(c.credentials->'secrets', '[]'::jsonb)) s
           where s->>'hash' = :'h' limit 1) as keep,
         coalesce(jsonb_array_length(c.credentials->'secrets'), 0) as total
    from c
), upd as (
  update oidc_clients o
     set credentials = jsonb_set(
           coalesce(o.credentials, '{}'::jsonb), '{secrets}',
           jsonb_build_array(coalesce(k.keep, jsonb_build_object(
             'id', gen_random_uuid()::text, 'alg', 'sha256', 'hash', :'h', 'prefix', :'pf',
             'createdAt', to_char(now() at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"')))))
    from c, k
   where o.id = c.id
     and not (k.keep is not null and k.total = 1)
  returning case when k.keep is null then 'replaced' else 'pruned' end as st
)
select case when not exists (select 1 from c) then 'missing'
            else coalesce((select st from upd), 'ok') end;
SQL
)
    echo "$state $cid"
    [ "$state" != "missing" ] || missing=$((missing + 1))
  done
  if [ "$missing" -gt 0 ]; then
    echo "hash-sync: $missing Client(s) fehlen in Pocket ID (Seed-Job gelaufen?)" >&2
    exit 1
  fi
}
