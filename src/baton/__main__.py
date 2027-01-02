"""BATON console entry point for the managed harness, Git lifecycle and verification observer."""
import codecs
from importlib.util import find_spec
import sys


def _escape(error):
    """\\uXXXX for what the output cannot show; inside a JSON string that is the same character."""
    if not isinstance(error, UnicodeEncodeError): raise error
    units = error.object[error.start:error.end].encode("utf-16-be", "surrogatepass")
    return "".join(f"\\u{units[n]:02x}{units[n + 1]:02x}" for n in range(0, len(units), 2)), error.end


def _never_fail_to_print():
    """Windows gives a pipe or file its code page. A command that did its work must not end as failed
    because its answer holds a character from outside that page."""
    codecs.register_error("baton_escape", _escape)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"): stream.reconfigure(errors="baton_escape")


def _has_lounge():
    """A release leaves the lounge out (RELEASE-001)."""
    return find_spec("baton.lounge_launcher") is not None


def main(argv=None):
    _never_fail_to_print()
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["git"]:
        from .git_cli import main as git_main
        return git_main(argv[1:])
    if argv[:1] == ["verification-shadow"]:
        from .verification_shadow import main as shadow_main
        return shadow_main(argv[1:])
    if argv[:1] == ["lounge"]:
        if not _has_lounge():
            from .managed_cli import _print_error
            _print_error({"error": "lounge_not_included"})
            return 2
        from .lounge_launcher import main as lounge_main
        return lounge_main(argv[1:])
    from .managed_cli import main as managed_main
    try:
        return managed_main(argv)
    except SystemExit as exc:
        if exc.code == 0 and argv in (["--help"], ["-h"]):
            print("  verification-shadow    compare local verification evidence (read-only)")
            if _has_lounge(): print("  lounge                 open the local web lounge (stop | restart | recover | shortcut)")
        raise


if __name__ == "__main__":
    sys.exit(main())
