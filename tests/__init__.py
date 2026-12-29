import os
from pathlib import Path
import tempfile

# The tester's own BATON settings must not decide a test, for example an AI switched off there.
os.environ["BATON_HOME"] = str(Path(tempfile.gettempdir()) / "baton-tests-without-personal-settings")
