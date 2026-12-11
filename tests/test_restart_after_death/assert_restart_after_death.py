"""Every restart path must hand back a player that can move.

A run that ends in death leaves the animator in its terminal "dead" state,
and the death / hurt / dash triggers can still be unconsumed: the settlement
screen pauses the world, so the frame that would have consumed them never
ran. Both leak into the next run, which then starts out dead and frozen.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check, fail  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
rt = Runtime(os.environ["PORT"])


def dump(name, value):
    with open(os.path.join(EVIDENCE, name), "w") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
    return value


def kill_player():
    """Kill the player and settle the run."""
    rt.eval(
        "const p = sceneTree.nodes.get('player');"
        "p.takeDamage(9999, 1, 0, 'debug');"
        "return 'ok';"
    )
    rt.continue_frames(8)
    return rt.state()


def can_move(label):
    """Hold move_right for 30 frames and measure the displacement."""
    before = rt.player()
    rt.hold("move_right")
    rt.continue_frames(30)
    rt.release("move_right")
    after = rt.player()
    dx = after["x"] - before["x"]
    check(dx > 20, f"{label}: the player moves again (dx={dx:.1f})")
    check(after["state"] == "MOVE", f"{label}: the player is in the MOVE state ({after['state']})")
    return dx


print("== a defeat leaves the settlement ==")
rt.reset()
rt.press("title", "startRun")
rt.continue_frames(6)
state = kill_player()
check(state["run"]["result"] == "defeat", f"the run is a defeat ({state['run']['result']})")
check(state["sceneState"] == "result", f"the settlement is up ({state['sceneState']})")
dump("defeat.json", state)

print("== 再来一局 after a defeat hands back a living player ==")
rt.press("result", "restartRun")
rt.continue_frames(6)
state = rt.state()
check(state["sceneState"] == "combat", f"the run restarted ({state['sceneState']})")
check(state["player"]["hp"] == state["player"]["maxHp"], f"the player is whole ({state['player']['hp']})")
check(state["player"]["state"] != "DEAD", f"the player is not dead ({state['player']['state']})")
animator = rt.eval('return sceneTree.nodes.get("player").animator.getState();')
check(animator != "dead", f"the animator left the dead state ({animator})")
dump("after_restart.json", state)
can_move("after a defeat")

print("== the pending triggers of the dead run do not leak ==")
params = rt.eval('return sceneTree.nodes.get("player").animator.parameters;')
check(not params.get("dead"), f"the death trigger is cleared ({params})")
check(not params.get("hurt"), f"the hurt trigger is cleared ({params})")

print("== a second death and restart still works ==")
kill_player()
rt.press("result", "restartRun")
rt.continue_frames(6)
can_move("after a second defeat")

print("== 返回标题 then a new run still moves ==")
kill_player()
rt.press("result", "backToTitle")
rt.continue_frames(6)
state = rt.state()
check(state["sceneState"] == "title", f"the title is up ({state['sceneState']})")
rt.press("title", "startRun")
rt.continue_frames(6)
can_move("after a new run from the title")

print("== 撤退并结算 then 再来一局 still moves ==")
rt.eval('sceneTree.nodes.get("overlay")._handleAction("pause", "retreatResult"); return "ok";')
rt.continue_frames(6)
state = rt.state()
check(state["run"]["result"] == "retreat", f"the run is a retreat ({state['run']['result']})")
rt.press("result", "restartRun")
rt.continue_frames(6)
can_move("after a retreat")

print("== the pause menu restart still moves ==")
rt.eval('sceneTree.nodes.get("game_manager").pauseRun(); return "ok";')
rt.continue_frames(4)
state = rt.state()
check(state["sceneState"] == "paused", f"the run is paused ({state['sceneState']})")
rt.press("pause", "restartRun")
rt.continue_frames(6)
state = rt.state()
check(state["sceneState"] == "combat", f"the run restarted ({state['sceneState']})")
can_move("after a pause menu restart")

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("RESTART_AFTER_DEATH_OK")
