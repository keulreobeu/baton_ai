"""What a release leaves out (RELEASE-001). Everything else is in pyproject.toml."""
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py


class ReleaseBuild(build_py):
    """Builds without the lounge. An editable install keeps using the checkout, so the lounge stays there."""

    def run(self):
        super().run()
        if getattr(self, "editable_mode", False): return
        # Taken out of the build folder: one that an earlier build left behind can still hold the lounge.
        package = Path(self.build_lib) / "baton"
        for path in (*package.glob("lounge*"), *(package / "static").glob("lounge*")): path.unlink()


if __name__ == "__main__":
    setup(cmdclass={"build_py": ReleaseBuild})
