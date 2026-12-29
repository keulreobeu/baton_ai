"""The one list of providers and the one way to start them (SWAP-001 REQ-01).

The list is static code: neither settings nor repository files can add a provider, because a file
that a model edits could then avoid the billing check. Adding one means an adapter, a line here
and its tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .cli_providers import AntigravityCLIProvider, ClaudeCLIProvider
from .contracts import HarnessError
from .execution import CodexCLIProvider, ExecutionResult, GMSProvider, MockProvider, RunRequest, StopCheck

# Why a check refused, and the reason a Task then shows. None of these selects a stronger model.
REFUSED = {"billing": "billing_path_blocked", "policy": "provider_policy_blocked", "unverified": "login_status_unverified",
           "auth": "auth", "not_installed": "provider_unavailable", "unavailable": "unavailable"}
ERRORS = {"quota", "quota_exhausted", "auth", "not_installed", "permission", "rate_limit", "network", "timeout",
          "uncertain", "budget", "unavailable", "unknown"}
STOPS = {"pause", "cancel", "stop"}


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    adapter: type
    options: Callable[[dict], dict] = field(default=lambda given: {})  # constructor arguments from the command line
    opt_in: str | None = None  # the option that must be on before the provider exists at all


def registry(*specs: ProviderSpec) -> dict[str, ProviderSpec]:
    """The specs by name. A provider that calls out without its own check cannot be listed."""
    for spec in specs:
        if getattr(spec.adapter, "external_calls", True) is not False and not callable(getattr(spec.adapter, "preflight", None)):
            raise HarnessError("provider_preflight_required")
    table = {spec.name: spec for spec in specs}
    if len(table) != len(specs): raise HarnessError("duplicate_provider")
    return table


PROVIDERS = registry(
    ProviderSpec("claude", ClaudeCLIProvider),
    ProviderSpec("antigravity", AntigravityCLIProvider),
    ProviderSpec("codex", CodexCLIProvider, lambda given: {"binary": given["codex_bin"]} if given.get("codex_bin") else {}),
    ProviderSpec("mock", MockProvider),
    ProviderSpec("gms", GMSProvider, lambda given: {key: given[name] for key, name in (("port", "gms_port"), ("scratch", "scratch")) if name in given},
                 opt_in="enable_gms"),
)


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


def check_provider(provider, cwd: Path, should_stop: StopCheck) -> Checked:
    """Authors, reviewers and R&D all pass here right before a run; an adapter cannot skip it."""
    check = getattr(provider, "preflight", None)
    if check is None:
        if getattr(provider, "external_calls", True) is not False: raise HarnessError("provider_preflight_required")
        return Checked(provider, cwd, should_stop, None, "")
    refused, detail = check(cwd, should_stop)
    if refused is not None and refused not in REFUSED: refused = "unverified"
    return Checked(provider, cwd, should_stop, refused, detail)
