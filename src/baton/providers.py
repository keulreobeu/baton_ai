"""The one list of providers and the one way to start them (SWAP-001 REQ-01).

The list is static code: neither settings nor repository files can add a provider, because a file
that a model edits could then avoid the billing check. Adding one means an adapter, a line here
and its tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .cli_providers import AntigravityCLIProvider, ClaudeCLIProvider, antigravity_usage, claude_usage
from .contracts import HarnessError
from .execution import CodexCLIProvider, ExecutionResult, GMSProvider, MockProvider, RunRequest, StopCheck, codex_usage
from .subscription import ANTIGRAVITY, CLAUDE, CODEX, Subscription

# Why a check refused, and the reason a Task then shows. None of these selects a stronger model.
REFUSED = {"billing": "billing_path_blocked", "policy": "provider_policy_blocked", "unverified": "login_status_unverified",
           "auth": "auth", "disabled": "provider_disabled_by_settings", "not_installed": "provider_unavailable", "unavailable": "unavailable"}
ERRORS = {"quota", "quota_exhausted", "auth", "not_installed", "permission", "rate_limit", "network", "timeout",
          "uncertain", "budget", "unavailable", "unknown"}
STOPS = {"pause", "cancel", "stop"}
EFFORTS = ("low", "medium", "high", "xhigh", "max")


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    adapter: type
    options: Callable[[dict], dict] = field(default=lambda given: {})  # constructor arguments from the command line
    opt_in: str | None = None  # the option that must be on before the provider exists at all
    roles: tuple[str, ...] = ("author", "review")  # both for an AI that a Task may list in `providers`
    single: bool = False       # may also run a Task without a `providers` list
    subscription: Subscription | None = None  # its billing, permission and login checks
    # What it can do
    resumes: bool = False      # continues an earlier session of its own
    reports_reset: bool = False  # says when a used-up window opens again
    efforts: tuple[str, ...] = EFFORTS
    metered: bool = False      # a run without a clear end may already be billed: never retried on its own
    # How its usage is read and shown
    usage: Callable[[dict], dict] | None = None
    total_without_cache: bool = False  # its own total leaves out cache reads
    counted_versions: frozenset = frozenset()  # versions whose usage is complete accounting
    surface: str = "not_integrated"
    usage_source: str = "offline_contract"
    coverage: str = "observed_unverified"

    @property
    def title(self) -> str:
        return getattr(self.adapter, "title", self.name)


def registry(*specs: ProviderSpec) -> dict[str, ProviderSpec]:
    """The specs by name. A provider that calls out without its own check cannot be listed."""
    for spec in specs:
        if getattr(spec.adapter, "external_calls", True) is not False and not callable(getattr(spec.adapter, "preflight", None)):
            raise HarnessError("provider_preflight_required")
        # GMS, the one paid exception, sits behind its own switch; everything else proves a subscription login.
        if getattr(spec.adapter, "external_calls", True) is not False and spec.subscription is None and not (spec.adapter is GMSProvider and spec.opt_in):
            raise HarnessError("provider_preflight_required")
    table = {spec.name: spec for spec in specs}
    if len(table) != len(specs): raise HarnessError("duplicate_provider")
    return table


PROVIDERS = registry(
    ProviderSpec("codex", CodexCLIProvider, lambda given: {"binary": given["codex_bin"]} if given.get("codex_bin") else {},
                 single=True, subscription=CODEX, resumes=True, reports_reset=True, usage=codex_usage, counted_versions=frozenset({"0.164.0"}),
                 surface="codex_cli_local", usage_source="codex_cli_jsonl", coverage="supported_0.164.0"),
    ProviderSpec("claude", ClaudeCLIProvider, subscription=CLAUDE, reports_reset=True, usage=claude_usage,
                 surface="claude_cli_local", usage_source="claude_cli_json"),
    ProviderSpec("antigravity", AntigravityCLIProvider, subscription=ANTIGRAVITY, reports_reset=True, usage=antigravity_usage,
                 total_without_cache=True, surface="antigravity_cli_local", usage_source="antigravity_cli_jsonl"),
    ProviderSpec("gms", GMSProvider, lambda given: {key: given[name] for key, name in (("port", "gms_port"), ("scratch", "scratch")) if name in given},
                 opt_in="enable_gms", roles=("author",), single=True, metered=True, surface="gms", coverage="not_integrated"),
    ProviderSpec("mock", MockProvider, roles=("author",), single=True, surface="mock", coverage="synthetic_only"),
)


def listed() -> list[str]:
    """AIs that a Task may name in `providers` and `review_providers`."""
    return [name for name, spec in PROVIDERS.items() if {"author", "review"} <= set(spec.roles)]


def single() -> list[str]:
    return [name for name, spec in PROVIDERS.items() if spec.single]


def create_providers(**given) -> dict:
    return {name: spec.adapter(**spec.options(given)) for name, spec in PROVIDERS.items() if not spec.opt_in or given.get(spec.opt_in)}


class Checked:
    """The answer of a provider's own check, and the only way to start that provider afterwards."""

    def __init__(self, provider, cwd: Path, should_stop: StopCheck, refused: str | None, detail: str):
        self.refused, self.detail = refused, detail
        self._provider, self._cwd, self._stop, self._used = provider, cwd, should_stop, False

    def run(self, request: RunRequest) -> ExecutionResult:
        if self.refused or self._used or request.cwd != self._cwd: raise HarnessError("provider_check_required")
        self._used = True  # one check, one run
        outcome = self._provider.execute(request, self._stop)
        if outcome.error is not None and outcome.error not in ERRORS | STOPS: outcome.error = "unknown"
        return outcome


def check_provider(name: str, provider, cwd: Path, should_stop: StopCheck, root: Path) -> Checked:
    """Authors, reviewers and R&D all pass here right before a run; an adapter cannot skip it.

    `root` is the project, whose settings may switch an AI off; `cwd` is where the AI will work.
    """
    from .adapter_settings import disabled_ais
    try: off = "switched off in the settings" if name in disabled_ais(root) else None
    except HarnessError as exc: off = str(exc)  # unreadable settings may have switched it off
    if off: return Checked(provider, cwd, should_stop, "disabled", off)
    check = getattr(provider, "preflight", None)
    if check is None:
        if getattr(provider, "external_calls", True) is not False: raise HarnessError("provider_preflight_required")
        return Checked(provider, cwd, should_stop, None, "")
    refused, detail = check(cwd, should_stop)
    if refused is not None and refused not in REFUSED: refused = "unverified"
    return Checked(provider, cwd, should_stop, refused, detail)
