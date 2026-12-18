"""PRD 2.1-2.3 + Edge 6: the dash button contract.

The button is a thumb sized target, one press is one dash (the dash fires on
the press, not on the release), the cooldown is visible on the button (the
dimmed look plus the remaining time fan) and a press during the cooldown does
not dash again.

Runtime state used (plan.md 3):
  player.dash_cooldown_remaining / player.is_dashing   (already there)
  dash_ready / dash_cooldown_ratio / dash_cooldown_remaining (already there /
  "to be added" on touch_controls)
DOM read: #touch-dash (class list, --dash-fan-deg, getBoundingClientRect).
"""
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
suite.start_combat()

print("== the dash button is a thumb sized target (2.2) ==")
button = suite.dump("dash_button.json", suite.eval_dom("""
const el = document.getElementById('touch-dash');
const box = __cssBox(el);
return {exists: !!el, screen: box ? box.rect : null, css: box ? {w: box.width, h: box.height} : null};
"""))
check(button["exists"], "the dash button exists")
check(button["screen"]["w"] >= 56 and button["screen"]["h"] >= 56,
      "the dash button is at least 56x56 screen px (%s)" % button["screen"])

print("== one press is one dash, and it fires on the press (2.2) ==")
rt.touch_pointer(9, "pointerdown", 900, 480, target="touch-dash")
rt.continue_frames(2)
# The DOM is read BEFORE any runtime state read: a snapshot read is what
# used to toggle the dimmed look (D3), so reading the state first would
# hide a missing implementation.
cooling = suite.dump("dash_cooling.json", suite.eval_dom("""
const el = document.getElementById('touch-dash');
const cs = getComputedStyle(el);
return {
  cooling: el.classList.contains('cooling'),
  fan: parseFloat(cs.getPropertyValue('--dash-fan-deg')) || 0,
  fanRaw: cs.getPropertyValue('--dash-fan-deg').trim(),
};
"""))
check(cooling["cooling"] is True,
      "the button is dimmed while the dash cools down (%s)" % cooling)
check(cooling["fan"] > 0,
      "the remaining time fan is on the button (%s)" % cooling["fanRaw"])
suite.screenshot("dash_cooling.png")

player = rt.player()
touch = suite.dump("dash_state.json", {"player": player, "touch": suite.touch()})["touch"]
check(player["isDashing"] is True,
      "the player dashes on the press, without a release (%s)" % player["isDashing"])
check(player["dashCooldownRemaining"] > 0,
      "the dash cooldown started (%s)" % player["dashCooldownRemaining"])
check(touch["dashReady"] is False, "the dash is not ready during the cooldown")
check(0 < touch["dashCooldownRatio"] <= 1,
      "the remaining cooldown ratio is in (0, 1] (%s)" % touch["dashCooldownRatio"])
check(touch["dashCooldownRemaining"] > 0,
      "the touch controls report the remaining cooldown (%s)" % touch["dashCooldownRemaining"])

print("== the fan and the ratio run down with the cooldown (2.3) ==")
ratio_before = touch["dashCooldownRatio"]
suite.wait(0.6)
cooling2 = suite.eval_dom("""
const el = document.getElementById('touch-dash');
return {cooling: el.classList.contains('cooling'),
        fan: parseFloat(getComputedStyle(el).getPropertyValue('--dash-fan-deg')) || 0};
""")
touch2 = suite.touch()
check(touch2["dashCooldownRatio"] < ratio_before,
      "the remaining cooldown ratio goes down (%s -> %s)" % (ratio_before, touch2["dashCooldownRatio"]))
check(cooling2["fan"] < cooling["fan"],
      "the fan angle goes down (%s -> %s)" % (cooling["fan"], cooling2["fan"]))

print("== a press during the cooldown does not dash again (Edge 6) ==")
before_press = rt.player()["dashCooldownRemaining"]
rt.touch_pointer(10, "pointerdown", 900, 480, target="touch-dash")
rt.continue_frames(2)
player = rt.player()
check(player["dashCooldownRemaining"] > 0, "the dash is still on cooldown")
check(player["dashCooldownRemaining"] < before_press,
      "the cooldown is not restarted by the second press (%s -> %s)"
      % (before_press, player["dashCooldownRemaining"]))
check(player["isDashing"] is False,
      "the player does not dash again (%s)" % player["isDashing"])

print("== the cooldown ends and the button comes back (2.3) ==")
suite.wait(2.2)
ready = suite.dump("dash_ready.json", suite.eval_dom("""
const el = document.getElementById('touch-dash');
return {cooling: el.classList.contains('cooling'),
        fan: parseFloat(getComputedStyle(el).getPropertyValue('--dash-fan-deg')) || 0};
"""))
touch3 = suite.touch()
check(touch3["dashReady"] is True, "the dash is ready again")
check(ready["cooling"] is False, "the dimmed look is gone")
check(ready["fan"] == 0, "the fan is gone (%s)" % ready["fan"])

print("== the dash button is out of the joystick zone (2.2) ==")
rects = suite.dump("dash_rects.json", rt.eval("""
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
print("DASH_OK")
