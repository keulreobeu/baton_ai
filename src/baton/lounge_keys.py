"""The key page beside the lounge: a server process of its own, shown in the same browser tab.

The lounge only starts the process and learns its address. It never imports the vault, serves a key
path or sees a key (ADR D1). The process ends with the lounge, or after a while without a request.
``main`` is that process.
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

START_SECONDS = 20
IDLE_SECONDS = 30 * 60
_RUN = "import sys; sys.path.insert(0, sys.argv.pop(1)); from baton.lounge_keys import main; sys.exit(main(sys.argv[1:]))"


class KeyPage:
    def __init__(self, command=None):
        self.command, self.process, self.url = command, None, None
        self.lock = threading.Lock()

    def open(self, lounge: str) -> str:
        """The address of the running key page; one is started when there is none."""
        from .lounge_setup import SetupError, child_python
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                return self.url
            self._end()
            command = self.command or [child_python(), "-X", "utf8", "-P", "-c", _RUN, str(Path(__file__).resolve().parents[1])]
            try:
                # The open stdin is the lifeline: the page stops when this process ends, however it ends.
                self.process = subprocess.Popen([*command, lounge], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                stderr=subprocess.DEVNULL, cwd=str(Path.home()),
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                raise SetupError("keys_unavailable", 500) from None
            limit = threading.Timer(START_SECONDS, self.process.kill)
            limit.start()
            try:
                answer = json.loads(self.process.stdout.readline() or b"{}")
            except ValueError:
                answer = {}
            finally:
                limit.cancel()
            self.url = answer.get("url")
            if not self.url:
                self._end()
                if answer.get("error") == "credentials_extra_required":
                    raise SetupError("credentials_extra_required", 409)
                raise SetupError("keys_unavailable", 500)
            return self.url

    def close(self) -> None:
        with self.lock:
            self._end()

    def _end(self) -> None:
        process, self.process = self.process, None
        if process is None:
            return
        process.stdin.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stdout.close()


def serve(server, lifeline, idle=IDLE_SECONDS, step=1.0) -> None:
    """Serve until ``lifeline`` returns or no request came for ``idle`` seconds."""
    last = [time.monotonic()]
    accept = server.process_request

    def process_request(request, address):
        last[0] = time.monotonic()
        accept(request, address)

    server.process_request = process_request
    ended = threading.Event()
    threading.Thread(target=lambda: (lifeline(), ended.set()), daemon=True).start()

    def watch():
        while not ended.wait(step) and time.monotonic() - last[0] < idle:
            pass
        server.shutdown()

    threading.Thread(target=watch, daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        server.server_close()


def main(argv) -> int:
    try:
        from .credential_server import create_credential_server
        from .credential_vault import CredentialVault, CredentialVaultError
    except ImportError:
        print(json.dumps({"error": "credentials_extra_required"}), flush=True)
        return 2
    try:
        server = create_credential_server(CredentialVault(), port=0, lounge=argv[0])
    except (CredentialVaultError, OSError):
        print(json.dumps({"error": "keys_unavailable"}), flush=True)
        return 2
    print(json.dumps({"url": server.origin + "/"}), flush=True)
    serve(server, lambda: os.read(0, 1))
    return 0
