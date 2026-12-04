#!/usr/bin/env python3
"""Unit tests for the token-plan quota guard.

Run with: python3 -m unittest discover -s .vibegame/team -p 'test_*.py'
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hooks import quota_guard  # noqa: E402
from team import quota  # noqa: E402


def make_state(interval: float, weekly: float = 50.0, reset_at: float = 1000.0) -> quota.QuotaState:
    return quota.QuotaState(
        interval_percent=interval,
        weekly_percent=weekly,
        reset_at=reset_at,
        remains_seconds=600.0,
        fetched_at=0.0,
        source=quota.SOURCE_LIVE,
    )


def run_hook(state: quota.QuotaState, payload: dict) -> dict | None:
    """Run the PreToolUse handler and return the parsed hook output."""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        quota_guard.handle_pre_tool_use(state, payload)
    text = buffer.getvalue().strip()
    return json.loads(text) if text else None


def shell_payload(command: str, session: str = "s1", tool: str = "exec_command") -> dict:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": {"command": command},
        "session_id": session,
    }


class VerdictTierTest(unittest.TestCase):
    def test_tiers_shrink_with_the_window(self) -> None:
        self.assertEqual(make_state(100).verdict(), quota.VERDICT_OK)
        self.assertEqual(make_state(20).verdict(), quota.VERDICT_LOW)
        self.assertEqual(make_state(19).verdict(), quota.VERDICT_LOW)
        self.assertEqual(make_state(5).verdict(), quota.VERDICT_CRITICAL)
        self.assertEqual(make_state(4).verdict(), quota.VERDICT_CRITICAL)
        self.assertEqual(make_state(0).verdict(), quota.VERDICT_EXHAUSTED)

    def test_unknown_quota_fails_open(self) -> None:
        unknown = quota.QuotaState()
        self.assertEqual(unknown.verdict(), quota.VERDICT_OK)

    def test_budget_shrinks_with_the_verdict(self) -> None:
        self.assertGreater(
            quota.turn_budget(quota.VERDICT_LOW),
            quota.turn_budget(quota.VERDICT_CRITICAL),
        )
        self.assertEqual(quota.turn_budget(quota.VERDICT_EXHAUSTED), 0)


class CommandAnalysisTest(unittest.TestCase):
    def test_splits_on_shell_separators(self) -> None:
        segments = quota_guard._segments("sleep 5; ls -la && echo done | cat")
        self.assertEqual(segments, ["sleep 5", "ls -la", "echo done", "cat"])

    def test_recognises_quota_inspection(self) -> None:
        self.assertTrue(
            quota_guard._is_inspection(quota_guard._segments("mmx quota show --output json"))
        )
        self.assertTrue(
            quota_guard._is_inspection(
                quota_guard._segments("python3 .vibegame/team/quota.py")
            )
        )
        self.assertFalse(
            quota_guard._is_inspection(
                quota_guard._segments("python3 .vibegame/team/quota.py; ls")
            )
        )

    def test_reads_sleep_durations(self) -> None:
        self.assertEqual(quota_guard._sleep_seconds("sleep 30"), 30)
        self.assertEqual(quota_guard._sleep_seconds("sleep 5m"), 300)
        self.assertEqual(quota_guard._sleep_seconds("sleep 1.5h"), 5400)
        self.assertIsNone(quota_guard._sleep_seconds("ls -la"))

    def test_park_must_wait_out_the_window(self) -> None:
        self.assertTrue(quota_guard._is_park(quota_guard._segments("sleep 7000"), 6000))
        self.assertFalse(quota_guard._is_park(quota_guard._segments("sleep 295"), 6000))
        self.assertFalse(
            quota_guard._is_park(quota_guard._segments("sleep 7000; ls"), 6000)
        )


class BudgetTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._patch = mock.patch.object(
            quota_guard,
            "_state_file",
            lambda: Path(self._tmp.name) / "state.json",
        )
        self._patch.start()

    def tearDown(self) -> None:
        self._patch.stop()
        self._tmp.cleanup()

    def test_budget_is_enforced_for_shell_calls(self) -> None:
        state = make_state(12)
        budget = quota.turn_budget(state.verdict())
        for index in range(budget):
            output = run_hook(state, shell_payload(f"echo call-{index}"))
            self.assertNotIn("permissionDecision", output or {})
        output = run_hook(state, shell_payload("echo one-too-many"))
        specific = (output or {}).get("hookSpecificOutput", {})
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertIn("budget", specific.get("permissionDecisionReason", ""))

    def test_budget_is_per_session(self) -> None:
        state = make_state(12)
        budget = quota.turn_budget(state.verdict())
        for index in range(budget):
            run_hook(state, shell_payload("echo x", session="s1"))
        output = run_hook(state, shell_payload("echo x", session="s2"))
        specific = (output or {}).get("hookSpecificOutput", {})
        self.assertNotEqual(specific.get("permissionDecision"), "deny")

    def test_quota_inspection_is_always_allowed(self) -> None:
        state = make_state(12)
        budget = quota.turn_budget(state.verdict())
        for index in range(budget + 3):
            output = run_hook(state, shell_payload("python3 .vibegame/team/quota.py"))
            self.assertIsNone(output)

    def test_park_is_allowed_even_at_the_budget_limit(self) -> None:
        state = make_state(2)
        park = quota.park_seconds(state)
        output = run_hook(state, shell_payload(f"sleep {park}"))
        specific = (output or {}).get("hookSpecificOutput", {})
        self.assertNotEqual(specific.get("permissionDecision"), "deny")

    def test_file_tools_stay_available(self) -> None:
        state = make_state(2)
        for index in range(6):
            output = run_hook(state, shell_payload("data", session="s3", tool="apply_patch"))
            specific = (output or {}).get("hookSpecificOutput", {})
            self.assertNotEqual(specific.get("permissionDecision"), "deny")

    def test_exhausted_window_denies_shell(self) -> None:
        state = make_state(0)
        output = run_hook(state, shell_payload("echo nope"))
        specific = (output or {}).get("hookSpecificOutput", {})
        self.assertEqual(specific.get("permissionDecision"), "deny")

    def test_poll_tool_counts_against_the_budget(self) -> None:
        state = make_state(12)
        budget = quota.turn_budget(state.verdict())
        for index in range(budget):
            run_hook(state, shell_payload("", session="s4", tool="write_stdin"))
        output = run_hook(state, shell_payload("", session="s4", tool="write_stdin"))
        specific = (output or {}).get("hookSpecificOutput", {})
        self.assertEqual(specific.get("permissionDecision"), "deny")

    def test_quota_recovery_restores_the_budget(self) -> None:
        """A transient low reading must not burn the rest of the window.

        Regression: the counter used to reset only when the window rolled
        over, so the calls spent under a 12% reading kept the agent locked
        out for the whole window even after the quota climbed back.
        """
        low = make_state(12)
        budget = quota.turn_budget(low.verdict())
        for index in range(budget):
            run_hook(low, shell_payload(f"echo low-{index}"))

        run_hook(make_state(89), shell_payload("echo recovered"))

        again = make_state(15)
        for index in range(budget):
            output = run_hook(again, shell_payload(f"echo again-{index}"))
            self.assertNotIn("permissionDecision", output or {})
        output = run_hook(again, shell_payload("echo one-too-many"))
        specific = (output or {}).get("hookSpecificOutput", {})
        self.assertEqual(specific.get("permissionDecision"), "deny")

    def test_weekly_recovery_restores_the_budget(self) -> None:
        """The weekly cap is a separate bucket and recovers on its own."""
        low = make_state(90, weekly=5)
        budget = quota.turn_budget(low.verdict())
        for index in range(budget):
            run_hook(low, shell_payload(f"echo low-{index}"))

        run_hook(make_state(90, weekly=50), shell_payload("echo recovered"))

        again = make_state(90, weekly=5)
        output = run_hook(again, shell_payload("echo fresh-budget"))
        self.assertNotIn("permissionDecision", output or {})

    def test_tightening_the_tier_keeps_the_spend(self) -> None:
        """Recovery clears the counter; a stricter tier does not."""
        low = make_state(12)
        for index in range(quota.turn_budget(low.verdict())):
            run_hook(low, shell_payload(f"echo low-{index}"))

        critical = make_state(2)
        output = run_hook(critical, shell_payload("echo one-too-many"))
        specific = (output or {}).get("hookSpecificOutput", {})
        self.assertEqual(specific.get("permissionDecision"), "deny")

    def test_park_does_not_spend_the_budget(self) -> None:
        """Parking is the alternative to working, so it is not charged."""
        state = make_state(12)
        budget = quota.turn_budget(state.verdict())
        park = quota.park_seconds(state)
        for index in range(budget + 2):
            output = run_hook(state, shell_payload(f"sleep {park}"))
            specific = (output or {}).get("hookSpecificOutput", {})
            self.assertNotEqual(specific.get("permissionDecision"), "deny")

        output = run_hook(state, shell_payload("echo still-allowed"))
        specific = (output or {}).get("hookSpecificOutput", {})
        self.assertNotEqual(specific.get("permissionDecision"), "deny")



    def test_only_a_refusal_marks_the_session_as_parked(self) -> None:
        """The Stop hook waits on refusals, not on ordinary warnings.

        A session that is warned but never blocked has work it can still do;
        holding its turn would stall a session that was about to finish.
        """
        state = make_state(12)
        budget = quota.turn_budget(state.verdict())
        for index in range(budget):
            run_hook(state, shell_payload(f"echo ok-{index}", session="s5"))
        self.assertEqual(quota_guard.warned_at("s5"), 0.0)

        output = run_hook(state, shell_payload("echo refused", session="s5"))
        specific = (output or {}).get("hookSpecificOutput", {})
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertGreater(quota_guard.warned_at("s5"), 0.0)

    def test_a_healthy_window_clears_the_parked_marker(self) -> None:
        state = make_state(12)
        budget = quota.turn_budget(state.verdict())
        for index in range(budget):
            run_hook(state, shell_payload(f"echo ok-{index}", session="s6"))
        run_hook(state, shell_payload("echo refused", session="s6"))
        self.assertGreater(quota_guard.warned_at("s6"), 0.0)

        run_hook(make_state(89), shell_payload("echo recovered", session="s6"))
        self.assertEqual(quota_guard.warned_at("s6"), 0.0)


class StopHookQuotaWaitTest(unittest.TestCase):
    """The Stop hook holds the turn open while the window is closed.

    Holding the turn is the only wait that does not spend the quota it is
    waiting for: no model request happens while the hook runs.
    """

    @staticmethod
    def _load_stop_hook():
        import importlib.util

        path = Path(__file__).resolve().parent.parent / "hooks" / "agent-team-stop.py"
        spec = importlib.util.spec_from_file_location("agent_team_stop", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def setUp(self) -> None:
        self.stop = self._load_stop_hook()
        self._tmp = tempfile.TemporaryDirectory()
        self.team_dir = self._tmp.name
        self.state_path = Path(self.team_dir) / "quota_guard_state.json"
        self.state_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "sessions": {
                        "parked": {"window": "1", "used": 4, "warned_at": time.time()}
                    },
                }
            ),
            encoding="utf-8",
        )
        patch = mock.patch.object(
            quota, "guard_state_path", lambda: self.state_path
        )
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    @staticmethod
    def _state(percent: float) -> quota.QuotaState:
        return quota.QuotaState(
            interval_percent=percent,
            weekly_percent=50.0,
            reset_at=time.time() + 3600,
            remains_seconds=3600.0,
            fetched_at=time.time(),
            source=quota.SOURCE_LIVE,
        )

    def test_recently_warned_only_matches_the_warned_session(self) -> None:
        self.assertTrue(self.stop._recently_warned("parked"))
        self.assertFalse(self.stop._recently_warned("other"))
        self.assertFalse(self.stop._recently_warned(""))

    def test_wait_returns_none_when_the_quota_is_healthy(self) -> None:
        with mock.patch.object(quota, "read_quota", lambda force=False: self._state(90)):
            result = self.stop.wait_for_quota_window(self.team_dir, time.time() + 5)
        self.assertIsNone(result)

    def test_wait_recovers_when_the_window_reopens(self) -> None:
        readings = {"count": 0}

        def read(force: bool = False) -> quota.QuotaState:
            readings["count"] += 1
            return self._state(90 if readings["count"] > 1 else 2)

        with mock.patch.object(quota, "read_quota", read):
            with mock.patch.object(self.stop, "QUOTA_WAIT_POLL_SECONDS", 0.05):
                result = self.stop.wait_for_quota_window(self.team_dir, time.time() + 10)
        self.assertIsNotNone(result)
        recovered, message = result
        self.assertTrue(recovered)
        self.assertIn("reopened", message)

    def test_wait_times_out_while_the_window_stays_closed(self) -> None:
        with mock.patch.object(quota, "read_quota", lambda force=False: self._state(2)):
            with mock.patch.object(self.stop, "QUOTA_WAIT_POLL_SECONDS", 0.05):
                result = self.stop.wait_for_quota_window(self.team_dir, time.time() + 0.3)
        self.assertIsNotNone(result)
        recovered, message = result
        self.assertFalse(recovered)
        self.assertIn("Still waiting", message)



if __name__ == "__main__":
    unittest.main()
