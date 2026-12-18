"""PRD 1.1-1.3 + Edge 1-5: the virtual joystick contract.

The stick is the finger itself: the origin is the point that went down, the
direction dies inside the dead zone, the drag is clamped to the 60px radius,
the stick stops the moment the finger lifts, and a second finger never
steals the origin.

Runtime state used (plan.md 3):
  touch_debug.active / pointer_id / origin / current / vector / magnitude /
  max_radius / base   (all "already there")
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import check, close_to, fail  # noqa: E402
from mobilekit import Suite  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
suite = Suite(EVIDENCE)
rt = suite.rt

suite.reset()

print("== the stick stays asleep outside combat (Edge 5) ==")
rt.touch_pointer(1, "pointerdown", 200, 300)
rt.continue_frames(2)
stick = suite.touch()
check(stick["touchDebug"]["active"] is False,
      "the stick does not wake up on the title screen")
rt.touch_pointer(1, "pointerup", 200, 300)
rt.continue_frames(1)

print("== the origin is the finger (1.3) ==")
suite.start_combat()
rt.touch_pointer(1, "pointerdown", 200, 300)
rt.continue_frames(2)
stick = suite.dump("joystick_origin.json", suite.touch())
check(stick["touchDebug"]["active"] is True, "the stick is active while the finger is down")
check(stick["touchDebug"]["pointerId"] == 1,
      "the stick owns the first pointer (%s)" % stick["touchDebug"]["pointerId"])
close_to(stick["touchDebug"]["origin"]["x"], 200, 1.0, "the origin x is the touch point")
close_to(stick["touchDebug"]["origin"]["y"], 300, 1.0, "the origin y is the touch point")

print("== 200px of drag is clamped to the 60px radius (1.2) ==")
rt.touch_pointer(1, "pointermove", 400, 300)
rt.continue_frames(1)
stick = suite.touch()
check(stick["touchDebug"]["maxRadius"] == 60,
      "the maximum radius is 60 (%s)" % stick["touchDebug"]["maxRadius"])
close_to(stick["touchDebug"]["magnitude"], 60, 0.01, "the drag is clamped to 60px")
close_to(stick["touchDebug"]["vector"]["x"], 1.0, 0.001, "the direction is still the unit vector")
close_to(stick["touchDebug"]["vector"]["y"], 0.0, 0.001, "the direction has no vertical part")
close_to(stick["touchDebug"]["current"]["x"], 400, 1.0, "the current point follows the finger")

print("== inside the dead zone the direction is zero (1.2) ==")
rt.touch_pointer(1, "pointermove", 205, 300)
rt.continue_frames(1)
stick = suite.touch()
check(stick["touchDebug"]["vector"]["x"] == 0 and stick["touchDebug"]["vector"]["y"] == 0,
      "a 5px drag stays inside the dead zone (%s)" % stick["touchDebug"]["vector"])
check(stick["touchDebug"]["magnitude"] == 0,
      "the magnitude is zero inside the dead zone (%s)" % stick["touchDebug"]["magnitude"])

print("== the stick stops the moment the finger lifts (1.2) ==")
rt.touch_pointer(1, "pointerup", 205, 300)
rt.continue_frames(2)
stick = suite.dump("joystick_released.json", suite.touch())
check(stick["touchDebug"]["active"] is False, "the stick is inactive after the lift")
check(stick["touchDebug"]["vector"]["x"] == 0 and stick["touchDebug"]["vector"]["y"] == 0,
      "the direction is zero after the lift")
check(stick["touchDebug"]["magnitude"] == 0, "the magnitude is zero after the lift")
base_class = rt.eval("return document.getElementById('touch-joystick-base').className;")
check("active" not in base_class.split(),
      "the joystick base is back to its inactive look (%s)" % base_class)

print("== a tap does not move the player (Edge 1) ==")
before = rt.player()
rt.touch_pointer(2, "pointerdown", 200, 300)
rt.touch_pointer(2, "pointerup", 200, 300)
rt.continue_frames(12)
after = rt.player()
close_to(after["x"], before["x"], 0.01, "a tap does not move the player")
check(rt.state()["touch"]["active"] is False, "the tap leaves no active stick behind")

print("== a second finger never steals the origin (Edge 2) ==")
rt.touch_pointer(3, "pointerdown", 200, 300)
rt.continue_frames(1)
rt.touch_pointer(4, "pointerdown", 360, 420)
rt.continue_frames(1)
stick = suite.touch()
check(stick["touchDebug"]["pointerId"] == 3,
      "the stick still belongs to the first finger (%s)" % stick["touchDebug"]["pointerId"])
close_to(stick["touchDebug"]["origin"]["x"], 200, 0.01, "the origin x is unchanged")
close_to(stick["touchDebug"]["origin"]["y"], 300, 0.01, "the origin y is unchanged")
rt.touch_pointer(4, "pointermove", 420, 460)
rt.continue_frames(1)
stick = suite.touch()
close_to(stick["touchDebug"]["origin"]["x"], 200, 0.01, "the second finger does not move the origin")
close_to(stick["touchDebug"]["current"]["x"], 200, 0.01,
         "the second finger does not move the current point")

print("== the direction follows a reverse drag (Edge 3) ==")
rt.touch_pointer(3, "pointermove", 100, 300)
rt.continue_frames(1)
stick = suite.touch()
close_to(stick["touchDebug"]["vector"]["x"], -1.0, 0.001, "the direction turned around")
close_to(stick["touchDebug"]["magnitude"], 60, 0.01, "the 100px drag is clamped at 60px")

print("== the stick follows the finger out of the zone (Edge 4) ==")
rt.touch_pointer(3, "pointermove", 700, 300)
rt.continue_frames(1)
stick = suite.touch()
close_to(stick["touchDebug"]["magnitude"], 60, 0.01, "the radius is still clamped at 60px")
close_to(stick["touchDebug"]["vector"]["x"], 1.0, 0.001, "the direction still follows the finger")
rt.touch_pointer(3, "pointerup", 700, 300)
rt.continue_frames(2)

print("== the base sits a quarter of the screen below the player (1.3) ==")
# Let the camera settle first: it follows the player with a lerp, so the
# projected base position only stops moving when the camera has arrived.
suite.wait(1.5)
base = suite.touch()["touchDebug"]["base"]
geo = suite.dump("joystick_geometry.json", rt.eval("""
const cam = sceneTree.nodes.get('game_manager').scene.cameras.main;
const p = sceneTree.nodes.get('player').getPhysicsObject();
return {worldViewX: cam.worldView.x, worldViewY: cam.worldView.y,
        zoom: cam.zoom, playerX: p.x, playerY: p.y,
        logicalWidth: Number(sceneTree.nodes.get('game_manager').scene.game.config.width) || 960,
        logicalHeight: Number(sceneTree.nodes.get('game_manager').scene.game.config.height) || 540};
"""))
screen_x = (geo["playerX"] - geo["worldViewX"]) * geo["zoom"]
screen_y = (geo["playerY"] - geo["worldViewY"]) * geo["zoom"]
raw_x = screen_x
raw_y = screen_y + geo["logicalHeight"] * 0.25
# D5: the base is clamped into the safe box (zero insets -> 60px from the edge).
lo_x, hi_x = 60.0, geo["logicalWidth"] - 60.0
lo_y, hi_y = 60.0, geo["logicalHeight"] - 60.0
expected_x = min(max(raw_x, lo_x), hi_x)
expected_y = min(max(raw_y, lo_y), hi_y)
close_to(base["x"], expected_x, 2.0,
         "the joystick base x follows the player on screen")
close_to(base["y"], expected_y, 2.0,
         "the joystick base y is the player screen y plus a quarter of the screen")
if lo_y <= raw_y <= hi_y:
    close_to(base["y"], raw_y, 2.0,
             "the quarter offset is exact (no clamping on this path)")
    close_to(raw_y - screen_y, geo["logicalHeight"] * 0.25, 2.0,
             "the base is exactly a quarter of the screen below the player")
check(lo_x <= base["x"] <= hi_x and lo_y <= base["y"] <= hi_y,
      "the joystick base stays inside the screen (%s)" % base)

print("== the joystick zone and the dash button do not overlap (1.2) ==")
rects = suite.dump("joystick_rects.json", rt.eval("""
const zone = document.getElementById('touch-zone-left');
const dash = document.getElementById('touch-dash');
const z = zone.getBoundingClientRect();
const d = dash.getBoundingClientRect();
return {zone: {x: z.x, right: z.right}, dash: {x: d.x, right: d.right}};
"""))
check(rects["dash"]["x"] >= rects["zone"]["right"],
      "the dash button is out of the joystick zone (%s / %s)" % (rects["zone"], rects["dash"]))

errors = rt.console_errors()
check(not errors, "the console has no errors (%s)" % errors)
print("JOYSTICK_OK")
