import os
import sqlite3
from pathlib import Path
import tempfile

from tests import quick_git

# The tester's own BATON settings must not decide a test, for example an AI switched off there.
os.environ["BATON_HOME"] = str(Path(tempfile.gettempdir()) / "baton-tests-without-personal-settings")

# Nor may the restriction for the checks of a Task: the CI has no Codex, and inside one another cannot start.
# tests/test_confine.py tests it itself.
try:
    from baton import confine
except ImportError:
    pass
else:
    write_limit_is_on = confine.is_on
    confine.is_on = lambda store: False

# Nor may the names in the tester's own API key vault reach a test's prompt.
try:
    from baton import credential_registry
except ImportError:
    pass  # the contract checks alone run without the package
else:
    real_vault_path = credential_registry.vault_path
    credential_registry.vault_path = lambda: Path(tempfile.gettempdir()) / "baton-tests-without-a-vault/credentials.sqlite3"

# Nor may the skills that the tester installed for their own AIs stop a test's AI.
try:
    from baton import skills
except ImportError:
    pass
else:
    real_user_places = skills.user_places
    skills.user_places = lambda: []

# A commit waits until the disk itself has the data, which takes most of the suite's time on Windows. That wait only
# matters after a power cut, which no test can cause, so databases that a test process opens skip it. Transactions,
# locks and what other processes see stay the same. The product's own setting is not touched.
real_connect = sqlite3.connect


def connect_without_disk_wait(*args, **kwargs):
    connection = real_connect(*args, **kwargs)
    try:
        wait = connection.execute("PRAGMA busy_timeout").fetchone()[0]
        try:
            connection.execute("PRAGMA busy_timeout=0")
            connection.execute("PRAGMA synchronous=OFF")
        finally: connection.execute(f"PRAGMA busy_timeout={wait}")
    except sqlite3.Error: pass  # locked, broken or not a database: the code under test meets that itself
    return connection


sqlite3.connect = connect_without_disk_wait

# Only a V1 sets the flag for this (VERIFY-LITE-001 AC-07).
quick_git.install()
