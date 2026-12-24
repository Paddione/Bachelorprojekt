"""Native migration of tests/spec/health-goals/measurement-integrity.bats."""

import re
import subprocess

import pytest
import yaml


@pytest.fixture
def check_sh(repo_root):
    return repo_root / "scripts" / "health-goals-check.sh"


@pytest.fixture
def values(tmp_path):
    return tmp_path / "values.txt"


def _measure_value(run_cmd, check_sh, values, goal):
    """Python form of measure_value(): returns the awk-selected column 2 as one string."""
    values.write_text("", encoding="utf-8")
    run_cmd(
        ["bash", str(check_sh), "--fast", f"--only={goal}"],
        env={"HG_VALUES_FILE": str(values)},
    )
    picked = []
    for line in values.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if fields and fields[0] == goal:
            picked.append(fields[1] if len(fields) > 1 else "")
    return "\n".join(picked)


def _pipe(args, stdin_text):
    """Mirrors bats run: stdout and stderr merged in write order, stdout exit status."""
    proc = subprocess.run(
        args,
        input=stdin_text,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=60,
    )
    return proc.returncode, proc.stdout.strip()

def _agent_tree(tmp_path, agents, dispatched):
    agents_dir, skills_dir = tmp_path / "agents", tmp_path / "skills"
    agents_dir.mkdir()
    for name in agents:
        (agents_dir / f"{name}.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")
    for i, name in enumerate(dispatched):
        skill = skills_dir / f"s{i}"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(f"---\nname: s{i}\nagent: {name}\n---\n", encoding="utf-8")
    skills_dir.mkdir(exist_ok=True)
    return ["--agents", str(agents_dir), "--skills", str(skills_dir)]


IF02_SOURCE = """
export async function rethrows() {
  try { await a(); } catch (err) {
    if (isNetworkError(err)) { throw new QueryError(`x ${err}`); }
    throw err;
  }
}
export async function logs() {
  try { await b(); } catch (err) {
    if (err) { const o = { a: 1 }; }
    logger.warn({ err }, 'degraded');
    return null;
  }
}
export async function silent() {
  try { await c(); } catch {
    if (x) { y = { z: '}' }; }
    return null;
  }
}
const ok = await r.text().catch(() => '');
"""
