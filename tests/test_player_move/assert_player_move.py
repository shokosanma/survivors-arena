"""V1-V10, V24: player movement, dash, damage, death and arena bounds."""
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check, close_to, fail  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
rt = Runtime(os.environ["PORT"])


def dump(name, value):
    with open(os.path.join(EVIDENCE, name), "w") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
    return value


def start_run():
    rt.reset()
    button = rt.menu_button("title", "startRun")
    check(button is not None, "the title menu has a startRun button")
    rt.press("title", "startRun")
    state = rt.eval('return sceneTree.nodes.get("game_manager").getSceneState()')
    check(state == "combat", f"the run entered combat ({state})")


def teleport(x, y):
    rt.eval(
        'const p = sceneTree.nodes.get("player");'
        f'p.getPhysicsObject().setPosition({x}, {y});'
        'p.getPhysicsObject().setVelocity(0, 0);'
        'return true'
    )


print("== V1 straight-line speed ==")
start_run()
spawn = dump("spawn.json", rt.player())
check(spawn["state"] in ("IDLE", "MOVE"), f"player spawned in state {spawn['state']}")

rt.hold("move_right")
rt.continue_frames(60)
after_right = dump("move_right.json", rt.player())
rt.release("move_right")
dx = after_right["x"] - spawn["x"]
check(dx > 0, f"x increased while holding move_right ({dx:.1f})")
close_to(dx, 150, 18, "60 frames of move_right displacement")

print("== V2 diagonal speed is normalised ==")
before_diag = rt.player()
rt.hold("move_right")
rt.hold("move_down")
rt.continue_frames(60)
diag = dump("diagonal.json", rt.player())
rt.release("move_right")
rt.release("move_down")
ddx = diag["x"] - before_diag["x"]
ddy = diag["y"] - before_diag["y"]
check(abs(ddx - ddy) < 6, f"diagonal dx/dy are equal ({ddx:.1f} vs {ddy:.1f})")
close_to(ddx, 150 / (2 ** 0.5), 16, "diagonal dx")

print("== V3/V4/V5 dash ==")
# A clear stretch of the arena: the plaza pillars ring the spawn point and
# would shorten the dash.
teleport(700, 1100)
rt.continue_frames(2)
rt.hold("move_up")
rt.continue_frames(2)
dash_start = rt.player()
rt.tap("dash")
rt.release("move_up")
rt.continue_frames(2)
during = dump("dash.json", rt.player())
check(during["isDashing"], "player is dashing right after the dash action")
check(during["invulnerable"], "player is invulnerable during the dash")
rt.continue_frames(14)
post = dump("dash_end.json", rt.player())
dash_dist = math.hypot(post["x"] - dash_start["x"], post["y"] - dash_start["y"])
close_to(dash_dist, 240, 30, "dash displacement")
check(post["dashCooldownRemaining"] > 1.5, f"dash cooldown is running ({post['dashCooldownRemaining']:.2f}s)")

rt.continue_frames(140)
cooled = dump("dash_cooldown.json", rt.player())
check(cooled["dashCooldownRemaining"] <= 0.01, "dash cooldown expired after ~2.2s")

print("== V6 arena bounds ==")
teleport(200, 900)
rt.continue_frames(2)
rt.hold("move_left")
rt.continue_frames(180)
left = dump("boundary.json", rt.player())
rt.release("move_left")
check(96 <= left["x"] <= 104, f"player is clamped by the west wall at x={left['x']:.1f}")
check(left["x"] < 200, "the player actually moved west")

print("== V7 obstacles block the player ==")
# The central altar covers the cells (29..31, 17..19) -> world y 680..800.
teleport(1200, 900)
rt.continue_frames(2)
rt.hold("move_up")
rt.continue_frames(90)
blocked = dump("obstacle.json", rt.player())
rt.release("move_up")
check(blocked["y"] > 800, f"the player stops outside the altar (y={blocked['y']:.1f})")
close_to(blocked["y"], 816, 6, "the player rests against the altar edge")

print("== V8 hollow slows the player down ==")
teleport(1200, 900)
rt.continue_frames(2)
rt.hold("move_down")
rt.continue_frames(20)
outside = dump("outside_hollow.json", rt.player())
rt.release("move_down")
check(not outside["inHollow"], "player is outside the hollow band")
outside_dy = outside["y"] - 900

teleport(1200, 1670)
rt.continue_frames(2)
in_hollow = dump("hollow.json", rt.player())
check(in_hollow["inHollow"], "player is inside the hollow band")
close_to(in_hollow["moveSpeed"], 90, 0.5, "move speed inside the hollow")
rt.hold("move_down")
rt.continue_frames(20)
hollow_after = dump("hollow_move.json", rt.player())
rt.release("move_down")
hollow_dy = hollow_after["y"] - in_hollow["y"]
check(hollow_dy < outside_dy * 0.8, f"hollow travel is slower ({hollow_dy:.1f} vs {outside_dy:.1f})")

print("== V24 touch joystick ==")
teleport(700, 1100)
rt.continue_frames(2)
before = rt.player()
rt.touch_pointer(1, "pointerdown", 200, 300)
rt.touch_pointer(1, "pointermove", 260, 300)
stick = rt.state()["touch"]
check(stick["active"], "the joystick is active after the touch")
check(stick["vector"]["x"] > 0.9 and abs(stick["vector"]["y"]) < 0.1,
      f"the stick points right ({stick['vector']})")
rt.continue_frames(30)
after = rt.player()
check(after["x"] > before["x"] + 40, f"the player moved right ({after['x'] - before['x']:.1f}px)")

# A second finger must not steal the joystick.
rt.touch_pointer(2, "pointerdown", 600, 120)
rt.touch_pointer(2, "pointermove", 700, 120)
stick = rt.state()["touch"]
check(stick["pointerId"] == 1, f"only the first touch owns the stick ({stick['pointerId']})")
close_to(stick["origin"]["x"], 200, 0.01, "the stick origin is unchanged")

rt.touch_pointer(1, "pointerup", 260, 300)
stick = rt.state()["touch"]
check(not stick["active"], "the stick released")
rt.continue_frames(20)
stopped = rt.player()
rt.continue_frames(20)
still = rt.player()
close_to(still["x"], stopped["x"], 0.5, "the player stopped once the stick was released")

print("== V9 damage and invulnerability ==")
# The combat loop (003) puts enemies on the field, and a contact hit re-arms
# the player's invulnerability window. V9 checks the damage rules in isolation,
# so the field is cleared first.
rt.eval('sceneTree.nodes.get("wave_director").stop(); return "ok";')
rt.continue_frames(2)
check(rt.eval('return sceneTree.findByTag("enemy").length;') == 0,
      "the field is empty before the damage checks")
teleport(1200, 900)
rt.continue_frames(2)
hp_before = rt.player()["hp"]
rt.eval('const p = sceneTree.nodes.get("player"); return p.takeDamage(10, 1, 0)')
hurt = dump("hurt.json", rt.player())
check(hurt["hp"] == hp_before - 10, f"hp dropped by 10 ({hp_before} -> {hurt['hp']})")
check(hurt["invulnerable"], "player is invulnerable right after the hit")
rt.eval('const p = sceneTree.nodes.get("player"); return p.takeDamage(10, 1, 0)')
blocked = dump("hurt_blocked.json", rt.player())
check(blocked["hp"] == hurt["hp"], "a second hit inside the invulnerability window is ignored")
rt.continue_frames(60)
after_iframe = dump("hurt_after.json", rt.player())
check(not after_iframe["invulnerable"], "invulnerability ends after 0.8s")

print("== V10 death settles the run ==")
rt.eval('const p = sceneTree.nodes.get("player"); return p.takeDamage(999, 0, 1)')
rt.continue_frames(4)
dead = dump("death.json", {"player": rt.player(), "state": rt.state()})
check(dead["player"]["hp"] == 0, "hp reached zero")
check(dead["player"]["state"] == "DEAD", f"player state is DEAD ({dead['player']['state']})")
check(dead["state"]["sceneState"] == "result", f"scene settled into result ({dead['state']['sceneState']})")

rt.screenshot(os.path.join(EVIDENCE, "result.png"))
print("PLAYER_MOVE_OK")
