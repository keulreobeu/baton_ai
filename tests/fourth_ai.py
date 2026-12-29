"""A made-up fourth AI: one adapter file and one registration (SWAP-001 AC-11). No such program exists."""
from baton.cli_providers import _CLIProvider
from baton.providers import ProviderSpec
from baton.subscription import Subscription


class FourthCLIProvider(_CLIProvider):
    name = binary = "fourth"
    title = "Fourth"

    def _argv(self, request, sandbox): return ["--access", "read" if sandbox == "read-only" else "edit"]

    def _final(self, record): return record if isinstance(record, dict) and "answer" in record else None

    def _outcome(self, payload):
        error = payload.get("error") or ""
        return not error and "answer" in payload, str(payload.get("answer", "")), error


def _signed_in(code, stdout, stderr):
    return (None, "member") if stdout.strip() == "member" else ("auth", "fourth_not_logged_in") if stdout.strip() == "guest" else ("unverified", "auth_status_unknown")


FOURTH = ProviderSpec(
    "fourth", FourthCLIProvider, reports_reset=True, surface="fourth_cli_local", usage_source="fourth_cli_json",
    subscription=Subscription(("whoami", "status"), _signed_in, lambda env, home, project: [], billing_env=("FOURTH_API_KEY",)),
    usage=lambda raw: {"input_total": raw.get("input_tokens"), "input_uncached": raw.get("input_tokens")})
