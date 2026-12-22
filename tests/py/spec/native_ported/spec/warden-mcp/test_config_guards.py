"""Native migration of tests/spec/warden-mcp/config-guards.bats."""

# [T900404]

import json
import re
import shutil

import pytest

MUTATING_TOOLS = [
    "create_attachment", "create_card", "create_folder", "create_identity", "create_login",
    "create_logins", "create_note", "create_org_collection", "create_ssh_key",
    "delete_attachment", "delete_folder", "delete_item", "delete_items", "delete_org_collection",
    "edit_folder", "edit_org_collection", "move_item_to_organization", "restore_item",
    "send_create", "send_create_encoded", "send_delete", "send_edit", "send_remove_password",
    "set_login_uris", "update_item",
]

REGISTRY_JS = """
    const c = require('yaml').parse(require('fs').readFileSync('docs/agent-guide/registry/mcp.yaml', 'utf8')).clients.warden || {};
    const v = { transport: c.transport, harnesses: Object.keys(c.harness || {}).join(',') }[process.argv[1]];
    process.stdout.write(String(v));
"""


@pytest.fixture(autouse=True)
def _need_jq():
    if shutil.which("jq") is None:
        pytest.skip("jq binary not installed")


def _registry(run_cmd, repo_root, field):
    return run_cmd(["node", "-e", REGISTRY_JS, field], cwd=repo_root)


def _compact(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def test_config_guards_mcp_json_does_not_duplicate_warden_outside_fleet_workspace(repo_root):
    doc = json.loads((repo_root / ".mcp.json").read_text(encoding="utf-8"))
    assert "warden" not in (doc.get("mcpServers") or {})


def test_config_guards_registry_pins_warden_to_stdio_and_launcher_version(run_cmd, repo_root):
    check = run_cmd(["node", "-e", "require('yaml')"], cwd=repo_root)
    if check.returncode != 0:
        pytest.skip("node module yaml not resolvable")
    res = _registry(run_cmd, repo_root, "transport")
    assert res.returncode == 0, res.output
    assert res.output == "stdio"
    res = _registry(run_cmd, repo_root, "harnesses")
    assert res.returncode == 0, res.output
    assert res.output == ""
    launch = (repo_root / "scripts/warden-mcp/launch.mjs").read_text(encoding="utf-8")
    assert len(re.findall(r"@icoretech/warden-mcp@0\.2\.44", launch)) >= 1


def test_config_guards_opencode_overlay_has_no_direct_warden_and_llama_cpp_stays_without_it(repo_root):
    oc = (repo_root / ".opencode/opencode.jsonc").read_text(encoding="utf-8")
    stripped = re.sub(r"^\s*//.*$", "", oc, flags=re.M)
    assert "warden" not in (json.loads(stripped).get("mcp") or {})
    assert "BW_" not in oc

    llm = repo_root / "scripts/llm/mcp-servers.json"
    llm_text = llm.read_text(encoding="utf-8")
    assert sum(1 for l in llm_text.splitlines() if '"context7"' in l) >= 1
    assert sum(1 for l in llm_text.splitlines() if '"warden"' in l) == 0


def test_config_guards_every_mutating_warden_tool_asks_for_confirmation_in_both_harness_configs(run_cmd, repo_root):
    settings_path = repo_root / ".claude/settings.json"
    oc_path = repo_root / ".opencode/opencode.jsonc"
    oc = oc_path.read_text(encoding="utf-8")
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    ask = (settings.get("permissions") or {}).get("ask") or []

    found = 0
    for tool in MUTATING_TOOLS:
        for name in (f"mcp__warden__keychain_{tool}", f"mcp__fleet-workspace__hub_warden__keychain_{tool}"):
            assert name in ask, f"missing ask rule (claude_code): {name}"
        for key in (f"warden_keychain_{tool}", f"fleet-workspace_hub_warden__keychain_{tool}"):
            count = sum(1 for l in oc.splitlines() if f'"{key}": "ask"' in l)
            assert count == 1, f"missing ask rule (opencode): {key}"
        found += 1
    assert found == 25

    allow = (settings.get("permissions") or {}).get("allow") or []
    warden_allow = [a for a in allow if "warden" in a or a == "mcp__*"]
    assert len(warden_allow) == 0
    assert sum(1 for l in oc.splitlines() if re.search(r'"(fleet-workspace_hub_)?warden_keychain_[a-z_]+": "(allow|deny)"', l)) == 0
