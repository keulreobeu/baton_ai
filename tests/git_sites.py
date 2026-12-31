"""VERIFY-LITE-001 AC-06: the sample tests that a V1 keeps must reach every place where BATON calls Git.

The slow modules name `watch` as their module fixtures. A run that holds all the samples, such as the whole suite,
then fails when another slow test reaches a call that no sample does. Nothing runs twice for this.
"""
import os
from pathlib import Path
import re
import sys
import unittest

import baton

PRODUCT = str(Path(baton.__file__).resolve().parent) + os.sep
# These only pass a command on. The place that asked is the caller.
HELPERS = {"git", "_git", "_raw", "_git_bytes", "_text", "_command", "_changed_names", "snapshot", "git_names", "repository_key", "execution_lock", "_lock_path", "run_process"}
# The same place counts once for each of these that led to it.
STEPS = {"orchestrator.py", "managed.py", "rd.py"}
_sites, _state = {}, {"on": False, "hooked": False, "test": None}  # {test ID: {place}}


def _place(frame, command):
    """(the running test, "command file:function:line < step"). A worker thread has no test of its own."""
    test = place = step = None
    while frame is not None:
        code = frame.f_code
        if code.co_filename.startswith(PRODUCT) and code.co_name not in HELPERS:
            name = Path(code.co_filename).name
            here = f"{name}:{code.co_name}:{frame.f_lineno}"
            place = place or here
            if step is None and name in STEPS: step = here
        if isinstance(frame.f_locals.get("self"), unittest.TestCase): test = frame.f_locals["self"].id()
        frame = frame.f_back
    return test, place and f"{command} {place} < {step}"


def _command(words):
    """The Git command itself, without the options before it."""
    words = iter(words)
    for word in words:
        if word in {"-C", "-c"}: next(words, None)
        elif not word.startswith("-"): return word
    return ""


def _hook(event, args):
    if event != "subprocess.Popen" or not _state["on"]: return
    # Windows reports the command line, other systems the list.
    words = [word.strip('"') for word in re.findall(r'"[^"]*"|\S+', args[1])] if isinstance(args[1], str) else [os.fsdecode(word) for word in args[1]]
    if Path(words[0]).stem.lower() != "git": return
    test, place = _place(sys._getframe(1), _command(words[1:]))
    _state["test"] = test = test or _state["test"]
    seen = _sites.setdefault(test, set())
    if place: seen.add(place)


def missing(sites, samples):
    """{place: a test that reaches it} for each place no sample reaches, or None when a sample has not run."""
    if not set(samples) <= sites.keys(): return None
    reached = set().union(*(sites[name] for name in samples))
    return {place: test for test in sorted(sites, key=str) for place in sites[test] if place not in reached}


def watch():
    """(setUpModule, tearDownModule) of a slow test module."""
    from baton.orchestrator import SAMPLE_TESTS

    def start():
        if not _state["hooked"]: sys.addaudithook(_hook); _state["hooked"] = True
        _state["on"] = True

    def stop():
        _state["on"] = False
        left = missing(_sites, SAMPLE_TESTS)
        if left: raise AssertionError("SAMPLE_TESTS in src/baton/orchestrator.py no longer reach these Git calls; add a test that does: "
                                      + "; ".join(f"{place} ({test})" for place, test in sorted(left.items())))
    return start, stop
