import os
from pathlib import Path
import tempfile

# The tester's own BATON settings must not decide a test, for example an AI switched off there.
os.environ["BATON_HOME"] = str(Path(tempfile.gettempdir()) / "baton-tests-without-personal-settings")

# Nor may the names in the tester's own API key vault reach a test's prompt.
try:
    from baton import credential_registry
except ImportError:
    pass  # the contract checks alone run without the package
else:
    real_vault_path = credential_registry.vault_path
    credential_registry.vault_path = lambda: Path(tempfile.gettempdir()) / "baton-tests-without-a-vault/credentials.sqlite3"
