#!/usr/bin/env python3
"""Quota guard hook for Codex agents running on a MiniMax token plan.

Registered for three events:

- `SessionStart` tells the agent the quota state before it starts working.
- `PreToolUse` enforces a tool-call budget once the window runs low. A warning
  alone does not work: the agent reads it as "be more economical" and keeps
  polling a teammate every few minutes, and every one of those polls is a
  full turn that re-reads the whole conversation. That is how a window with
  12% left goes to zero in ten minutes. So once the window is low the agent
  gets a small, explicit number of tool calls to spend on wrapping up, and
  after that only the park command and quota inspection are allowed.
- `PreCompact` reports the state at the moment the context is compacted, which
  is usually where a long task burns its last tokens.

The budget shrinks as the window shrinks: low quota allows a few calls, a
critical window allows one, an exhausted window allows none. File tools stay
available in every state so the agent can always write its handoff.

The hook fails open: any error means "allow, silently".
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from team import quota  # noqa: E402


# Codex reports the shell tool as "Bash"; other runners spell it differently.
SHELL_TOOLS = {
    "bash",
    "shell",
    "exec_command",
    "local_shell",
    "container.exec",
    "run_command",
    "terminal",
}
SHELL_COMMAND_KEYS = ("command", "cmd", "commands", "script", "shell_command")

# Polling a running command is a turn like any other, and it is how an agent
# burns a window while "waiting" for a teammate.
POLL_TOOLS = {"write_stdin", "write_stdin_continue", "unified_exec_write"}

# Commands that only read the quota. These stay free: the agent needs a way to
# check whether the window reopened.
INSPECTION_PATTERNS = (
    re.compile(r"^mmx\s+quota\s+show\b"),
    re.compile(r"^python3?\s+\S*quota\.py\b"),
)

# `sleep 300`, `sleep 5m`, `sleep 1.5h`.
SLEEP_PATTERN = re.compile(r"^sleep\s+([0-9]+(?:\.[0-9]+)?)([smh]?)$")



QUOTE_CHARS = "'" + chr(34)
INTERPRETER_PREFIX = re.compile(r"^(?:bash|sh|zsh|dash)\s+-[a-z]*c\s+")


def _log(message: str) -> None:
    print(f"[quota_guard] {message}", file=sys.stderr)


def _now_iso() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        git = parent / ".git"
        if git.is_dir() or git.is_file():
            return parent
    return Path(__file__).resolve().parents[2]


def _append_log(payload: dict) -> None:
    try:
        path = _repo_root() / ".vibegame" / "logs" / "quota-guard.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{_now_iso()}] {json.dumps(payload, ensure_ascii=False)}\n")
    except OSError:
        pass


def _read_payload() -> dict:
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _emit(output: dict) -> None:
    print(json.dumps(output, ensure_ascii=False))


def _shell_command_text(tool_input: object) -> str:
    """Flatten whatever shape the shell tool used for its command."""
    if isinstance(tool_input, str):
        return tool_input
    if not isinstance(tool_input, dict):
        return ""
    parts: list[str] = []
    for key in SHELL_COMMAND_KEYS:
        value = tool_input.get(key)
        if isinstance(value, str):
            parts.append(value)
        elif isinstance(value, (list, tuple)):
            parts.extend(str(item) for item in value if isinstance(item, str))
    return " ".join(parts)


def _segments(command: str) -> list[str]:
    """Split a shell command into the pieces the guard reasons about."""
    parts = [seg.strip() for seg in re.split(r"&&|\|\||[;\n|&]", command)]
    normalized: list[str] = []
    for part in parts:
        if not part:
            continue
        cleaned = part.strip(QUOTE_CHARS)
        cleaned = INTERPRETER_PREFIX.sub("", cleaned).strip(QUOTE_CHARS)
        if cleaned:
            normalized.append(cleaned)
    return normalized


def _is_inspection(segments: list[str]) -> bool:
    """True when every segment only reads the quota."""
    if not segments:
        return False
    return all(
        any(pattern.match(segment) for pattern in INSPECTION_PATTERNS)
        for segment in segments
    )


def _sleep_seconds(segment: str) -> float | None:
    """Seconds a `sleep` segment waits for, or None when it is not a sleep."""
    match = SLEEP_PATTERN.match(segment)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2)
    if unit == "m":
        return amount * 60
    if unit == "h":
        return amount * 3600
    return amount


def _is_park(segments: list[str], park_seconds: float) -> bool:
    """True when the command waits out the window in one go."""
    if len(segments) != 1:
        return False
    waited = _sleep_seconds(segments[0])
    return waited is not None and waited >= park_seconds


def _state_file() -> Path:
    return quota.guard_state_path()


def _load_budgets() -> dict:
    try:
        data = json.loads(_state_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    sessions = data.get("sessions")
    return sessions if isinstance(sessions, dict) else {}


def _save_budgets(sessions: dict) -> None:
    path = _state_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"version": 1, "sessions": sessions}, ensure_ascii=False),
            encoding="utf-8",
        )
        tmp.replace(path)
    except OSError:
        pass


def _quota_recovered(entry: dict, state: quota.QuotaState) -> bool:
    """True when the reading is healthier than the one the counter was built on.

    Three signals, in order of reliability: the restriction tier loosened,
    the 5h window replenished, or the weekly cap replenished. Any of them
    means the earlier spend no longer counts against the current budget.
    """
    try:
        previous_rank = int(
            entry.get("rank", quota.VERDICT_RANK[quota.VERDICT_LOW])
        )
    except (TypeError, ValueError):
        previous_rank = quota.VERDICT_RANK[quota.VERDICT_LOW]
    if state.rank < previous_rank:
        return True
    try:
        previous_interval = float(entry.get("interval", state.interval_percent))
        previous_weekly = float(entry.get("weekly", state.weekly_percent))
    except (TypeError, ValueError):
        return False
    if state.interval_percent > previous_interval + 0.5:
        return True
    return state.weekly_percent > previous_weekly + 0.5


def _spend_call(
    session_id: str,
    budget: int,
    window: str,
    state: quota.QuotaState,
) -> int:
    """Count one tool call against the session budget for this window.

    The counter resets when the quota window rolls over and, just as
    importantly, when the quota *recovers*. Without that second reset a
    single transient low reading burns the whole window's budget: the agent
    spends four calls at 12%, the quota climbs back to 90%, and every later
    low reading finds `used` already at the limit and denies the call for
    the rest of the window even though the account has plenty of quota.
    """
    sessions = _load_budgets()
    entry = sessions.get(session_id)
    used = 0
    if isinstance(entry, dict) and entry.get("window") == window:
        used = int(entry.get("used", 0))
        if _quota_recovered(entry, state):
            used = 0
    used += 1
    sessions[session_id] = {
        "window": window,
        "used": used,
        "rank": state.rank,
        "interval": state.interval_percent,
        "weekly": state.weekly_percent,
    }
    _save_budgets(sessions)
    return used


def _clear_budget(session_id: str) -> None:
    """Drop a session's counter once the quota is healthy again."""
    sessions = _load_budgets()
    if sessions.pop(session_id, None) is not None:
        _save_budgets(sessions)


def _mark_warned(session_id: str) -> None:
    """Record that this session was just told the quota is running low.

    The Stop hook reads this: a session that was warned and then ended its
    turn is parked on the quota, and the cheapest way to wait for the window
    to reopen is to hold that turn open instead of letting the session idle.
    """
    sessions = _load_budgets()
    entry = sessions.get(session_id)
    if not isinstance(entry, dict):
        entry = {}
    entry["warned_at"] = time.time()
    sessions[session_id] = entry
    _save_budgets(sessions)


def warned_at(session_id: str) -> float:
    """Epoch seconds of the last quota warning for this session, or 0."""
    entry = _load_budgets().get(session_id)
    if not isinstance(entry, dict):
        return 0.0
    try:
        return float(entry.get("warned_at", 0.0))
    except (TypeError, ValueError):
        return 0.0


def _state_payload(state: quota.QuotaState) -> dict:
    verdict = state.verdict()
    return {
        "interval_percent": state.interval_percent,
        "weekly_percent": state.weekly_percent,
        "verdict": verdict,
        "turn_budget": quota.turn_budget(verdict),
        "park_seconds": quota.park_seconds(state),
        "reset_label": quota.reset_label(state),
        "wait_label": quota.wait_label(state),
    }


def handle_session_start(state: quota.QuotaState, session_id: str = "unknown") -> None:
    verdict = state.verdict()
    if verdict == quota.VERDICT_OK:
        return
    budget = quota.turn_budget(verdict)
    _emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": quota.low_quota_context(state, budget=budget),
            }
        }
    )


def handle_pre_tool_use(state: quota.QuotaState, payload: dict) -> dict:
    verdict = state.verdict()
    session_id = str(payload.get("session_id") or "unknown")
    if verdict == quota.VERDICT_OK:
        # The quota is healthy again: drop the counter so a later dip starts
        # from a full budget instead of inheriting the old burn.
        _clear_budget(session_id)
        return {"decision": "skip"}

    budget = quota.turn_budget(verdict)
    tool_name = str(payload.get("tool_name") or "").strip().lower()
    window = f"{state.reset_at:.0f}"

    # Quota inspection is free: the agent must always be able to check whether
    # the window reopened.
    if tool_name in SHELL_TOOLS:
        segments = _segments(_shell_command_text(payload.get("tool_input")))
        if _is_inspection(segments):
            return {"decision": "inspection", "tool": tool_name}
        if _is_park(segments, quota.park_seconds(state)):
            # Parking is the alternative to working, not work itself, so it
            # does not spend the handoff budget.
            _emit(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "additionalContext": quota.low_quota_context(
                            state, budget=budget
                        ),
                    }
                }
            )
            return {"decision": "park", "tool": tool_name}

    if tool_name not in SHELL_TOOLS and tool_name not in POLL_TOOLS:
        # File tools stay available: the agent must always be able to write
        # its handoff, and the handoff is the point of stopping early.
        if verdict == quota.VERDICT_EXHAUSTED:
            # The window is empty: the agent cannot work at all, so this is
            # the point where waiting for the reset becomes the right move.
            _mark_warned(session_id)
        _emit(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": quota.low_quota_context(state, budget=budget),
                }
            }
        )
        return {"decision": "context", "tool": tool_name}

    used = _spend_call(session_id, budget, window, state)
    if used > budget:
        # A refusal is the one unambiguous "you are parked on the quota"
        # signal, so this is what the Stop hook waits on.
        _mark_warned(session_id)
        _emit(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": quota.budget_spent_context(
                        state, used, budget
                    ),
                }
            }
        )
        return

    if verdict == quota.VERDICT_EXHAUSTED:
        reason = quota.exhausted_quota_context(state)
    else:
        reason = quota.low_quota_context(state, used=used, budget=budget)
    _emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": reason,
            }
        }
    )
    return {"decision": "allow", "tool": tool_name, "used": used}


def handle_pre_compact(state: quota.QuotaState, session_id: str = "unknown") -> None:
    verdict = state.verdict()
    if verdict == quota.VERDICT_OK:
        return
    budget = quota.turn_budget(verdict)
    _emit({"systemMessage": quota.low_quota_context(state, budget=budget)})


def main() -> int:
    parser = argparse.ArgumentParser(description="Vibegame token-plan quota guard")
    parser.add_argument("--source-app", default=None)
    parser.add_argument("--check", action="store_true", help="print the quota state")
    args, _ = parser.parse_known_args()

    if args.check:
        state = quota.read_quota(force=True)
        print(json.dumps(_state_payload(state), ensure_ascii=False, indent=2))
        return 0

    payload = _read_payload()
    if os.environ.get("VIBEGAME_QUOTA_DEBUG_PAYLOAD"):
        try:
            dbg = _repo_root() / ".vibegame" / "logs" / "quota_guard_payload.json"
            dbg.parent.mkdir(parents=True, exist_ok=True)
            dbg.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
    event = str(payload.get("hook_event_name") or payload.get("event_type") or "")
    model = str(payload.get("model") or "")
    if not quota.is_token_plan_model(model):
        return 0

    state = quota.read_quota()
    verdict = state.verdict()
    record = {
        "event": event,
        "model": model,
        "agent_id": payload.get("agent_id"),
        **_state_payload(state),
    }

    if event == "SessionStart":
        handle_session_start(state, str(payload.get("session_id") or "unknown"))
    elif event == "PreToolUse":
        record.update(handle_pre_tool_use(state, payload))
    elif event == "PreCompact":
        handle_pre_compact(state, str(payload.get("session_id") or "unknown"))

    if verdict != quota.VERDICT_OK:
        _append_log(record)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:  # never break the agent because of the guard
        _log(f"fail-open: {type(exc).__name__}: {exc}")
        raise SystemExit(0)
