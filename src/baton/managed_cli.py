"""Explicit local management API for Codex App or a terminal: baton (python -m baton)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys
import tempfile

from . import notify
from .cli import error_help, read_json
from .contracts import HarnessError, encode, safe
from .managed import ManagedStore
from .orchestrator import Orchestrator
from .providers import PROVIDERS


def _only_looks(args) -> bool:
    """Whether this command only shows what is registered here."""
    part = {"rd": "rd_command", "group": "group_command", "routing": "routing_command"}.get(args.command)
    if part: return getattr(args, part) in {"list", "show", "report", "suggest"}
    return args.command in {"tasks", "status", "providers", "plan", "report"} or args.command == "inbox" and not args.answer


def _credentials(args):
    try:
        from .credential_vault import CredentialVaultError
    except ImportError:
        print(encode({"error": "credentials_extra_required"}), file=sys.stderr)
        return 2
    try:
        if args.command == "credentials-import":
            from .credential_import import import_jipdam
            print(encode(import_jipdam()))
            return 0
        if not 1024 <= args.port <= 65535:
            print(encode({"error": "invalid_port"}), file=sys.stderr)
            return 2
        from .credential_server import serve_credentials
        serve_credentials(port=args.port, open_browser=not args.no_browser)
        return 0
    except CredentialVaultError as exc:
        print(encode({"error": str(exc)}), file=sys.stderr)
        return 2
    except OSError:
        print(encode({"error": "local_server_unavailable"}), file=sys.stderr)
        return 2


_VALUED_GLOBALS = ("--state-dir", "--codex-bin")


def _memory_argv(raw):
    """Arguments after `memory` when it is the command, skipping the global options (and their
    unambiguous abbreviations) that may precede it. The memory store ignores those globals."""
    index = 0
    while index < len(raw) and raw[index].startswith("--"):
        name = raw[index].split("=", 1)[0]
        valued = [g for g in _VALUED_GLOBALS if g.startswith(name)]
        if len(valued) != 1:
            return None
        index += 1 if "=" in raw[index] else 2
    return raw[index + 1:] if index < len(raw) and raw[index] == "memory" else None


# What `--help` says about the commands registered in main; the key is the command as it is typed.
_HELP = {
    "knowledge search": "Print what the chosen sources hold about --query; changes nothing.",
    "status": "List the Tasks, or show one with --task.",
    "tasks": "List the Tasks, or show one with --task; the same as status.",
    "new-task": "Register one Task from a request file; starts nothing.",
    "create": "Register one Task from a request file; the same as new-task.",
    "plan": "Check the Tasks in a request file and print their order; registers nothing.",
    "routing show": "Show the model proposed for each role; changes nothing.",
    "routing structure": "Show how work is split for your subscriptions (solo, combo or power); changes nothing.",
    "routing preview": "Show which models a Task request would use; registers and starts nothing.",
    "run": "Start the AI on one ready Task.",
    "report": "Print one Task with its measurements and save it as a JSON report.",
    "pause": "Pause a Task; a running one is asked to stop.",
    "cancel": "Cancel a Task for good; a running one is asked to stop.",
    "resume": "Queue a stopped Task again; `run` or a worker carries it out.",
    "retry": "Queue a failed Task again; `run` or a worker carries it out.",
    "approve": "Accept a validated Task as completed; may commit locally, but never merges or pushes.",
    "provider": "Change which AI provider writes a Task that is not running.",
    "priority": "Set how early a Task is taken from the queue.",
    "validate": "Run the checks on a Task's finished files; the final stage may start an AI reviewer.",
    "providers": "List the AI providers and whether each can be started here; sign-in is not checked.",
    "rd list": "List all experiments with their status and best score.",
    "rd show": "Show one experiment with every try made so far.",
    "rd run": "Start the AI on one ready experiment until a limit, a question or a stop request.",
    "rd pause": "Pause an experiment; a running one stops at its next check.",
    "rd resume": "Queue a paused or waiting experiment again; `rd run` or a worker carries it out.",
    "rd stop": "Close an experiment for good; a running one stops at its next check.",
    "runtime": "Check Orca and handle the work of Tasks that run in it.",
    "runtime doctor": "Check whether the Orca command is installed and supported; starts no AI.",
    "runtime ingest": "Take over the result of a finished Orca worker after reading it back from Orca.",
    "runtime review": "Start the AI reviewer in Orca for a Task's recorded candidate.",
    "runtime reconcile": "Settle an Orca start whose outcome is unknown; never starts a worker.",
    "evidence": "Record the evidence that a Task needs before approval.",
    "evidence record": "Check and store a candidate, review or integration record from a request file.",
    "autocommit": "Show or change automatic local commits, or commit one completed Task; never pushes.",
    "group": "Split one goal into several Tasks that run side by side and are approved together.",
    "group create": "Register a group from a request file; with a list of Tasks no lead AI is asked. Its plan then waits in the inbox.",
    "group list": "List the groups with their Tasks and what they wait for.",
    "group show": "Show one group with its plan, Tasks, checks and branch.",
    "group plan": "Put your own list of Tasks forward instead of the present plan, or for what is left; it needs approval in the inbox.",
    "group pause": "Start nothing new in a group and stop its running Tasks.",
    "group resume": "Go on with a paused group; finished Tasks are not run again.",
    "group cancel": "Cancel every unfinished Task of a group for good; its branch stays.",
    "worker": "Keep starting the AI on ready Tasks outside Orca and on ready experiments; --once makes one pass "
              "over all ready Tasks, Orca included, and at most one step of one experiment. "
              "It then ends with 3 if a Task it started was blocked, failed or was stopped.",
}


def _line(value):
    """A result as one line of JSON that this output can hold: a pipe may lack the letters of a person's name."""
    text = encode(value)
    try: text.encode(getattr(sys.stdout, "encoding", None) or "utf-8")
    except (UnicodeEncodeError, LookupError): return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return text


def _print_error(result):
    """Print an error with its explanation, if it has one."""
    message = error_help(result["error"])
    if message: result = {**result, "message": message}
    print(_line(result))


_STOPPED = {"FAILED", "BLOCKED", "INTERRUPTED", "WAITING_FOR_PROVIDER"}


def _stopped(before, after):
    """Whether a Task that was started between two lists of `store.tasks()` ended without a result, as `run` tells by its exit code."""
    old = {row["id"]: (row["state"], row["attempt"]) for row in before}
    def started(row):
        state, attempt = old.get(row["id"], ("READY", 0))
        return state == "READY" or row["attempt"] > attempt  # a Task of a removed AI is stopped without counting a try
    return any(row["state"] in _STOPPED and started(row) for row in after)


def main(argv=None, *, workspace=None):
    root = Path(workspace or Path.cwd()).resolve()
    memory_argv = _memory_argv(sys.argv[1:] if argv is None else list(argv))
    if memory_argv is not None:
        # One path for `baton [globals] memory ...`: per-user store, JSON usage errors.
        from .memory_cli import main as memory_main
        return memory_main(memory_argv, root)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state-dir", default=".local_runtime/harness-managed")
    p.add_argument("--codex-bin", default=None)
    sub = p.add_subparsers(dest="command", required=True)
    from .wiki_cli import parser as wiki_parser
    wiki_parser(sub)
    from .handoff_cli import parser as handoff_parser
    handoff_parser(sub)
    from .input_check_cli import parser as input_check_parser
    input_check_parser(sub)
    from .metrics_cli import parser as metrics_parser
    metrics_parser(sub)
    from .quota_window_cli import parser as quota_parser
    quota_parser(sub)
    from .memory_cli import parser as memory_parser
    memory_parser(sub)
    from .skills_cli import parser as skills_parser
    skills_parser(sub)
    from .setup import parser as setup_parser
    setup_parser(sub)
    from .research_weekly import parser as research_parser
    research_parser(sub)
    from .knowledge import SOURCES
    s = sub.add_parser("knowledge", help="Search shared memory, the wiki, the R&D history and the repository's documents together, read-only")
    s = s.add_subparsers(dest="knowledge_command", required=True).add_parser("search", help=_HELP["knowledge search"])
    s.add_argument("--query", required=True); s.add_argument("--limit", type=int, default=10)
    s.add_argument("--source", action="append", choices=SOURCES, help="Only this source, whatever the settings say; may be repeated")
    for name in ("status", "tasks"):
        s = sub.add_parser(name, help=_HELP[name]); s.add_argument("--task"); s.add_argument("--state")
        s.add_argument("--table", action="store_true", help="Print an aligned text table instead of JSON.")
        # Abbreviations of --task that --table would otherwise make ambiguous.
        s.add_argument("--t", "--ta", dest="task", help=argparse.SUPPRESS)
    for name in ("new-task", "create"):
        s = sub.add_parser(name, help=_HELP[name]); s.add_argument("--request", required=True)
    s = sub.add_parser("plan", help=_HELP["plan"]); s.add_argument("--request", required=True)
    routing = sub.add_parser("routing", help="Inspect model profiles and preview the routing of one Task.")
    routes = routing.add_subparsers(dest="routing_command", required=True)
    s = routes.add_parser("show", help=_HELP["routing show"])
    from .routing import PLANS, PRESETS
    s.add_argument("--provider", choices=tuple(PLANS))
    s.add_argument("--preset", choices=PRESETS)
    s.add_argument("--plan", help="Plan for the proposal display, for example Claude max.")
    routes.add_parser("structure", help=_HELP["routing structure"])
    s = routes.add_parser("preview", help=_HELP["routing preview"]); s.add_argument("--request", required=True)
    routes.add_parser("report", help="Show how each role's steps did and what they suggest; the table is not changed.")
    s = routes.add_parser("notes", help="Show the model cards made from public reviews, and check or take over a draft.")
    s.add_argument("--draft", help="Another draft file than the one the lounge's survey session writes.")
    s.add_argument("--accept", metavar="SHA256", help="Take over exactly the draft that was shown.")
    s = routes.add_parser("rate", help="Note how one model did for you in one role; it counts more than reviews.")
    s.add_argument("--role", required=True); s.add_argument("--model", required=True, help='"PROVIDER MODEL-ID EFFORT"')
    s.add_argument("--verdict", required=True, choices=("good", "bad")); s.add_argument("--note", required=True)
    routes.add_parser("suggest", help="Show the table changes that cards, ratings and finished runs speak for; the table is not changed.")
    task_commands = ("run", "report", "pause", "cancel", "resume", "retry", "approve", "provider", "priority", "validate")
    for name in task_commands:
        s = sub.add_parser(name, help=_HELP[name])
        s.add_argument("task_name", nargs="?", metavar="TASK", help="Name of the Task; the same as --task TASK.")
        s.add_argument("--task", action="append", help="Name of the Task, if it is not given alone.")
        if name == "run": s.add_argument("--worker-child", help=argparse.SUPPRESS)
        if name == "approve": s.add_argument("--reviewer", required=True)
        if name == "provider":
            s.add_argument("--name", choices=tuple(PROVIDERS), required=True)
            s.add_argument("--model", help="Replacement Orca author model for this provider.")
            s.add_argument("--effort", help="Optional effort for the replacement model.")
        if name == "priority": s.add_argument("--value", choices=("high", "normal", "low"), required=True)
        if name == "resume": s.add_argument("--recover-running", action="store_true")
        if name == "validate":
            s.add_argument("--base", help="Adopt the exact current target SHA after the Git owner prepares this source; no Git mutation.")
            s.add_argument("--stage", choices=("in_progress", "checkpoint", "task_complete"), default="task_complete",
                           help="V1 in_progress (it says how many slow tests it left out) or V2 checkpoint feedback, or the final V3 validation; "
                                "in_progress/checkpoint never complete the Task. In BATON's own repository "
                                "a passed checkpoint is enough to approve a small change.")
            s.add_argument("--review", action="store_true",
                           help="With checkpoint, also ask for the cross review (and in strict the clean check) that these files lack. This may call the reviewing AI.")
    sub.add_parser("providers", help=_HELP["providers"])
    rd = sub.add_parser("rd", help="Bounded experiments on one metric").add_subparsers(dest="rd_command", required=True)
    s = rd.add_parser("start", help="Register an experiment; a worker or `rd run` carries it out"); s.add_argument("--request", required=True)
    rd.add_parser("list", help=_HELP["rd list"])
    for name in ("show", "run", "pause", "resume", "stop"):
        s = rd.add_parser(name, help=_HELP["rd " + name]); s.add_argument("--experiment", required=True)
        if name == "run": s.add_argument("--worker-child", help=argparse.SUPPRESS)
    groups = sub.add_parser("group", help=_HELP["group"]).add_subparsers(dest="group_command", required=True)
    s = groups.add_parser("create", help=_HELP["group create"]); s.add_argument("--request", required=True)
    s.add_argument("--use-lead", action="store_true", help="You agree that a lead AI splits this goal although the chosen structure is solo or combo.")
    groups.add_parser("list", help=_HELP["group list"])
    for name in ("show", "plan", "pause", "resume", "cancel"):
        s = groups.add_parser(name, help=_HELP["group " + name]); s.add_argument("--group", required=True)
        if name == "plan": s.add_argument("--request", required=True, help="A JSON file with {\"tasks\": [...]}.")
    s = sub.add_parser("assurance", help="Raise how strictly a Task is checked; then run `validate`")
    s.add_argument("--task", required=True); s.add_argument("--value", choices=("standard", "strict"), required=True)
    s = sub.add_parser("git-settings", help="Show which Git settings changed while an AI or a test ran, and accept them")
    s.add_argument("--accept", action="store_true", help="You looked at the settings and want to go on with them.")
    s = sub.add_parser("write-limit", help="Show whether the tests of this project can write only in their own folder, or change it")
    s.add_argument("--set", choices=("on", "off"))
    s = sub.add_parser("dashboard", help="Open the local page with progress, scores, token counts and the inbox")
    s.add_argument("--by", required=True, help="Your name for the record of answers: letters of any language, digits, - and _, without spaces.")
    s.add_argument("--port", type=int, default=0); s.add_argument("--no-browser", action="store_true")
    s = sub.add_parser("inbox", help="Show the Tasks and experiments that need your decision, or answer one of them")
    target = s.add_mutually_exclusive_group(); target.add_argument("--task"); target.add_argument("--experiment"); target.add_argument("--group")
    s.add_argument("--answer", choices=("approve", "retry", "recover", "answer", "cancel", "continue", "discard", "promote", "stop",
                                              "accept_plan", "replan", "restart", "collect", "review", "raise_limit"))
    s.add_argument("--token", help="The token shown with the Task; a state that changed since is refused.")
    s.add_argument("--by", help="Your name for the record: letters of any language, digits, - and _, without spaces.")
    s.add_argument("--text", help="With --answer answer: your reply to the author's question, at most 2,000 characters.")
    s = sub.add_parser("notify", help="Windows notifications for new inbox decisions (off by default); without an option, show the setting")
    options = s.add_mutually_exclusive_group()
    options.add_argument("--enable", action="store_true"); options.add_argument("--disable", action="store_true")
    options.add_argument("--test", action="store_true", help="Send one test notification now.")
    runtime = sub.add_parser("runtime", help=_HELP["runtime"]).add_subparsers(dest="runtime_command", required=True)
    runtime.add_parser("doctor", help=_HELP["runtime doctor"])
    for name in ("ingest", "review", "reconcile"):
        s = runtime.add_parser(name, help=_HELP["runtime " + name]); s.add_argument("--task", required=True)
        if name in {"ingest", "reconcile"}: s.add_argument("--request", required=True)
        if name == "review":
            s.add_argument("--request", help="Exact candidate and reviewer approval for a stored author-only route.")
    evidence = sub.add_parser("evidence", help=_HELP["evidence"]).add_subparsers(dest="evidence_command", required=True)
    s = evidence.add_parser("record", help=_HELP["evidence record"]); s.add_argument("--task", required=True); s.add_argument("--request", required=True)
    s = sub.add_parser("chats", help="Open the local page of your AI chats: problems found, solved and decided; analysis asks first")
    s.add_argument("--port", type=int, default=0); s.add_argument("--no-browser", action="store_true")
    s = sub.add_parser("credentials", help="Open the local API key page")
    s.add_argument("--port", type=int, default=8786); s.add_argument("--no-browser", action="store_true")
    sub.add_parser("credentials-list", help="List the names of registered API keys; never their values")
    sub.add_parser("credentials-import", help="Copy the existing Jipdam vault into BATON once; the original is kept")
    s = sub.add_parser("autocommit", help=_HELP["autocommit"])
    options = s.add_mutually_exclusive_group()
    options.add_argument("--enable", action="store_true"); options.add_argument("--disable", action="store_true")
    options.add_argument("--task")
    s = sub.add_parser("worker", help=_HELP["worker"]); s.add_argument("--once", action="store_true")
    s.add_argument("--parallel", type=int, choices=range(1, 5), default=1, help="How many independent Tasks may run at the same time (default 1). Their tests still run one after another.")
    args = p.parse_args(argv)
    scratch = None
    submitted = None  # the request of create/new-task, to name the refused field
    if args.command in task_commands:
        # Every --task is compared with TASK; without TASK the last --task counts, as it always did.
        named = args.task or [args.task_name]
        if named[-1] is None: sub.choices[args.command].error("a Task name is required: TASK or --task TASK")
        if args.task_name is not None and any(name != args.task_name for name in named):
            sub.choices[args.command].error("TASK and --task name two different Tasks")
        args.task = named[-1]
    try:
        if args.command == "memory":  # reached only with globals _memory_argv could not skip
            raise HarnessError("memory_invalid_arguments")
        if args.command == "credentials-list":
            from .credential_registry import registered
            result = registered()
            print(_line(result))
            return 0 if result["status"] == "ok" else 3
        if args.command == "chats":
            from .chat_dashboard import serve as serve_chats
            try: serve_chats(port=args.port, open_browser=not args.no_browser)
            except (OSError, OverflowError): raise HarnessError("local_server_unavailable") from None
            return 0
        if args.command in {"credentials", "credentials-import"}:
            return _credentials(args)
        if args.command == "quota-window":
            # Per-user ledger (BATON_HOME): usage windows belong to the account, not the workspace.
            from .quota_window_cli import run as quota_run
            return quota_run(args)
        if args.command == "skills":
            from .skills_cli import run as skills_run
            print(_line(skills_run(args, root)))
            return 0
        if args.command == "routing" and args.routing_command in {"notes", "rate"}:
            from . import model_notes
            if args.routing_command == "rate": result = model_notes.rate(root, args.role, args.model, args.verdict, args.note)
            elif args.accept: result = model_notes.accept(root, args.accept, args.draft)
            else: result = model_notes.overview(root, args.draft)
            print(_line(result))
            return 0
        if args.command == "routing" and args.routing_command not in {"report", "suggest"}:
            from .routing import is_local, resolve, resolve_local, routing_intent, show
            if args.routing_command == "show":
                print(_line(show(root, args.provider, args.preset, args.plan)))
                return 0
            if args.routing_command == "structure":
                from .structure import overview
                print(encode(overview(root)))
                return 0
            from .managed import validate
            task = validate(read_json(args.request), root)
            if is_local(task["execution"]):
                if "routing" not in task["execution"]: raise HarnessError("routing_request_required")
                result = resolve_local(root, task["execution"])
            else: result = resolve(root, routing_intent(task))
            from .assurance import advice_before
            advised = advice_before(task, root)
            if advised: result = {**result, "assurance_advice": advised}
            print(_line(result))
            return 3 if any(result[role]["blocker"] for role in ("author", "reviewer") if role in result) else 0
        if args.command == "runtime" and args.runtime_command == "doctor":
            from .runtime import OrcaCLI
            result = OrcaCLI().doctor()
            print(_line(result))
            return 0 if result["available"] else 3
        if args.command == "wiki" and args.wiki_command not in {"draft", "promote"}:
            from .wiki_cli import run as wiki_run
            result = wiki_run(args, root)
            print(_line(result))
            return 3 if isinstance(result, dict) and result.get("blocking") else 0
        if args.command == "input-check":
            from .input_check_cli import run as input_check_run
            result = input_check_run(args, root)
            print(_line(result))
            return 0 if result["status"] == "PASS" else 3
        if args.command == "handoff":
            from .handoff_cli import run as handoff_run
            result = handoff_run(args, root)
            print(_line(result))
            return 3 if result["status"] in {"blocked", "restore_incomplete"} else 0
        directory = (root / args.state_dir).resolve()
        if not directory.is_relative_to(root / ".local_runtime"):
            raise HarnessError("state_directory_must_be_local_runtime")
        if args.command == "setup":
            from . import setup
            if not args.check: return setup.guide(root, directory)
            result = setup.check(root, directory)
            print(_line(result))
            return 0 if result["ready"] else 3
        if args.command == "research":
            from .research_weekly import run as research_run
            result = research_run(args, root, directory)
            print(_line(result))
            return 3 if args.research_command in {"ask", "go"} and result["error"] else 0
        if args.command == "metrics":
            from .metrics_cli import run as metrics_run
            print(_line(metrics_run(args, directory, root=root)))
            return 0
        if args.command == "knowledge":
            from .knowledge import search
            result = search(root, args.query, limit=args.limit, sources=args.source or None, directory=directory)
            print(_line(result))
            return 3 if result["failed"] else 0
        if _only_looks(args) and not (directory / "state.sqlite3").exists():
            # An AI at work may look too, and a new file in its folder would count as a change outside its scope.
            scratch = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
            directory = Path(scratch.name)
        store = ManagedStore(directory, root)
        from .providers import create_providers
        providers = create_providers(codex_bin=args.codex_bin)
        child = getattr(args, "worker_child", None)  # PARALLEL-001: started by `worker --parallel`
        if child:
            from .parallel import follow
            follow(child)
        runner = Orchestrator(store, providers, queue_checks=bool(child))
        if args.command == "wiki":
            from .wiki_cli import run_shared
            result = run_shared(args, store)
            print(_line(result))
            return 3 if result["blocking"] else 0
        if args.command == "runtime":
            from .runtime import ingest, dispatch, reconcile
            if args.runtime_command == "review":
                request = read_json(args.request) if args.request else None
                if args.request and request is None:
                    raise HarnessError("invalid_routing_review_request")
                result = dispatch(store, args.task, review=True, review_request=request)
            elif args.runtime_command == "ingest":
                notification = read_json(args.request)
                try:
                    from .handoff_flow_cli import before_ingest, settled_report
                    reservation = before_ingest(root, directory, args.task, notification)
                except Exception:
                    reservation = False
                result = ingest(store, args.task, notification)
                # Only the optional card adapter is isolated. Product ingest above
                # runs once and keeps its original result or exception.
                handoff = {"status": "blocked", "reason": "local_handoff_preparation_failed"}
                if reservation is not False:
                    try:
                        handoff = settled_report(root, directory, args.task, notification, result, reservation)
                    except Exception:
                        pass
                result = {**result, "handoff": handoff}
            else: result = reconcile(store, args.task, read_json(args.request))
        elif args.command == "evidence":
            from .evidence import record
            result = record(store, args.task, read_json(args.request))
        elif args.command in {"create", "new-task"}:
            submitted = read_json(args.request)
            result = store.create(submitted)
            from .assurance import advice_before
            advised = advice_before(result["task"], root, registered=True) if result["state"] == "READY" else None
            if advised: result = {**result, "assurance_advice": advised}
        elif args.command == "plan":
            from .managed import validate
            from .isolation import check_context
            from .planning import build_plan
            values = read_json(args.request)
            safe(values)
            tasks = [validate(t, root, for_registration=True) for t in values["tasks"]]
            for task in tasks: check_context(task, root)
            result = {"objective": values["objective"], "order": build_plan(tasks), "tasks": tasks, "registered": False}
        elif args.command == "routing":
            from .ladder import report
            from .model_notes import suggest
            result = report(store) if args.routing_command == "report" else suggest(root, store)
        elif args.command in {"tasks", "status"}:
            result = store.get(args.task) if args.task else store.tasks(args.state)
        elif args.command == "inbox":
            from . import group, inbox, rd
            experiments = rd.Experiments(store)
            if args.answer:
                if not ((args.task or args.experiment or args.group) and args.token and args.by): raise HarnessError("inbox_answer_requires_task_token_by")
                result = inbox.respond(store, experiments, task=args.task, experiment=args.experiment, group=args.group, choice=args.answer, token=args.token, by=args.by, text=args.text)
            else:
                if args.token or args.by or args.text is not None: raise HarnessError("inbox_answer_required")
                result = {"pending": [] if args.experiment or args.group else [i for i in inbox.pending(store) if args.task in (None, i["task"])],
                          "experiments": [] if args.task or args.group else [i for i in rd.pending(experiments) if args.experiment in (None, i["experiment"])],
                          **({"groups": [] if args.task or args.experiment else [i for i in group.pending(store) if args.group in (None, i["group"])]}
                             if args.group or group.names(store) else {})}
                from . import skills
                if not (args.task or args.experiment or args.group) and skills.count(root): result["skills"] = skills.waiting(root)
        elif args.command == "rd":
            from . import rd
            experiments = rd.Experiments(store)
            if args.rd_command == "start": result = rd.describe(experiments.create(read_json(args.request)))
            elif args.rd_command == "list": result = [rd.describe(experiments.get(name)) for name in experiments.names()]
            elif args.rd_command == "run":
                with notify.watching(store): result = rd.describe(rd.run(experiments, providers, args.experiment, once=bool(child), queue_checks=bool(child)))
            elif args.rd_command == "resume": result = rd.describe(experiments.resume(args.experiment))
            elif args.rd_command == "show":
                row = experiments.get(args.experiment)
                result = {**rd.describe(row), "experiments": row["nodes"]}
            else: result = rd.describe(experiments.control(args.experiment, args.rd_command))
        elif args.command == "group":
            from . import group
            if args.group_command == "create": result = group.describe(store, group.create(store, read_json(args.request), use_lead=args.use_lead)["id"])
            elif args.group_command == "list": result = [group.describe(store, name) for name in group.names(store)]
            else:
                if args.group_command == "plan":
                    request = read_json(args.request)
                    if not isinstance(request, dict) or set(request) != {"tasks"}: raise HarnessError("plan_not_a_list")
                    group.propose(store, args.group, request["tasks"])
                elif args.group_command != "show": group.control(store, args.group, args.group_command)
                result = group.describe(store, args.group)
        elif args.command == "providers": result = {k: v.availability() for k, v in providers.items()}
        elif args.command == "autocommit":
            if args.task:
                from .autocommit import auto_commit_task
                from .isolation import repository_lock
                with repository_lock(store.root): result = auto_commit_task(store, args.task, force=True)
            else: result = store.auto_commit_setting(True if args.enable else False if args.disable else None)
        elif args.command == "notify":
            if args.test:
                result = notify.test(); print(_line(result))
                return 0 if result["sent"] else 3
            result = notify.setting(store, True if args.enable else False if args.disable else None)
        elif args.command == "run":
            with notify.watching(store): result = runner.run(args.task)
        elif args.command == "worker":
            before = store.tasks()
            with notify.watching(store):
                if args.parallel == 1: result = runner.worker(once=args.once)
                else:
                    from .parallel import work
                    options = ["--state-dir", args.state_dir, *(["--codex-bin", args.codex_bin] if args.codex_bin else [])]
                    result = work(runner, args.parallel, once=args.once, options=options)
            print(_line(result))
            return 3 if _stopped(before, result) else 0
        elif args.command == "report": result = store.export(args.task)
        elif args.command in {"pause", "cancel"}:
            if store.get(args.task)["task"]["execution"].get("runtime") == "orca":
                from .runtime import request_control
                result = request_control(store, args.task, args.command)
            else: result = store.control(args.task, args.command)
        elif args.command in {"resume", "retry"}: result = store.ready(args.task, recover=getattr(args, "recover_running", False))
        elif args.command == "approve":
            from .autocommit import auto_commit_task
            from .isolation import repository_lock
            with repository_lock(store.root):
                store.approve(args.task, args.reviewer)
                result = auto_commit_task(store, args.task)
        elif args.command == "provider":
            result = store.configure(args.task, provider=args.name, model=args.model, effort=args.effort)
        elif args.command == "assurance": result = store.configure(args.task, assurance=args.value)
        elif args.command == "git-settings":
            from .untouched import accept_settings
            result = accept_settings(store, args.accept)
        elif args.command == "write-limit":
            from .confine import switch
            result = switch(store, None if args.set is None else args.set == "on")
        elif args.command == "dashboard":
            from .dashboard import serve
            with notify.watching(store): serve(store, args.by, port=args.port, open_browser=not args.no_browser)
            return 0
        elif args.command == "priority": result = store.configure(args.task, priority=args.value)
        elif args.command == "validate":
            from .orchestrator import deferred_tests, left_to_ci_tests
            result = runner.verify(args.task, base_sha=args.base, stage=args.stage, review=args.review)
            left = deferred_tests(result["result"].get("validation"))
            on_ci = left_to_ci_tests(result["result"].get("validation"))
            if on_ci: result = {**result, "left_to_ci": {"tests": on_ci, "next": "the CI of the pull request"}}
            if left: result = {**result, "not_run": {"tests": left, "next": "validate --stage checkpoint"}}
            elif args.stage == "checkpoint" and result["state"] == "REVIEW_REQUIRED":
                from .assurance import next_step
                if next_step(store.get(args.task)["task"], result["result"]) == "validate":
                    result = {**result, "review_missing": {"next": "validate --stage checkpoint --review"}}
        if getattr(args, "table", False):
            from .observability import task_table
            print(task_table([result] if args.task else result))
        else: print(_line(result))
        if isinstance(result, dict) and result.get("state") in _STOPPED: return 3
        return 0
    except HarnessError as exc:
        from .routing import RouteBlocked
        result = {"status": "error", "error": str(exc)}
        if isinstance(exc, RouteBlocked):
            result["eligible_replacements"] = exc.eligible_replacements
        if getattr(exc, "where", None): result["where"] = exc.where
        if args.command in {"create", "new-task"}:
            from .planning import request_field
            field = request_field(str(exc), submitted)
            if field: result["field"] = field
        _print_error(result); return 2
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        _print_error({"status": "error", "error": "invalid_input_or_storage"}); return 2
    finally:
        if scratch: scratch.cleanup()


if __name__ == "__main__":
    sys.exit(main())
