"""Task 010 section 2: the damage direction indicator (prd.md 2.1 - 2.3).

The acceptance points of prd.md 2.3:

  * a hit puts a direction indicator on the player, and the direction matches
    the source (a hit from the left points left, a hit from the right points
    right),
  * the indicator is gone within 0.8 seconds,
  * a hit during the invulnerability window triggers nothing.

The state comes from the Runtime State Contract of plan.md section 5, the node
`damage_indicator`:

  * `visible`  - is the indicator on screen,
  * `dirX` / `dirY` - the unit vector that points at the source (0/0 when
    there is no direction),
  * `angle` - the same direction in radians (0 = +x, counterclockwise
    positive), `null` when there is no direction,
  * `remaining` - the seconds the indicator still has left (<= 0.7),
  * `hitCount` - how many times the indicator was triggered this run,
  * `flashOnly` - true when the hit had no direction (only a flash).

The angle convention of the y axis is a rendering detail (the screen y axis
points down, the contract counts counterclockwise), so the angle is checked
against the `dirX` / `dirY` pair instead of against a hard coded number.

The "the arrow is readable at a glance" part of prd.md 2.2 is a visual claim:
this file writes `damage_indicator.png` for the reviewer.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check, close_to  # noqa: E402
from feedbackkit import INDICATOR_NODE, Suite, js  # noqa: E402

suite = Suite(EVIDENCE)

MAX_LIFETIME = 0.8      # prd.md 2.2: the indicator lives at most 0.8s
CONTROL = 0.7           # plan.md 1.2: the implementation uses 0.7s


def hit(dx, dy, amount=10, source="测试"):
    """One settled hit on the player, without the invulnerability window.

    The vector is the one of prd.md 2.2: it points from the source to the
    player, so the indicator has to point back at the source.
    """
    return suite.rt.eval(
        "const p = sceneTree.nodes.get('player');"
        "p.debugSetInvuln(0);"
        "const ok = p.takeDamage(%f, %f, %f, %s);"
        "return {ok: ok, hp: p.hp, source: p.lastDamageSource};"
        % (float(amount), float(dx), float(dy), js(source))
    )


def indicator_nodes():
    """Every indicator node in the scene (Edge 4: no stacked instances)."""
    return suite.rt.eval(
        "return (sceneTree.findByTag('damage_indicator') || []).length;"
    )


def angle_matches(state):
    """Does `angle` describe the direction of `dirX` / `dirY`?

    The contract counts the angle counterclockwise, the screen counts the y
    axis downwards. Both readings describe the same direction, so both are
    accepted; a direction that does not match at all is a failure.
    """
    angle = state.get("angle")
    if angle is None or not isinstance(angle, (int, float)):
        return False
    dir_x = float(state.get("dirX") or 0.0)
    dir_y = float(state.get("dirY") or 0.0)
    if math.hypot(dir_x, dir_y) < 0.01:
        return False
    counterclockwise = math.atan2(-dir_y, dir_x)
    clockwise = math.atan2(dir_y, dir_x)
    return (abs(_wrap(angle - counterclockwise)) < 0.05
            or abs(_wrap(angle - clockwise)) < 0.05)


def _wrap(value):
    """Bring an angle into (-pi, pi]."""
    while value > math.pi:
        value -= 2 * math.pi
    while value <= -math.pi:
        value += 2 * math.pi
    return value


print("== the indicator node publishes the contract ==")
suite.reset()
suite.start_combat()
suite.quiet_field()
state = suite.indicator()
check(state is not None,
      f"the node {INDICATOR_NODE} is in the runtime state ({state})")
if state is None:
    raise SystemExit(1)
for field in ("visible", "dirX", "dirY", "angle", "remaining", "hitCount", "flashOnly"):
    check(field in state, f"the indicator publishes {field} ({state})")
check(state["visible"] is False, f"no indicator before a hit ({state})")
check(state["hitCount"] == 0, f"no hit was counted yet ({state})")

print("== a hit from the right points back at the source (the left) ==")
# The vector of prd.md 2.2 points from the source to the player: (1, 0)
# means that the source sits on the -x side of the player.
result = hit(1, 0)
check(result["ok"] is True, f"the damage landed ({result})")
state = suite.indicator()
check(state["visible"] is True, f"the indicator is on screen ({state})")
check(state["hitCount"] == 1, f"the hit was counted ({state})")
close_to(state["dirX"], -1.0, 0.05, "the indicator points at the source (-x)")
close_to(state["dirY"], 0.0, 0.05, "the indicator has no y component")
check(state["angle"] is not None, f"the indicator has an angle ({state})")
close_to(abs(_wrap(state["angle"])), math.pi, 0.05,
         "the angle points to the left (0 = +x)")
check(angle_matches(state), f"the angle matches the direction vector ({state})")
check(state["remaining"] > 0, f"the indicator is counting down ({state})")
check(state["remaining"] <= MAX_LIFETIME,
      f"the indicator lives at most {MAX_LIFETIME}s ({state['remaining']})")
suite.dump("indicator_hit_right.json", {"state": state, "hit": result})
suite.shot("damage_indicator.png")

print("== a hit from above points back at the source (below) ==")
result = hit(0, -1)
check(result["ok"] is True, f"the damage landed ({result})")
state = suite.indicator()
check(state["visible"] is True, f"the indicator is on screen ({state})")
check(state["hitCount"] == 2, f"the second hit was counted ({state})")
close_to(state["dirX"], 0.0, 0.05, "the indicator has no x component")
check(state["dirY"] > 0.7,
      f"the indicator points at the source below (+y) ({state['dirY']})")
check(angle_matches(state), f"the angle matches the direction vector ({state})")
close_to(abs(_wrap(state["angle"])), math.pi / 2, 0.05,
         "the angle points down (the y axis of the screen)")
suite.dump("indicator_hit_above.json", {"state": state, "hit": result})

print("== the indicator is gone within 0.8s ==")
# 60 game loop frames are more than the 0.8s the prd.md allows.
suite.rt.continue_frames(60)
state = suite.indicator()
check(state["visible"] is False, f"the indicator faded out ({state})")
check(state["remaining"] <= 0, f"no time is left on the clock ({state})")
suite.dump("indicator_expired.json", state)

print("== a second hit refreshes the indicator, it does not stack (Edge 4) ==")
before = suite.indicator()
check(before["hitCount"] == 2, f"the run counted two hits ({before})")
hit(1, 0)
after = suite.indicator()
check(after["hitCount"] == 3, f"the third hit was counted ({after})")
check(after["visible"] is True, f"the indicator is on screen again ({after})")
check(indicator_nodes() == 1,
      f"there is exactly one indicator node ({indicator_nodes()})")

print("== a hit in the invulnerability window triggers nothing (Edge 5) ==")
before = suite.indicator()
result = suite.rt.eval(
    "const p = sceneTree.nodes.get('player');"
    "p.debugSetInvuln(5);"
    "const ok = p.takeDamage(10, 1, 0, '无敌帧');"
    "return {ok: ok, hp: p.hp};"
)
check(result["ok"] is False, f"the damage was refused ({result})")
after = suite.indicator()
check(after["hitCount"] == before["hitCount"],
      f"the invulnerable hit was not counted ({before['hitCount']} -> {after['hitCount']})")
# Lead R2: the refused hit must not refresh the indicator either.  The
# indicator of the previous hit may still be on screen (it lives 0.7s, the
# invulnerability window 0.8s), so "no indicator at all" is not the right
# expectation - "the indicator was not reset" is.
check(after["remaining"] <= before["remaining"],
      f"the refused hit did not refresh the indicator ({before} -> {after})")
check(after["visible"] == before["visible"],
      f"the refused hit did not change the indicator ({before} -> {after})")
suite.dump("indicator_invulnerable.json", {"before": before, "after": after})

print("== a hit without a direction only flashes (Edge 3) ==")
result = hit(0, 0)
check(result["ok"] is True, f"the damage landed ({result})")
state = suite.indicator()
check(state["flashOnly"] is True, f"the indicator only flashes ({state})")
check(state["angle"] is None, f"there is no direction ({state})")
close_to(state["dirX"], 0.0, 0.001, "no x component")
close_to(state["dirY"], 0.0, 0.001, "no y component")
suite.dump("indicator_flash_only.json", state)


def enemy_hit_from(offset_x):
    """Let a monster hit the player from the given side.

    The monster is placed close enough that the contact damage lands within
    a couple of frames; the real frames are needed because the monster has to
    walk the last few pixels (the logic tick does not move the physics).
    """
    suite.reset()
    suite.start_combat()
    suite.quiet_field()
    suite.lock_all_skills()
    player = suite.player()
    suite.spawn("dust_wisp", player["x"] + offset_x, player["y"])
    suite.rt.continue_frames(8)
    state = suite.indicator()
    return suite.player(), state


print("== a real monster from the left points left ==")
player, state = enemy_hit_from(-20)
check(state is not None, f"the indicator is in the runtime state ({state})")
check(state["visible"] is True, f"the indicator is on screen ({state})")
check(state["hitCount"] >= 1, f"the hit was counted ({state})")
check(state["dirX"] < -0.7,
      f"the indicator points at the monster on the left ({state})")
suite.dump("indicator_enemy_left.json", {"player": player, "state": state})

print("== a real monster from the right points right ==")
player, state = enemy_hit_from(20)
check(state is not None, f"the indicator is in the runtime state ({state})")
check(state["visible"] is True, f"the indicator is on screen ({state})")
check(state["hitCount"] >= 1, f"the hit was counted ({state})")
check(state["dirX"] > 0.7,
      f"the indicator points at the monster on the right ({state})")
suite.dump("indicator_enemy_right.json", {"player": player, "state": state})

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("DAMAGE_INDICATOR_OK")
