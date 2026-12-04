"""Token-plan quota guard for MiniMax coding-plan accounts.

The `mmx` CLI reads the same coding-plan quota the codex agents spend
against: both authenticate with the same `sk-cp-...` key. The plan enforces a
rolling 5-hour window plus a weekly cap, and a request past either limit comes
back as HTTP 429.

Three call sites use this module:

- `team.launch.prepare_launch` refuses to dispatch a codex agent whose quota is
  already spent, so a doomed agent never starts.
- `hooks/quota_guard.py` warns codex agents while quota is still low. A warning
  only helps if it lands while the agent can still afford to act on it, so the
  threshold fires long before the window is empty.
- `hooks/quota_guard.py` reports the state to the lead, which can route the
  work to a claude-side agent instead of waiting out the window.

Everything fails open: an unreachable quota API must never block real work.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

try:
    from .paths import team_dir
except ImportError:  # direct execution: python3 .vibegame/team/quota.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from team.paths import team_dir


DEFAULT_INTERVAL_THRESHOLD = 20.0
DEFAULT_WEEKLY_THRESHOLD = 10.0
DEFAULT_CRITICAL_INTERVAL_THRESHOLD = 5.0
DEFAULT_CRITICAL_WEEKLY_THRESHOLD = 3.0

# Tool calls an agent may still spend once the window runs low. The budget
# shrinks as the window shrinks, so an agent always keeps enough room to
# write its handoff before it goes quiet.
LOW_TURN_BUDGET = 4
CRITICAL_TURN_BUDGET = 1
EXHAUSTED_TURN_BUDGET = 0
DEFAULT_CACHE_TTL = 60.0
MINIMAX_MODEL_PREFIX = "minimax"
QUOTA_COMMAND_TIMEOUT = 15.0
CACHE_FILENAME = "quota_cache.json"
GUARD_STATE_FILENAME = "quota_guard_state.json"

VERDICT_OK = "ok"
VERDICT_LOW = "low"
VERDICT_CRITICAL = "critical"
VERDICT_EXHAUSTED = "exhausted"

# How tight each verdict is. A higher rank means a tighter restriction, so a
# drop in rank means the quota recovered and any budget burned under the
# tighter tier no longer counts against the agent.
VERDICT_RANK = {
    VERDICT_OK: 0,
    VERDICT_LOW: 1,
    VERDICT_CRITICAL: 2,
    VERDICT_EXHAUSTED: 3,
}

SOURCE_LIVE = "live"
SOURCE_CACHE = "cache"
SOURCE_UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class QuotaState:
    """One reading of the coding-plan quota."""

    interval_percent: float = 100.0
    weekly_percent: float = 100.0
    reset_at: float = 0.0
    remains_seconds: float = 0.0
    fetched_at: float = 0.0
    source: str = SOURCE_UNAVAILABLE
    error: str | None = None

    @property
    def available(self) -> bool:
        return self.source in (SOURCE_LIVE, SOURCE_CACHE)

    @property
    def rank(self) -> int:
        """Restriction rank of this reading: higher means tighter."""
        return VERDICT_RANK[self.verdict()]

    def verdict(
        self,
        interval_threshold: float | None = None,
        weekly_threshold: float | None = None,
        critical_interval_threshold: float | None = None,
        critical_weekly_threshold: float | None = None,
    ) -> str:
        """Classify the reading. Unknown quota counts as OK (fail open)."""
        if not self.available:
            return VERDICT_OK
        interval_threshold = (
            thresholds()[0] if interval_threshold is None else interval_threshold
        )
        weekly_threshold = (
            thresholds()[1] if weekly_threshold is None else weekly_threshold
        )
        critical_interval_threshold = (
            critical_thresholds()[0]
            if critical_interval_threshold is None
            else critical_interval_threshold
        )
        critical_weekly_threshold = (
            critical_thresholds()[1]
            if critical_weekly_threshold is None
            else critical_weekly_threshold
        )
        if self.interval_percent <= 0 or self.weekly_percent <= 0:
            return VERDICT_EXHAUSTED
        if (
            self.interval_percent <= critical_interval_threshold
            or self.weekly_percent <= critical_weekly_threshold
        ):
            return VERDICT_CRITICAL
        if (
            self.interval_percent <= interval_threshold
            or self.weekly_percent <= weekly_threshold
        ):
            return VERDICT_LOW
        return VERDICT_OK

    def wait_seconds(self) -> int:
        """Seconds until the 5-hour window resets."""
        return max(0, int(math.ceil(self.remains_seconds)))


def thresholds() -> tuple[float, float]:
    """(interval, weekly) low-quota thresholds, in percent."""
    return (
        _env_float("VIBEGAME_QUOTA_INTERVAL_THRESHOLD", DEFAULT_INTERVAL_THRESHOLD),
        _env_float("VIBEGAME_QUOTA_WEEKLY_THRESHOLD", DEFAULT_WEEKLY_THRESHOLD),
    )


def critical_thresholds() -> tuple[float, float]:
    """(interval, weekly) critical-quota thresholds, in percent."""
    return (
        _env_float(
            "VIBEGAME_QUOTA_CRITICAL_INTERVAL_THRESHOLD",
            DEFAULT_CRITICAL_INTERVAL_THRESHOLD,
        ),
        _env_float(
            "VIBEGAME_QUOTA_CRITICAL_WEEKLY_THRESHOLD",
            DEFAULT_CRITICAL_WEEKLY_THRESHOLD,
        ),
    )


def cache_ttl() -> float:
    return _env_float("VIBEGAME_QUOTA_CACHE_TTL", DEFAULT_CACHE_TTL)


def disabled() -> bool:
    return os.environ.get("VIBEGAME_QUOTA_DISABLED", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )


def is_token_plan_model(model: str | None) -> bool:
    """True for models billed against the MiniMax token plan."""
    if not model:
        return False
    return model.strip().lower().startswith(MINIMAX_MODEL_PREFIX)


def cache_path() -> Path:
    return team_dir() / CACHE_FILENAME


def guard_state_path() -> Path:
    """Where the quota guard keeps its per-session counters.

    The Stop hook reads the same file to find out whether a session parked
    on the quota, so both sides must resolve it the same way: through
    `team_dir()`, not through the repository root.
    """
    return team_dir() / GUARD_STATE_FILENAME


def read_quota(force: bool = False, ttl: float | None = None) -> QuotaState:
    """Read the coding-plan quota, cached so concurrent agents share one call."""
    if disabled():
        return QuotaState(source=SOURCE_UNAVAILABLE, error="disabled")

    ttl = cache_ttl() if ttl is None else ttl
    if not force:
        cached = _read_cache()
        if cached is not None and (time.time() - cached.fetched_at) <= ttl:
            return QuotaState(
                interval_percent=cached.interval_percent,
                weekly_percent=cached.weekly_percent,
                reset_at=cached.reset_at,
                remains_seconds=cached.remains_seconds,
                fetched_at=cached.fetched_at,
                source=SOURCE_CACHE,
            )

    try:
        state = _fetch_live()
    except Exception as exc:  # quota API down, mmx missing, bad JSON
        return QuotaState(source=SOURCE_UNAVAILABLE, error=str(exc))
    _write_cache(state)
    return state


def describe(state: QuotaState) -> str:
    """One-line human summary of a reading."""
    if not state.available:
        return f"Token plan quota unavailable ({state.error or 'unknown reason'})"
    return (
        f"Token plan quota: {state.interval_percent:g}% left in the current 5h window "
        f"(resets {reset_label(state)}), {state.weekly_percent:g}% left this week"
    )


def reset_label(state: QuotaState) -> str:
    if state.reset_at <= 0:
        return "unknown"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(state.reset_at))


def wait_label(state: QuotaState) -> str:
    seconds = state.wait_seconds()
    hours, rest = divmod(seconds, 3600)
    minutes = rest // 60
    if hours:
        return f"{hours}h{minutes:02d}m"
    return f"{minutes}m"


def turn_budget(verdict: str) -> int:
    """Tool calls an agent may still spend in a window at this verdict."""
    if verdict == VERDICT_EXHAUSTED:
        return EXHAUSTED_TURN_BUDGET
    if verdict == VERDICT_CRITICAL:
        return CRITICAL_TURN_BUDGET
    return LOW_TURN_BUDGET


def park_seconds(state: QuotaState) -> int:
    """Seconds to sleep so the window rolls over with a little margin."""
    return state.wait_seconds() + 60


def low_quota_context(state: QuotaState, used: int = 0, budget: int = 0) -> str:
    """Guidance injected into the agent context while quota is running low.

    The wording matters as much as the threshold. The previous version said
    "wrap up" and the agent read that as "keep polling, but more slowly": each
    poll was one more request against the window, and it went from 12% to zero
    in ten minutes. The text now says what a tool call costs and which three
    things are actually worth doing.
    """
    remaining = max(budget - used, 0)
    return (
        f"[token-plan-quota] {describe(state)}.\n"
        "The quota is shared by every codex agent on the account, so it can run "
        "out while you are still working, and it only reopens at the reset time.\n"
        f"You have {remaining} tool call(s) left before the guard stops you. Every "
        "tool call is one more request against this window, so spend them on the "
        "handoff, not on waiting:\n"
        "- Write your findings to the task log now. The file tools stay available "
        "even after the budget runs out.\n"
        "- Do not sleep and poll a teammate. A poll is a tool call like any other, "
        "and a poll loop is the classic way to empty the last of a window.\n"
        "- To wait for the window to reopen, end your turn. Ending a turn costs "
        "nothing; a sleep inside a turn has to be polled back, and the guard "
        "refuses polls once the budget is gone.\n"
        "- Ending your turn is free. Waiting is not."
    )


def budget_spent_context(state: QuotaState, used: int, budget: int) -> str:
    """Reason returned when a tool call exceeds the window's budget."""
    return (
        f"{describe(state)}. The tool-call budget for this window is spent "
        f"({used}/{budget}). Do not retry this call.\n"
        "Write your handoff with the file tools (they still work), then end your "
        "turn so the lead can pick it up.\n"
        f"The window reopens at {reset_label(state)} (in {wait_label(state)}). Wait "
        "for it by ending your turn, not by sleeping: a sleep inside a turn has to "
        "be polled back, and every poll is another request against a window that "
        "is already empty."
    )


def exhausted_quota_context(state: QuotaState) -> str:
    """Reason returned when the window is empty."""
    return (
        f"{describe(state)}. Requests are rejected until the window resets at "
        f"{reset_label(state)} (in {wait_label(state)}); the upstream error may read "
        "'high demand' rather than HTTP 429, so do not wait for a clean 429.\n"
        "Do not retry this call and do not start new work. Write your handoff with "
        "the file tools, then end your turn and report the block to the lead so it "
        "can route the work to a claude-side agent.\n"
        f"The window reopens at {reset_label(state)}. Wait for it by ending your "
        "turn, not by sleeping: a sleep inside a turn has to be polled back, and "
        "every poll is another request against an empty window."
    )


def _env_float(name: str, fallback: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return fallback
    try:
        return float(raw)
    except ValueError:
        return fallback


def _fetch_live() -> QuotaState:
    result = subprocess.run(
        ["mmx", "quota", "show", "--output", "json"],
        capture_output=True,
        text=True,
        timeout=QUOTA_COMMAND_TIMEOUT,
    )
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()
        tail = detail[-1] if detail else ""
        raise RuntimeError(f"mmx quota show exited {result.returncode}: {tail}")
    return _parse(json.loads(result.stdout))


def _parse(payload: dict) -> QuotaState:
    entries = payload.get("model_remains") or []
    if not isinstance(entries, list) or not entries:
        raise ValueError("quota response has no model_remains entries")
    entry = entries[0]
    if not isinstance(entry, dict):
        raise ValueError("quota response entry is not an object")
    return QuotaState(
        interval_percent=float(entry.get("current_interval_remaining_percent", 100)),
        weekly_percent=float(entry.get("current_weekly_remaining_percent", 100)),
        reset_at=float(entry.get("end_time", 0)) / 1000.0,
        remains_seconds=float(entry.get("remains_time", 0)) / 1000.0,
        fetched_at=time.time(),
        source=SOURCE_LIVE,
    )


def _read_cache() -> QuotaState | None:
    path = cache_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    try:
        return QuotaState(
            interval_percent=float(data.get("interval_percent", 100)),
            weekly_percent=float(data.get("weekly_percent", 100)),
            reset_at=float(data.get("reset_at", 0)),
            remains_seconds=float(data.get("remains_seconds", 0)),
            fetched_at=float(data.get("fetched_at", 0)),
            source=SOURCE_CACHE,
        )
    except (TypeError, ValueError):
        return None


def _write_cache(state: QuotaState) -> None:
    """Atomic write so concurrent agents never read a half-written file."""
    path = cache_path()
    payload = {
        "interval_percent": state.interval_percent,
        "weekly_percent": state.weekly_percent,
        "reset_at": state.reset_at,
        "remains_seconds": state.remains_seconds,
        "fetched_at": state.fetched_at,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def main() -> int:
    """Manual inspection: python3 .vibegame/team/quota.py [--json]"""
    if "--json" in sys.argv:
        state = read_quota(force=True)
        print(
            json.dumps(
                {
                    "interval_percent": state.interval_percent,
                    "weekly_percent": state.weekly_percent,
                    "reset_at": state.reset_at,
                    "reset_label": reset_label(state),
                    "remains_seconds": state.remains_seconds,
                    "verdict": state.verdict(),
                    "source": state.source,
                    "error": state.error,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    state = read_quota(force=True)
    print(describe(state))
    print(f"verdict={state.verdict()} source={state.source}")
    if state.error:
        print(f"error={state.error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
