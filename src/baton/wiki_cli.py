"""Wiki management commands used by local agents and the managed worker."""
from .cli import read_json
from .wiki import Wiki


def parser(sub):
    p = sub.add_parser("wiki", help="Manage evidence, lifecycle, active search and connector outbox")
    commands = p.add_subparsers(dest="wiki_command", required=True)
    for name in ("catalog", "metrics", "pending", "maintenance", "retry"):
        s = commands.add_parser(name)
        if name == "maintenance":
            s.add_argument("--changed-path", action="append", default=[])
        if name == "retry":
            s.add_argument("--channel", choices=("markdown", "wiki", "jira"), default="markdown")
    for name in ("event", "transition", "merge", "configure", "receipt", "review-shared", "bind-existing"):
        s = commands.add_parser(name)
        s.add_argument("--request", required=True)
    s = commands.add_parser("draft", help="Register a Task that turns every shared note of one topic into a wiki draft; starts nothing")
    s.add_argument("--topic", required=True); s.add_argument("--task", required=True, help="Name of the new Task")
    from .providers import listed
    s.add_argument("--provider", action="append", choices=listed(), required=True, help="Who writes it; repeat for the order of switching")
    s.add_argument("--assurance", choices=("fast", "standard", "strict")); s.add_argument("--path", help="Draft file outside the wiki folder")
    s = commands.add_parser("promote", help="Show a draft and its token; with --token and --by, publish exactly what was shown")
    s.add_argument("--task", help="The completed Task of `wiki draft`"); s.add_argument("--draft", help="A draft file in this repository")
    s.add_argument("--token"); s.add_argument("--by", help="Your name for the record: you read the draft and its sources and approve it")
    s.add_argument("--independent-topic", action="store_true", help="You compared it with the similar pages and it is another topic")
    s = commands.add_parser("decision"); s.add_argument("--event", required=True)
    s = commands.add_parser("history"); s.add_argument("--document", required=True)
    s = commands.add_parser("delivery"); s.add_argument("--id", required=True)
    s = commands.add_parser("remote-hash"); s.add_argument("--file", required=True)
    s = commands.add_parser("search")
    s.add_argument("--query", default="")
    s.add_argument("--status", default="ACTIVE")
    s.add_argument("--environment"); s.add_argument("--version")


def run(args, root):
    if args.wiki_command == "remote-hash":
        from .contracts import HarnessError
        from .wiki_contracts import remote_hash
        path = (root / args.file).resolve()
        if not path.is_relative_to(root / ".local_runtime") or not path.is_file():
            raise HarnessError("wiki_readback_file_unavailable")
        return {"remote_hash": remote_hash(path.read_text(encoding="utf-8")), "normalization": "UTF-8/LF/one-final-newline"}
    wiki = Wiki(root)
    cmd = args.wiki_command
    if cmd in {"catalog", "metrics", "pending"}:
        return getattr(wiki, cmd)()
    if cmd == "event": return wiki.process(read_json(args.request))
    if cmd == "review-shared": return wiki.review_shared(read_json(args.request))
    if cmd == "bind-existing": return wiki.bind_existing(read_json(args.request))
    if cmd in {"transition", "merge", "configure", "receipt"}:
        return getattr(wiki, cmd)(read_json(args.request))
    if cmd == "maintenance": return wiki.maintain(changed_paths=args.changed_path)
    if cmd == "retry": return wiki.retry(channel=args.channel)
    if cmd == "decision": return wiki.decision(args.event)
    if cmd == "history": return wiki.history(args.document)
    if cmd == "delivery": return wiki.delivery(args.id)
    if cmd == "search": return wiki.search(args.query, status=args.status, environment=args.environment, version=args.version)


def run_shared(args, store):
    """The two commands that also need the Tasks and the shared notes."""
    from .wiki_promote import cleanup_task, promote
    if args.wiki_command == "promote":
        return promote(store, task=args.task, draft=args.draft, token=args.token, by=args.by, independent=args.independent_topic)
    body, left = cleanup_task(store.root, args.topic, args.task, args.provider, assurance=args.assurance, path=args.path)
    row = store.create(body)
    return {"task": row["id"], "state": row["state"], "draft": body["scope"]["allowed_paths"][0], "notes": body["execution"]["knowledge"]["memory"],
            "excluded": left, "blocking": False}


def assess(store, task_id, result):
    """Record verification without treating a worker's unmerged code as published truth."""
    from .contracts import digest
    from .contracts import HarnessError
    from .wiki_contracts import WIKI_DIR
    from .wiki_home import DEFAULT_DIR, original_folder, wiki_folder
    # The original folder decides, also for a worktree whose branch lacks the policy file.
    home, elsewhere = store.root, False
    try:
        home, elsewhere = original_folder(store.root)
        elsewhere = elsewhere or not home.samefile(store.root)
    except HarnessError as exc: elsewhere = str(exc) != "memory_not_git_repository"
    places, refused = [], None
    for root in dict.fromkeys((home, store.root)):
        try: places.append(root / wiki_folder(root)[0])
        except HarnessError as exc:
            refused = str(exc)
            if refused != "wiki_folder_choice_required": return {"action": "REVIEW_REQUIRED", "reason": refused, "blocking": True}
            places += [root / name for name in (WIKI_DIR, DEFAULT_DIR)]
    if not any((place / "LIFECYCLE_POLICY.md").is_file() for place in places):
        return {"action": "SKIP", "reason": "wiki_policy_not_enabled", "blocking": False}
    if elsewhere and not refused: refused = "wiki_original_folder_required"
    if refused: return {"action": "REVIEW_REQUIRED", "reason": refused, "blocking": True}
    row = store.get(task_id)
    request = dict(row["task"].get("documentation", {}))
    request.update(event_id="VALIDATED-" + digest([task_id, result.get("changed_files"), result.get("validation")])[:32],
                   event_type="task_verified", task_id=task_id, verified=True, validation_passed=True)
    if not result.get("changed_files") and not request.get("reasons"):
        request["exclude"] = "no_changes"
    decision = Wiki(store.root).process(request)
    return decision
