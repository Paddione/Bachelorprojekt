"""LLM01: Container-GPU-primaer in der Loadout-Registry."""
import json


def _loadouts(repo_root):
    return json.loads((repo_root / "scripts" / "llm" / "loadouts.json").read_text())


def test_llm01_chat_gpu_gruppe_enthaelt_container_endpoint(repo_root):
    """G-LLM01: chat-gpu braucht ein lebendes Container-Mitglied (Port 8099, k3d)."""
    loadouts = _loadouts(repo_root).get("loadouts", [])
    members = [l for l in loadouts if isinstance(l, dict) and l.get("exclusiveGroup") == "chat-gpu"
               and l.get("enabled") is not False]
    ports = {l.get("port") for l in members}
    assert 8099 in ports, f"chat-gpu ohne Container-Mitglied :8099 (Mitglieder-Ports: {sorted(ports)})"


def test_llm01_studio_child_deaktiviert(repo_root):
    """G-LLM01: toter :45013-Studio-Child darf nicht als aktiv zaehlen (WSL-Umgehung)."""
    loadouts = _loadouts(repo_root).get("loadouts", [])
    studio = [l for l in loadouts if isinstance(l, dict) and l.get("slug") == "unsloth-studio"]
    assert studio, "unsloth-studio-Eintrag fehlt"
    assert all(l.get("enabled") is False for l in studio), \
        "unsloth-studio (:45013, down) muss enabled:false tragen"
