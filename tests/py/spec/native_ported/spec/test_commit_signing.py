"""Native migration of tests/spec/commit-signing.bats."""

import re

import pytest

# Match both noreply email variants used by github-actions[bot] across workflows:
# the canonical "<id>+github-actions[bot]@..." form and the bare form some
# workflows configure via `git config user.email`. grep -F substring-matches,
# so the bare suffix below matches both.
BOT_EMAIL = "github-actions[bot]@users.noreply.github.com"
