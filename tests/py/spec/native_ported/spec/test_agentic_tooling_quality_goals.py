"""Native migration of tests/spec/agentic-tooling-quality-goals.bats."""
import re
import subprocess
from pathlib import Path

import pytest


def _bp_agents(repo_root: Path):
    agents = sorted((repo_root / ".claude" / "agents").glob("bp-*.md"))
    assert agents, "no .claude/agents/bp-*.md files"
    return agents


def _frontmatter_lines(path: Path):
    return path.read_text(encoding="utf-8").splitlines()


def test_g_agentic03_every_claude_agents_md_has_a_name_field_in_frontmatter(repo_root):
    missing = [str(f) for f in _bp_agents(repo_root) if not any(
        re.search(r"^name:", line) for line in _frontmatter_lines(f))]
    assert not missing, f"MISSING name: in {missing}"


def test_g_agentic03_every_claude_agents_md_has_a_description_field_in_frontmatter(repo_root):
    missing = [str(f) for f in _bp_agents(repo_root) if not any(
        re.search(r"^description:", line) for line in _frontmatter_lines(f))]
    assert not missing, f"MISSING description: in {missing}"


def test_g_agentic03_agent_name_matches_filename_basename(repo_root):
    bad = []
    for f in _bp_agents(repo_root):
        name_lines = [line for line in _frontmatter_lines(f) if re.search(r"^name:", line)]
        name_val = re.sub(r"^name:[ \t]*", "", name_lines[0]) if name_lines else ""
        if name_val != f.stem:
            bad.append(f"{f}: name={name_val}, expected {f.stem}")
    assert not bad, "\n".join(bad)


def test_g_agentic02_agents_md_routing_table_mentions_all_3_agents(repo_root):
    text = (repo_root / "AGENTS.md").read_text(encoding="utf-8")
    missing = [agent for agent in ("bp-build", "bp-run", "bp-ship") if agent not in text]
    assert not missing, f"AGENTS.md missing routing entry for {missing}"


def test_g_agentic04_test_changed_bucket_for_claude_agents_includes_agent_library_bats(repo_root):
    text = (repo_root / "taskfiles" / "Taskfile.test.yml").read_text(encoding="utf-8")
    assert "agent-library" in text


def test_g_agentic05_exactly_3_agent_files_exist_under_claude_agents(repo_root):
    files = [p for p in (repo_root / ".claude" / "agents").rglob("bp-*.md")]
    assert len(files) == 3
