"""The retry rule for model calls: which refusals are temporary, how long to wait, when to give up."""

import time
from dataclasses import dataclass

from harness.config import Limits
from harness.models import ModelSession, ModelTurn, ModelUnavailable
from harness.trace import Trace

TEMPORARY_STATUSES = {429, 500, 502, 503, 504, 529}
# Only the provider's retry-after is capped, never a wait the user set (D4).
RETRY_AFTER_CAP = 120

# The one name tests replace, so no test waits real time (D5).
wait = time.sleep


@dataclass
class Waited:
    """A run's retries so far, added to before each wait so the counts survive a failed call (D1)."""
    retries: int = 0
    seconds: float = 0


def step_with_retries(session: ModelSession, limits: Limits, trace: Trace, waited: Waited) -> ModelTurn:
    """One model call, made again after a wait while the server refuses it with a temporary status."""
    retries = 0
    while True:
        try:
            return session.step()
        except ModelUnavailable as error:
            # A status of None is a connection or credentials failure; it fails at once, as before (D3, D9).
            if error.status not in TEMPORARY_STATUSES or limits.max_model_retries == 0:
                raise
            if retries == limits.max_model_retries:
                times = "1 retry" if retries == 1 else f"{retries} retries"
                raise ModelUnavailable(f"{error} (after {times})", error.status, error.retry_after) from error
            refusal = error
        # The wait is outside the handler: an interrupt raised inside it would print the provider's raw
        # error as its context, and that text may echo the API key (review finding 1).
        retries += 1
        seconds = _wait_seconds(limits.model_retry_waits, retries, refusal.retry_after)
        waited.retries += 1
        waited.seconds += seconds
        # The message was already cleaned of the API key by the adapter that raised it (D8).
        trace.notice("model_retry",
                     f"{refusal.status}: waiting {seconds:g}s (retry {retries} of {limits.max_model_retries})",
                     attempt=retries, status=refusal.status, wait_seconds=seconds, reason=str(refusal))
        wait(seconds)


def _wait_seconds(schedule: list, retry: int, retry_after: float | None) -> float:
    scheduled = schedule[min(retry, len(schedule)) - 1]
    if retry_after is None:
        return scheduled
    return max(scheduled, min(retry_after, RETRY_AFTER_CAP))
