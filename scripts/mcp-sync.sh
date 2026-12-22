#!/usr/bin/env bash
set -euo pipefail
# scripts/mcp-sync.sh — MCP Registry SSOT Generator
# Subcommands:
#   render   — Write all four target configs from docs/agent-guide/registry/mcp.yaml
#   check    — Compare targets against registry (exit != 0 on drift, never writes)

REPO="$(cd "$(dirname "$0")/.." && pwd)"

# MSYS/Git-Bash (Windows): `pwd` liefert /c/... (POSIX-Form), node interpretiert
# das als C:\c\... und schlaegt mit ENOENT fehl (beobachtet 2026-08-30 bei
# `mcp-sync.sh check` auf dem Windows-Host). cygpath -m liefert C:/... mit
# Forward-Slashes — das verstehen node UND bash gleichermassen. HOME wird
# mitkonvertiert, weil AGY_TARGET/QWEN_TARGET in node -e interpoliert werden.
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    REPO="$(cygpath -m "$REPO")"
    HOME="$(cygpath -m "$HOME")"
    # Test-Overrides koennen ebenfalls POSIX-Form tragen (bats-TMPDIRs) —
    # dieselbe Konvertierung, sonst ENOENT in den node -e-Aufrufen.
    if [ -n "${MCP_REGISTRY:-}" ]; then MCP_REGISTRY="$(cygpath -m "$MCP_REGISTRY")"; fi
    if [ -n "${MCP_OUT_DIR:-}" ]; then MCP_OUT_DIR="$(cygpath -m "$MCP_OUT_DIR")"; fi
    ;;
esac

# MCP_REGISTRY / MCP_OUT_DIR sind Test-Overrides (T002487). Ohne sie verhaelt sich
# das Skript exakt wie zuvor. Mit ihnen laesst sich `render` gegen eine
# Fixture-Registry in ein temporaeres Verzeichnis fahren, statt die echten
# Harness-Configs zu ueberschreiben -- ohne diese Trennung ist der
# Generizitaets-Nachweis nicht nebenwirkungsfrei fuehrbar.
REGISTRY="${MCP_REGISTRY:-$REPO/docs/agent-guide/registry/mcp.yaml}"
OUT_DIR="${MCP_OUT_DIR:-$REPO}"

CLAUDE_TARGET="$OUT_DIR/.mcp.json"
OPENCODE_TARGET="$OUT_DIR/.opencode/opencode.jsonc"
# AGY_TARGET und QWEN_TARGET bleiben an $HOME gebunden: die Dateien liegen
# konstruktionsbedingt ausserhalb des Repos. Ein Test isoliert sie ueber HOME,
# nicht ueber MCP_OUT_DIR.
AGY_TARGET="${HOME}/.gemini/config/mcp_config.json"
QWEN_TARGET="${HOME}/.qwen/settings.json"
# T0141xx: Claude Code User-Scope (nicht getrackt). .mcp.json (Projekt) bleibt
# bewusst header-frei (T004272: Qwen liest .mcp.json mit Vorrang und expandiert
# ${VAR} nicht) — Auth fuer Claude landet hier, mit aufgeloestem Token.
CLAUDE_USER_TARGET="${HOME}/.claude/settings.json"
LLAMACPP_TARGET="$OUT_DIR/scripts/llm/mcp-servers.json"

# render_opencode_jsonc erhaelt alles ausserhalb des "mcp"-Blocks, indem es die
# Zieldatei einliest. Unter einem alternativen OUT_DIR existiert sie noch nicht --
# dann dient die Repo-Variante als Vorlage.
# [T900040] chmod-600-Aequivalent, das auch auf Windows greift. Auf NTFS ist
# `chmod` aus Git Bash wirkungslos: die Datei behaelt die geerbten ACLs des
# Profils (beobachtet an ~/.config/bge-mcp/server.env — nach `chmod 600` meldete
# `ls -l` weiterhin -rw-r--r--). Fuer Dateien mit aufgeloestem Klartext-Token
# (agy, qwen) ist das der Unterschied zwischen "nur ich" und "jeder lokale
# Account mit Leserecht auf das Profil". icacls entfernt die Vererbung und setzt
# ausschliesslich den aktuellen Benutzer auf Vollzugriff — die genaue
# Entsprechung zu 600. Auf allen anderen Plattformen bleibt es beim chmod.
harden_secret_file() {
  local f="$1"
  chmod 600 "$f" 2>/dev/null || true
  case "$(uname -s 2>/dev/null || echo unknown)" in
    MINGW*|MSYS*|CYGWIN*)
      command -v icacls >/dev/null 2>&1 || { echo "mcp-sync: icacls nicht gefunden — $f behaelt geerbte ACLs" >&2; return 0; }
      local win acct bs
      win="$(cygpath -w "$f" 2>/dev/null || printf '%s' "$f")"
      # NICHT `whoami`: Git Bash liefert den Kontonamen mit '+' statt '\'
      # (AzureAD+Nutzer), und icacls kann ihn dann nicht aufloesen
      # ("Zuordnungen von Kontennamen ... wurden nicht durchgefuehrt"). Die
      # Windows-Variablen tragen Domaene und Namen getrennt und korrekt.
      [ -n "${USERDOMAIN:-}" ] && [ -n "${USERNAME:-}" ] || { echo "mcp-sync: USERDOMAIN/USERNAME leer — $f behaelt geerbte ACLs" >&2; return 0; }
      bs='\'
      acct="${USERDOMAIN}${bs}${USERNAME}"
      if icacls "$win" /inheritance:r /grant:r "${acct}:(F)" >/dev/null 2>&1; then
        echo "mcp-sync: $f auf den eigenen Benutzer beschraenkt (icacls)"
      else
        echo "mcp-sync: WARN: icacls auf $f fehlgeschlagen — Datei behaelt geerbte ACLs" >&2
      fi
      ;;
  esac
}

opencode_source() {
  if [ -f "$OPENCODE_TARGET" ]; then
    printf '%s' "$OPENCODE_TARGET"
  else
    printf '%s' "$REPO/.opencode/opencode.jsonc"
  fi
}

render_claude_json() {
  node -e "
    const fs = require('fs'), yaml = require('yaml');
    const reg = yaml.parse(fs.readFileSync('$REGISTRY', 'utf8'));
    const clients = reg.clients;
    const out = { mcpServers: {} };
    // [T004272] Server mit \${VAR} in Headers werden uebersprungen: Qwen Code
    // liest .mcp.json mit Vorrang vor ~/.qwen/settings.json, expandiert \${VAR}
    // aber nicht — der Literal-String fuehrt zu HTTP 401. Diese Server gehoeren
    // in die nicht-getrackten Harness-Configs (~/.claude/settings.json fuer
    // Claude Code, ~/.qwen/settings.json fuer Qwen Code) mit aufgeloestem Token.
    const PLACEHOLDER = /\\$\\{[A-Za-z_][A-Za-z0-9_]*\\}/;
    const hasPlaceholder = (headers) => {
      if (!headers) return false;
      return Object.values(headers).some(v => PLACEHOLDER.test(String(v)));
    };
    for (const name of Object.keys(clients).sort()) {
      const c = clients[name];
      if (!c.harness || !c.harness.claude_code) continue;
      if (hasPlaceholder(c.headers)) continue;
      const h = c.harness.claude_code;
      if (c.transport === 'http') {
        out.mcpServers[name] = { type: 'http', url: c.endpoint };
        if (c.headers) out.mcpServers[name].headers = c.headers;
      } else {
        const server = {};
        if (h.command) server.command = h.command;
        if (h.args && h.args.length) server.args = h.args;
        if (h.env) server.env = h.env;
        out.mcpServers[name] = server;
      }
    }
    process.stdout.write(JSON.stringify(out, null, 2) + '\n');
  "
}

render_agy_json() {
  node -e "
    const fs = require('fs'), yaml = require('yaml'), os = require('os'), path = require('path');
    const reg = yaml.parse(fs.readFileSync('$REGISTRY', 'utf8'));
    const clients = reg.clients;
    const out = { mcpServers: {} };

    // [T002704] agy loest \${VAR} in Header-Werten NICHT auf und kennt auch
    // opencodes {env:VAR} nicht — es sendet den Literal-String, der Zielserver
    // antwortet 401 und agy verwirft ihn. Deshalb wird hier zum echten Wert
    // aufgeloest. Das ist nur fuer dieses Ziel vertretbar: mcp_config.json liegt
    // unter \$HOME, ausserhalb jeder Versionierung. .mcp.json und
    // .opencode/opencode.jsonc sind getrackt und behalten ihre Platzhalter.
    //
    // Quellen in dieser Reihenfolge: Umgebung des Aufrufers, dann server.env.
    // Nur die Umgebung zu lesen hiesse, das Ergebnis davon abhaengig zu machen,
    // aus welcher Shell gesynct wird — genau daran ist es gescheitert: der Token
    // war in server.env gepflegt, nur nicht in der Umgebung des Harness.
    const envFileVars = {};
    try {
      const configDir = path.join(os.homedir(), '.config');
      const envFiles = [
        path.join(configDir, 'bge-mcp', 'server.env'),
        path.join(configDir, 'mcp-postgres', 'server.env'),
      ];
      for (const envFile of envFiles) {
        if (!fs.existsSync(envFile)) continue;
        for (const line of fs.readFileSync(envFile, 'utf8').split('\n')) {
          const eq = line.indexOf('=');
          if (eq < 1 || line.trimStart().startsWith('#')) continue;
          const key = line.slice(0, eq).trim();
          if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) continue;
          let val = line.slice(eq + 1).trim();
          if (val.length > 1 && val[0] === val[val.length - 1] && (val[0] === '\'' || val[0] === '\"')) {
            val = val.slice(1, -1);
          }
          envFileVars[key] = val;
        }
      }
    } catch { /* keine server.env — dann bleibt nur die Umgebung */ }

    // Das Dollarzeichen ueber seinen Zeichencode, damit der Ausdruck nicht durch
    // drei Quoting-Ebenen (bash -> node -e -> RegExp) escaped werden muss.
    const PLACEHOLDER = new RegExp('[' + String.fromCharCode(36) + ']\\{([A-Za-z_][A-Za-z0-9_]*)\\}', 'g');
    const unresolved = new Set();
    const resolveValue = (raw) => String(raw).replace(PLACEHOLDER, (whole, varName) => {
      const value = process.env[varName] !== undefined && process.env[varName] !== ''
        ? process.env[varName]
        : envFileVars[varName];
      if (value === undefined || value === '') { unresolved.add(varName); return whole; }
      return value;
    });
    const resolveHeaders = (headers) => {
      const outHeaders = {};
      for (const [k, v] of Object.entries(headers)) outHeaders[k] = resolveValue(v);
      return outHeaders;
    };

    for (const name of Object.keys(clients).sort()) {
      const c = clients[name];
      if (!c.harness || !c.harness.agy) continue;
      const h = c.harness.agy;
      if (c.transport === 'http') {
        out.mcpServers[name] = { serverUrl: c.endpoint };
        // [T0141xx] Per-Harness-Header (harness.agy.headers) haben Vorrang vor
        // Top-Level headers — erlaubt Auth pro Harness, ohne .mcp.json zu
        // beruehren.
        const hdrs = h.headers || c.headers;
        if (hdrs) out.mcpServers[name].headers = resolveHeaders(hdrs);
      } else {
        const server = {};
        if (h.command) server.command = h.command;
        if (h.args && h.args.length) server.args = h.args;
        if (h.env) server.env = h.env;
        out.mcpServers[name] = server;
      }
    }
    if (unresolved.size) {
      // Kein Abbruch: sonst scheiterte jeder Sync an einem Token, auch wenn man
      // einen ganz anderen Server aendert. Der Platzhalter bleibt stehen — der
      // heutige Zustand, nur nicht mehr stillschweigend.
      process.stderr.write(
        'mcp-sync: WARN: agy-Header nicht aufloesbar: ' + [...unresolved].sort().join(', ') +
        ' — weder in der Umgebung noch in ~/.config/bge-mcp/server.env. ' +
        'Der Platzhalter bleibt stehen; agy wird den Server mit HTTP 401 verwerfen.\n'
      );
    }
    process.stdout.write(JSON.stringify(out, null, 4) + '\n');
  "
}
# llama.cpp (T002398): Cursor-Format "mcpServers". Opt-in ueber harness.llamacpp --
# ohne Block wird ein Server NICHT angehaengt, weil jeder Eintrag ein Kindprozess
# von llama-server wird (npx-basierte Server wuerden den Modellstart verzoegern).
render_llamacpp_json() {
  node -e "
    const fs = require('fs'), yaml = require('yaml');
    const reg = yaml.parse(fs.readFileSync('$REGISTRY', 'utf8'));
    const clients = reg.clients;
    const out = { mcpServers: {} };
    for (const name of Object.keys(clients).sort()) {
      const c = clients[name];
      if (!c.harness || !c.harness.llamacpp) continue;
      // llama.cpp spricht MCP NUR ueber stdio (server_mcp_stdio ist die einzige
      // Transport-Implementierung). Ein http-Server hier ergaebe eine Config, die
      // llama-server WORTLOS verwirft -- deshalb abbrechen statt ueberspringen.
      if (c.transport === 'http') {
        console.error('mcp-sync: ' + name + ' hat einen llamacpp-Block, ist aber transport: http — llama.cpp unterstuetzt nur stdio.');
        process.exit(2);
      }
      const h = c.harness.llamacpp;
      if (!h.command) {
        console.error('mcp-sync: ' + name + ' hat einen llamacpp-Block ohne command.');
        process.exit(2);
      }
      const server = { command: h.command };
      // Leere Felder werden WEGGELASSEN, nicht als null emittiert: llama.cpp
      // behandelt ein leeres command als 'ueberspringen'.
      if (h.args && h.args.length) server.args = h.args;
      if (h.env) server.env = h.env;
      if (h.cwd) server.cwd = h.cwd;
      if (h.timeout_ms) server.timeout_ms = h.timeout_ms;
      out.mcpServers[name] = server;
    }
    process.stdout.write(JSON.stringify(out, null, 2) + '\n');
  "
}

render_opencode_jsonc() {
  local source
  source="$(opencode_source)"
  node -e "
    const fs = require('fs'), yaml = require('yaml');
    const reg = yaml.parse(fs.readFileSync('$REGISTRY', 'utf8'));
    const clients = reg.clients;
    const orig = fs.readFileSync('$source', 'utf8');

    const mcpKeyIdx = orig.indexOf('\"mcp\"');
    const beforeMcpRaw = orig.slice(0, mcpKeyIdx);
    const trailMatch = beforeMcpRaw.match(/(\\s*)\$/);
    const trailingWs = trailMatch ? trailMatch[1] : '';
    const beforeMcp = beforeMcpRaw.slice(0, beforeMcpRaw.length - trailingWs.length);

    let br = 0, blkEnd = -1;
    for (let i = mcpKeyIdx; i < orig.length; i++) {
      const ch = orig[i];
      if (ch === '{') br++;
      else if (ch === '}') { br--; if (br === 0) { blkEnd = i + 1; break; } }
    }
    const afterMcp = orig.slice(blkEnd);

    const J = JSON.stringify;
    const a = trailingWs || '  ';
    const b = a + '  ';
    const c = b + '  ';
    const sorted = Object.keys(clients).sort();
    const servers = [];
    for (const name of sorted) {
      const cl = clients[name];
      if (!cl.harness || !cl.harness.opencode) continue;
      const h = cl.harness.opencode;
      const enabled = h.enabled !== false;
      const fields = [];
      fields.push(c + J('type') + ': ' + J(cl.transport === 'http' ? 'remote' : 'local'));
      if (cl.transport === 'http') {
        fields.push(c + J('url') + ': ' + J(h.url || cl.endpoint));
        if (h.oauth === false) fields.push(c + J('oauth') + ': false');
        // T002488: opencode expandiert \${VAR} NICHT — es kennt nur die eigene
        // Notation {env:VAR}. Empirisch belegt mit \`opencode mcp list\` gegen den
        // Shim auf :13005: mit \${BGE_MCP_TOKEN} meldet opencode 'failed', mit
        // {env:BGE_MCP_TOKEN} 'connected'. Die Registry fuehrt weiter die
        // kanonische \${VAR}-Schreibweise; uebersetzt wird hier, damit nicht jeder
        // Harness ein eigenes headers-Feld in der SSOT braucht.
        // split/join statt Regex: der Ausdruck muesste sonst durch drei
        // Quoting-Ebenen (bash -> node -e -> RegExp) escaped werden.
        // [T900052] Per-Harness-Header: harness.opencode.headers hat Vorrang vor
        // dem Top-Level headers. Das erlaubt einem Server, in .mcp.json (Claude,
        // kein \${VAR}) registriert zu bleiben, waehrend opencode den Auth-Header
        // traegt.
        const opencodeHeaders = h.headers || cl.headers;
        if (opencodeHeaders) {
          const translated = {};
          for (const [hk, hv] of Object.entries(opencodeHeaders)) {
            translated[hk] = String(hv).split('\${').join('{env:');
          }
          fields.push(c + J('headers') + ': ' + J(translated));
        }
      } else {
        fields.push(c + J('command') + ': ' + J(h.command || []));
        if (h.environment) {
          fields.push(c + J('environment') + ': ' + J(h.environment));
        }
      }
      fields.push(c + J('enabled') + ': ' + (enabled ? 'true' : 'false'));
      servers.push(b + J(name) + ': {\n' + fields.join(',\n') + '\n' + b + '}');
    }
    const mcpBlock = a + J('mcp') + ': {\n' + servers.join(',\n') + '\n' + a + '}';
    process.stdout.write(beforeMcp + mcpBlock + afterMcp);
  "
}

# render_qwen_json — Qwen Code (T004272)
# Qwen Code expandiert ${VAR} in settings.json-headers NICHT — es sendet den
# Literal-String, der Zielserver antwortet 401. Dieselbe Loesung wie agy
# (T002704): Token zur Sync-Zeit aufloesen. Die Datei liegt unter $HOME,
# ausserhalb jeder Versionierung; chmod 600 in cmd_render schuetzt den Token.
render_qwen_json() {
  node -e "
    const fs = require('fs'), yaml = require('yaml'), os = require('os'), path = require('path');
    const reg = yaml.parse(fs.readFileSync('$REGISTRY', 'utf8'));
    const clients = reg.clients;
    const out = { mcpServers: {} };

    // Token-Aufloesung identisch zu render_agy_json: Umgebung first, dann
    // ~/.config/*/server.env als Fallback.
    const envFileVars = {};
    try {
      const configDir = path.join(os.homedir(), '.config');
      const envFiles = [
        path.join(configDir, 'bge-mcp', 'server.env'),
        path.join(configDir, 'mcp-postgres', 'server.env'),
      ];
      for (const envFile of envFiles) {
        if (!fs.existsSync(envFile)) continue;
        for (const line of fs.readFileSync(envFile, 'utf8').split('\n')) {
          const eq = line.indexOf('=');
          if (eq < 1 || line.trimStart().startsWith('#')) continue;
          const key = line.slice(0, eq).trim();
          if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) continue;
          let val = line.slice(eq + 1).trim();
          if (val.length > 1 && val[0] === val[val.length - 1] && (val[0] === '\'' || val[0] === '\"')) {
            val = val.slice(1, -1);
          }
          envFileVars[key] = val;
        }
      }
    } catch { /* keine server.env — dann bleibt nur die Umgebung */ }

    const PLACEHOLDER = new RegExp('[' + String.fromCharCode(36) + ']\\{([A-Za-z_][A-Za-z0-9_]*)\\}', 'g');
    const unresolved = new Set();
    const resolveValue = (raw) => String(raw).replace(PLACEHOLDER, (whole, varName) => {
      const value = process.env[varName] !== undefined && process.env[varName] !== ''
        ? process.env[varName]
        : envFileVars[varName];
      if (value === undefined || value === '') { unresolved.add(varName); return whole; }
      return value;
    });
    const resolveHeaders = (headers) => {
      const outHeaders = {};
      for (const [k, v] of Object.entries(headers)) outHeaders[k] = resolveValue(v);
      return outHeaders;
    };

    for (const name of Object.keys(clients).sort()) {
      const c = clients[name];
      if (!c.harness || !c.harness.qwen_code) continue;
      const h = c.harness.qwen_code;
      if (c.transport === 'http') {
        const server = { httpUrl: h.httpUrl || c.endpoint };
        // [T0141xx] Per-Harness-Header (harness.qwen_code.headers) haben Vorrang
        // vor Top-Level headers (Prinzip wie agy/opencode).
        const hdrs = h.headers || c.headers;
        if (hdrs) server.headers = resolveHeaders(hdrs);
        out.mcpServers[name] = server;
      } else {
        const server = {};
        if (h.command) server.command = h.command;
        if (h.args && h.args.length) server.args = h.args;
        if (h.env) server.env = h.env;
        out.mcpServers[name] = server;
      }
    }
    if (unresolved.size) {
      process.stderr.write(
        'mcp-sync: WARN: qwen-Header nicht aufloesbar: ' + [...unresolved].sort().join(', ') +
        ' — weder in der Umgebung noch in ~/.config/bge-mcp/server.env. ' +
        'Der Platzhalter bleibt stehen; Qwen Code wird den Server mit HTTP 401 verwerfen.\\n'
      );
    }

    // Merge in existing settings to preserve non-MCP config
    let settings = {};
    try { settings = JSON.parse(fs.readFileSync('$QWEN_TARGET', 'utf8')); } catch {}
    settings.mcpServers = out.mcpServers;
    process.stdout.write(JSON.stringify(settings, null, 2) + '\n');
  "
}

# render_claude_user_json — Claude Code User-Scope (T0141xx)
# Gibt NUR das gemanagte mcpServers-Fragment als JSON auf stdout aus:
# alle transport:http-Server, die Auth-Header tragen (harness.claude_code.headers
# vor Top-Level headers), mit aufgeloestem Token. Server ohne Header (z.B.
# mcp-kubernetes) bleiben im Projekt-.mcp.json und werden hier NICHT
# angefasst. Der Aufrufer mergt das Fragment in ~/.claude/settings.json
# (fremde Keys/stdio-Server bleiben erhalten); die Datei traegt Klartext-Token
# und erhaelt chmod 600.
render_claude_user_json() {
  node -e "
    const fs = require('fs'), yaml = require('yaml'), os = require('os'), path = require('path');
    const reg = yaml.parse(fs.readFileSync('$REGISTRY', 'utf8'));
    const clients = reg.clients;
    const out = {};

    const envFileVars = {};
    try {
      const configDir = path.join(os.homedir(), '.config');
      const envFiles = [
        path.join(configDir, 'bge-mcp', 'server.env'),
        path.join(configDir, 'mcp-postgres', 'server.env'),
      ];
      for (const envFile of envFiles) {
        if (!fs.existsSync(envFile)) continue;
        for (const line of fs.readFileSync(envFile, 'utf8').split('\n')) {
          const eq = line.indexOf('=');
          if (eq < 1 || line.trimStart().startsWith('#')) continue;
          const key = line.slice(0, eq).trim();
          if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) continue;
          let val = line.slice(eq + 1).trim();
          if (val.length > 1 && val[0] === val[val.length - 1] && (val[0] === '\'' || val[0] === '\"')) {
            val = val.slice(1, -1);
          }
          envFileVars[key] = val;
        }
      }
    } catch { /* keine server.env — dann bleibt nur die Umgebung */ }

    const PLACEHOLDER = new RegExp('[' + String.fromCharCode(36) + ']\\{([A-Za-z_][A-Za-z0-9_]*)\\}', 'g');
    const STILL = new RegExp('[' + String.fromCharCode(36) + ']\\{[A-Za-z_][A-Za-z0-9_]*\\}');
    const unresolved = new Set();
    const resolveValue = (raw) => String(raw).replace(PLACEHOLDER, (whole, varName) => {
      const value = process.env[varName] !== undefined && process.env[varName] !== ''
        ? process.env[varName]
        : envFileVars[varName];
      if (value === undefined || value === '') { unresolved.add(varName); return whole; }
      return value;
    });

    for (const name of Object.keys(clients).sort()) {
      const c = clients[name];
      if (!c.harness || !c.harness.claude_code) continue;
      if (c.transport !== 'http') continue;
      const h = c.harness.claude_code;
      const hdrs = h.headers || c.headers;
      if (!hdrs) continue;
      const resolved = {};
      for (const [k, v] of Object.entries(hdrs)) resolved[k] = resolveValue(v);
      if (Object.values(resolved).some(v => STILL.test(String(v)))) {
        process.stderr.write(
          'mcp-sync: WARN: claude-user-Header fuer ' + name + ' nicht aufloesbar (' +
          [...unresolved].sort().join(', ') + ') — Server uebersprungen.\n'
        );
        continue;
      }
      out[name] = { type: 'http', url: h.url || c.endpoint, headers: resolved };
    }
    process.stdout.write(JSON.stringify(out, null, 2) + '\n');
  "
}

# merge_claude_user_json <fragment-file> — mergt das Fragment in
# $CLAUDE_USER_TARGET (nur gemanagte Keys, Rest bleibt erhalten).
merge_claude_user_json() {
  local fragment="$1"
  node -e "
    const fs = require('fs');
    const target = '$CLAUDE_USER_TARGET';
    let settings = {};
    try { settings = JSON.parse(fs.readFileSync(target, 'utf8')); } catch {}
    const fragment = JSON.parse(fs.readFileSync('$fragment', 'utf8'));
    settings.mcpServers = settings.mcpServers || {};
    for (const [k, v] of Object.entries(fragment)) settings.mcpServers[k] = v;
    fs.writeFileSync(target, JSON.stringify(settings, null, 2) + '\n');
  "
}

# check_claude_user_json <fragment-file> — meldet Drift der gemanagten Keys.
check_claude_user_json() {
  local fragment="$1"
  node -e "
    const fs = require('fs');
    const target = '$CLAUDE_USER_TARGET';
    let settings = {};
    try { settings = JSON.parse(fs.readFileSync(target, 'utf8')); } catch {}
    const fragment = JSON.parse(fs.readFileSync('$fragment', 'utf8'));
    const actual = settings.mcpServers || {};
    let drift = 0;
    for (const [k, v] of Object.entries(fragment)) {
      if (JSON.stringify(actual[k]) !== JSON.stringify(v)) {
        console.error('mcp-sync: check: DRIFT in ~/.claude/settings.json mcpServers.' + k);
        drift = 1;
      }
    }
    process.exit(drift);
  " || return 1
  echo "mcp-sync: check: OK ~/.claude/settings.json (managed mcpServers)"
  return 0
}

diff_or_drift() {
  local label="$1" expected="$2" actual="$3"
  if ! diff -q "$expected" "$actual" >/dev/null 2>&1; then
    echo "mcp-sync: check: DRIFT in $label" >&2
    # [T002941, T900839] Redigiere Authorization-Werte in jedem Drift-Diff. Mehrere
    # Ziele (agy, qwen) tragen aufgeloeste Token; eine Label-Allowlist vergisst das naechste.
    diff "$expected" "$actual" 2>/dev/null | sed -E 's/("Authorization"[[:space:]]*:[[:space:]]*")[^"]*(")/\1***REDACTED***\2/g' || true
    return 1
  fi
  echo "mcp-sync: check: OK $label"
  return 0
}

registry_has_harness() {
  local key="$1"
  node -e "
    const fs = require('fs'), yaml = require('yaml');
    const reg = yaml.parse(fs.readFileSync('$REGISTRY', 'utf8'));
    const clients = (reg && reg.clients) || {};
    const found = Object.values(clients).some(c => c && c.harness && c.harness['$key']);
    process.exit(found ? 0 : 1);
  "
}

cmd_render() {
  # Unter einem alternativen OUT_DIR existieren die Unterverzeichnisse noch nicht.
  mkdir -p "$(dirname "$OPENCODE_TARGET")" "$(dirname "$LLAMACPP_TARGET")"
  tmp_claude_user="$(mktemp)"
  trap 'rm -f "${tmp_claude_user:-}"' EXIT

  echo "mcp-sync: render: writing $CLAUDE_TARGET"
  render_claude_json > "$CLAUDE_TARGET"

  echo "mcp-sync: render: writing $OPENCODE_TARGET"
  render_opencode_jsonc > "${OPENCODE_TARGET}.tmp"
  mv "${OPENCODE_TARGET}.tmp" "$OPENCODE_TARGET"

  if ! registry_has_harness agy; then
    echo "mcp-sync: render: no agy entries in registry (gateway-managed) — skipped" >&2
  elif [ -d "$(dirname "$AGY_TARGET")" ]; then
    echo "mcp-sync: render: writing $AGY_TARGET"
    # [T002704] Diese Datei ist die einzige, die einen AUFGELOESTEN Token traegt
    # (siehe render_agy_json). Sie muss deshalb dieselben Rechte haben wie ihre
    # Quelle ~/.config/bge-mcp/server.env, naemlich 600 — sonst wandert das
    # Geheimnis aus einer nutzereigenen in eine world-readable Datei. Die umask
    # deckt den Neuanlage-Fall ab, das chmod eine bereits bestehende Datei: eine
    # Ausgabe-Umlenkung auf eine existierende Datei laesst deren Rechte unberuehrt.
    ( umask 077; render_agy_json > "$AGY_TARGET" )
    harden_secret_file "$AGY_TARGET"
  else
    echo "mcp-sync: render: $AGY_TARGET dir missing — skipped" >&2
  fi

  if ! registry_has_harness qwen_code; then
    echo "mcp-sync: render: no qwen_code entries in registry (gateway-managed) — skipped" >&2
  elif [ -d "$(dirname "$QWEN_TARGET")" ]; then
    echo "mcp-sync: render: writing $QWEN_TARGET"
    # [T004272] Qwen Code expandiert ${VAR} in Headers NICHT — Token wird zur
    # Sync-Zeit aufgeloest (wie agy, T002704). Die Datei liegt unter $HOME und
    # traegt jetzt einen Klartext-Token; chmod 600 schuetzt ihn.
    ( umask 077; render_qwen_json > "${QWEN_TARGET}.tmp" )
    mv "${QWEN_TARGET}.tmp" "$QWEN_TARGET"
    harden_secret_file "$QWEN_TARGET"
  else
    echo "mcp-sync: render: $QWEN_TARGET dir missing — skipped" >&2
  fi

  if ! registry_has_harness claude_code; then
    echo "mcp-sync: render: no claude_code entries in registry (gateway-managed) — skipped" >&2
  elif [ -d "$(dirname "$CLAUDE_USER_TARGET")" ]; then
    echo "mcp-sync: render: merging $CLAUDE_USER_TARGET"
    # [T0141xx] User-Scope-Merge: nur gemanagte Keys mit aufgeloestem Token;
    # alle anderen Keys (env, permissions, hooks, eigene mcpServers) bleiben.
    # Klartext-Token -> umask 077 + harden wie agy/qwen.
    ( umask 077; render_claude_user_json > "$tmp_claude_user" )
    merge_claude_user_json "$tmp_claude_user"
    harden_secret_file "$CLAUDE_USER_TARGET"
  else
    echo "mcp-sync: render: $CLAUDE_USER_TARGET dir missing — skipped" >&2
  fi

  echo "mcp-sync: render: writing $LLAMACPP_TARGET"
  render_llamacpp_json > "${LLAMACPP_TARGET}.tmp"
  mv "${LLAMACPP_TARGET}.tmp" "$LLAMACPP_TARGET"
}

cmd_check() {
  local tmpd
  tmpd="$(mktemp -d)"
  trap 'rm -rf "${tmpd:-}"' EXIT

  local exit_code=0

  render_claude_json > "$tmpd/claude.json"
  diff_or_drift ".mcp.json" "$tmpd/claude.json" "$CLAUDE_TARGET" || exit_code=1

  render_opencode_jsonc > "$tmpd/opencode.jsonc"
  diff_or_drift ".opencode/opencode.jsonc" "$tmpd/opencode.jsonc" "$OPENCODE_TARGET" || exit_code=1

  if ! registry_has_harness agy; then
    echo "SKIP: no agy entries in registry (gateway-managed) — skipped"
  elif [ -f "$AGY_TARGET" ]; then
    render_agy_json > "$tmpd/agy.json"
    diff_or_drift "mcp_config.json" "$tmpd/agy.json" "$AGY_TARGET" || exit_code=1
  else
    echo "SKIP: $AGY_TARGET not present — skipped (exit 0 based on repo files)"
  fi

  if ! registry_has_harness qwen_code; then
    echo "SKIP: no qwen_code entries in registry (gateway-managed) — skipped"
  elif [ -f "$QWEN_TARGET" ]; then
    render_qwen_json > "$tmpd/qwen.json"
    diff_or_drift "settings.json (qwen)" "$tmpd/qwen.json" "$QWEN_TARGET" || exit_code=1
  else
    echo "SKIP: $QWEN_TARGET not present — skipped (exit 0 based on repo files)"
  fi

  if ! registry_has_harness claude_code; then
    echo "SKIP: no claude_code entries in registry (gateway-managed) — skipped"
  elif [ -f "$CLAUDE_USER_TARGET" ]; then
    render_claude_user_json > "$tmpd/claude-user.json"
    check_claude_user_json "$tmpd/claude-user.json" || exit_code=1
  else
    echo "SKIP: $CLAUDE_USER_TARGET not present — skipped (exit 0 based on repo files)"
  fi

  render_llamacpp_json > "$tmpd/llamacpp.json"
  diff_or_drift "scripts/llm/mcp-servers.json" "$tmpd/llamacpp.json" "$LLAMACPP_TARGET" || exit_code=1

  return "$exit_code"
}

case "${1:-help}" in
  render) cmd_render ;;
  check)  cmd_check ;;
  help|--help|-h)
    echo "Usage: $0 {render|check}"; exit 0 ;;
  *) echo "Unknown subcommand: $1"; echo "Usage: $0 {render|check}"; exit 1 ;;
esac
