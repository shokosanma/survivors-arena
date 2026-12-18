"""PRD 10: an upright phone has to be playable (letterbox + portrait HUD).

Two halves:

  * the **degraded mode** - 4:3 letterbox, the canvas gets narrower, the HUD
    switches to the portrait layout (the joystick stays in the left half, the
    dash button in the bottom right, the timer and the HP bar at the top).
    That path is reachable today: `window.__vibegameSetPortraitMode(true)`
    (index.html) is the layout helper and
    `game_manager.enterPortraitDegraded()` is the game's own entry point.
  * the **portrait mask** - the PRD wants a mask as soon as the phone is held
    upright, and its button has to be finger sized (Edge 20). On a real phone
    the mask did not show up at all (the user reported it), and the architect
    is adding a debug hook (`window.__vibegameForceOrientation('portrait')`)
    to reproduce that case. Until the hook exists the forced-orientation part
    is a TODO: the file says so out loud and records it in the evidence
    instead of pretending it passed.

The rotation path that already works (the viewport emulation the existing
`tests/test_portrait_degrade/` suite uses) is asserted as a cross check, so a
regression of "rotate during a run -> the mask appears" cannot slip through.

Runtime state: `game_manager.orientationMode`, `game_manager.sceneState`,
`game_manager.menu.visible` (all of them exist today, see plan.md 3).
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

FRAME_ASPECT = 4.0 / 3.0
ASPECT_TOLERANCE = 0.05
TOUCH_MIN = 44.0
TOLERANCE = 0.25

GEOMETRY_JS = """
const geometry = () => {
  const rect = (el) => {
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return {x: r.x, y: r.y, left: r.left, top: r.top, right: r.right, bottom: r.bottom,
            w: r.width, h: r.height, cx: r.left + r.width / 2, cy: r.top + r.height / 2};
  };
  const frame = rect(document.getElementById('game-frame'));
  const container = rect(document.getElementById('game-container'));
  const canvas = rect(document.querySelector('#game-container canvas'));
  const hud = document.getElementById('hud-root');
  const hudRoot = rect(hud);
  const timer = rect(document.getElementById('hud-timer'));
  const dash = rect(document.getElementById('touch-dash'));
  const dashHit = rect(document.querySelector('#touch-dash .vg-hit-area'));
  const zone = rect(document.getElementById('touch-zone-left'));
  return {
    frame, container, canvas, hudRoot, timer, dash, dashHit, zone,
    portraitClass: !!hud && hud.classList.contains('portrait'),
    portraitBodyClass: document.body.classList.contains('portrait-degrade'),
    uiScale: (() => {
      const root = document.getElementById('vibegame-ui');
      if (!root) return null;
      const n = parseFloat(getComputedStyle(root).getPropertyValue('--ui-scale'));
      return Number.isFinite(n) ? n : null;
    })(),
  };
};
"""

HP_BAR_JS = """
const hud = sceneTree.nodes.get('hud');
const bar = hud && hud.hpBar ? hud.hpBar : null;
if (!bar || !bar.container) return null;
return {x: bar.container.x, y: bar.container.y,
        scaleX: bar.container.scaleX, scaleY: bar.container.scaleY,
        leftRate: bar.runtimeState ? bar.runtimeState().leftRate : null};
"""


def geometry():
    return suite.eval_dom(GEOMETRY_JS + "\nreturn geometry();")


def aspect(box):
    if not box or not box["w"] or not box["h"]:
        return None
    return box["w"] / box["h"]


print("== the landscape baseline ==")
suite.reset()
landscape = suite.dump("portrait_landscape.json", geometry())
check(landscape["frame"] is not None, "the game frame exists")
check(abs(aspect(landscape["frame"]) - 16.0 / 9.0) < ASPECT_TOLERANCE,
      "the landscape frame is 16:9 (%s)" % aspect(landscape["frame"]))
check(not landscape["portraitBodyClass"], "the landscape has no letterbox class")

print("== the letterbox helper builds a 4:3 frame (index.html) ==")
rt.eval("window.__vibegameSetPortraitMode(true); return 'ok';")
rt.continue_frames(3)
letterbox = suite.dump("portrait_letterbox.json", geometry())
check(letterbox["portraitBodyClass"], "the letterbox class is applied")
close_to(aspect(letterbox["frame"]), FRAME_ASPECT, ASPECT_TOLERANCE,
         "the frame is 4:3 in the letterbox (%s)" % aspect(letterbox["frame"]))
# The canvas never grows: on a wide window it gets narrower, on a phone
# (390x844) it keeps its size and only the frame grows taller. What the PRD
# asks for is the 4:3 letterbox, so that is what is asserted.
check(letterbox["canvas"]["w"] <= landscape["canvas"]["w"] + 0.5,
      "the canvas does not grow (%s -> %s)" % (landscape["canvas"]["w"], letterbox["canvas"]["w"]))
close_to(aspect(letterbox["canvas"]), 16.0 / 9.0, 0.05,
         "the canvas keeps its 16:9 shape (%s)" % aspect(letterbox["canvas"]))
check(letterbox["frame"]["h"] > letterbox["canvas"]["h"] + 0.5,
      "the canvas leaves a band inside the frame (%s > %s)"
      % (letterbox["frame"]["h"], letterbox["canvas"]["h"]))
close_to(letterbox["canvas"]["cy"], letterbox["frame"]["cy"], 2.0,
         "the canvas is centred in the frame")
suite.screenshot("portrait_letterbox.png")
rt.eval("window.__vibegameSetPortraitMode(false); return 'ok';")
rt.continue_frames(3)
back = geometry()
check(abs(aspect(back["frame"]) - 16.0 / 9.0) < ASPECT_TOLERANCE,
      "the landscape frame is back (%s)" % aspect(back["frame"]))

print("== the degraded mode is a real game mode (PRD 10.2) ==")
# The path a player takes: rotate the phone upright -> the mask appears ->
# the player insists on playing upright -> the degraded mode.
rt.eval('sceneTree.nodes.get("overlay")._handleAction("title", "startRun"); return "ok";')
rt.continue_frames(6)
check(rt.state()["sceneState"] == "combat", "the run is in combat (%s)" % rt.state()["sceneState"])
suite.set_viewport(390, 844)
rt.continue_frames(6)
raised = suite.dump("portrait_mask_raised.json", rt.state())
check(raised["sceneState"] == "portraitMask",
      "the upright phone raises the mask (%s)" % raised["sceneState"])
check(raised["menu"]["visible"]["portrait"], "the mask is visible")
mask_button = suite.eval_dom("""
const button = document.querySelector(
  '#vg-menu-portrait-outer button[data-action="enterPortraitDegraded"]');
if (!button) return null;
const r = button.getBoundingClientRect();
return {h: r.height, w: r.width, label: (button.textContent || '').trim()};
""")
check(mask_button is not None, "the mask offers a way out (%s)" % mask_button)
check(mask_button is not None and "竖屏" in mask_button["label"],
      "the button says it keeps the portrait mode (%s)" % mask_button)
suite.screenshot("portrait_mask.png")
clicked = rt.real_click("#vg-menu-portrait-outer button[data-action=\"enterPortraitDegraded\"]")
check(clicked == "clicked", "the mask button was clicked (%s)" % clicked)
rt.continue_frames(6)

degraded = suite.dump("portrait_degraded.json", {
    "state": rt.state(),
    "geometry": geometry(),
    "hpBar": rt.eval(HP_BAR_JS),
})
state = degraded["state"]
geo = degraded["geometry"]
check(state["sceneState"] == "combat", "the run continues in the degraded mode (%s)" % state["sceneState"])
check(state["orientationMode"] == "portraitDegraded",
      "the degraded mode is active (%s)" % state["orientationMode"])
check(geo["portraitBodyClass"], "the letterbox class is applied")
close_to(aspect(geo["frame"]), FRAME_ASPECT, ASPECT_TOLERANCE,
         "the frame is 4:3 in the degraded mode (%s)" % aspect(geo["frame"]))
check(geo["portraitClass"], "the HUD switches to the portrait layout")
check(geo["timer"] is not None and geo["hudRoot"] is not None
      and geo["hudRoot"]["h"] > 0
      and geo["timer"]["top"] - geo["hudRoot"]["top"] < geo["hudRoot"]["h"] * 0.2,
      "the timer sits at the top (%s)" % geo["timer"])
check(geo["dash"] is not None and geo["hudRoot"] is not None
      and geo["hudRoot"]["w"] > 0
      and geo["hudRoot"]["right"] - geo["dash"]["right"] < geo["hudRoot"]["w"] * 0.2
      and geo["hudRoot"]["bottom"] - geo["dash"]["bottom"] < geo["hudRoot"]["h"] * 0.2,
      "the dash button sits in the bottom right corner (%s)" % geo["dash"])
check(geo["zone"] is not None and geo["hudRoot"] is not None
      and geo["hudRoot"]["w"] > 0
      and abs(geo["zone"]["w"] - geo["hudRoot"]["w"] * 0.5) < geo["hudRoot"]["w"] * 0.05,
      "the joystick keeps the left half of the screen (%s)" % geo["zone"])
hp_bar = degraded["hpBar"]
check(hp_bar is not None and hp_bar["y"] < 60,
      "the HP bar sits at the top of the canvas (%s)" % hp_bar)

print("== the touch targets survive the degraded mode (PRD 10.2, cross with PRD 9) ==")
# The GDD asks for a **touch area** of at least 56 screen px; the drawn
# button keeps its size (the player knows this interface). The finger
# target is the invisible hit area next to it.
dash_hit = geo.get("dashHit")
dash_hit_size = (dash_hit["w"], dash_hit["h"]) if dash_hit else (0, 0)
check(min(dash_hit_size) >= 56.0 - TOLERANCE,
      "the dash hit area is at least 56 screen px (%s)" % (dash_hit_size,))
dash_drawn = (geo["dash"]["w"], geo["dash"]["h"])
ui_scale = float(geo.get("uiScale") or 1.0)
check(abs(dash_drawn[0] - 64.0 * ui_scale) <= 2.0,
      "the drawn dash button keeps its 64 logical px (%s)" % (dash_drawn,))
buttons = suite.eval_dom("""
const out = [];
for (const menu of ['title', 'pause', 'portrait', 'result']) {
  const root = document.querySelector('#vg-menu-' + menu + '-outer');
  if (!root) continue;
  const hidden = root.style.display === 'none';
  if (hidden) root.style.display = 'flex';
  const panels = Array.from(root.querySelectorAll(
    '.vg-quality-panel, .vg-difficulty-panel, .vg-starter-panel'));
  const states = panels.map(p => p.style.display);
  panels.forEach(p => { p.style.display = 'flex'; });
  for (const button of root.querySelectorAll('button')) {
    // The GDD asks for a **touch area** of at least 44 screen px; the drawn
    // button keeps its size, so the finger target is the invisible hit
    // area next to it.
    const hit = button.querySelector('.vg-hit-area');
    const target = hit || button;
    const r = target.getBoundingClientRect();
    const drawn = button.getBoundingClientRect();
    out.push({menu, label: (button.textContent || '').trim(), h: r.height,
              drawnH: drawn.height, hasHit: !!hit});
  }
  panels.forEach((p, i) => { p.style.display = states[i]; });
  if (hidden) root.style.display = 'none';
}
return out;
""")
small = [b for b in buttons if b["h"] < TOUCH_MIN - TOLERANCE]
check(not small, "every overlay button is at least 44 screen px tall (%s)" % small)
suite.screenshot("portrait_degraded_mode.png")

print("== rotating back leaves the degraded mode (Edge 22) ==")
suite.set_viewport(844, 390)
rt.continue_frames(6)
back_state = suite.dump("portrait_back_to_landscape.json", rt.state())
check(back_state["orientationMode"] == "landscape",
      "the landscape layout is back (%s)" % back_state["orientationMode"])
check(not geometry()["portraitBodyClass"], "the letterbox class is gone")

# TODO(architect): the forced orientation hook.
#
# The PRD wants the mask to appear as soon as the phone is held upright, and
# the user reported that on a real phone it did not appear at all. The
# architect adds `window.__vibegameForceOrientation('portrait' | 'landscape')`
# to reproduce that case; the assertions below run as soon as the hook exists.
# Until then the file says so out loud - it does not fake a hook and it does
# not pretend the check passed.
hook = rt.eval("return typeof window.__vibegameForceOrientation === 'function';")
if not hook:
    suite.dump("portrait_mask_forced.json", {
        "hook": False,
        "skipped": True,
        "reason": "window.__vibegameForceOrientation is missing (waiting for the architect)",
    })
    print("  note  TODO(architect): window.__vibegameForceOrientation is missing - "
          "the forced orientation mask assertions are skipped (see log.md)")
else:
    rt.eval("window.__vibegameForceOrientation('portrait'); return 'ok';")
    rt.continue_frames(6)
    forced = suite.dump("portrait_mask_forced.json", rt.state())
    check(forced["sceneState"] == "portraitMask",
          "the forced portrait raises the mask (%s)" % forced["sceneState"])
    check(forced["menu"]["visible"]["portrait"], "the mask is visible")
    mask_button = suite.eval_dom("""
    const button = document.querySelector(
      '#vg-menu-portrait-outer button[data-action="enterPortraitDegraded"]');
    if (!button) return null;
    const r = button.getBoundingClientRect();
    return {h: r.height, w: r.width, label: (button.textContent || '').trim()};
    """)
    check(mask_button is not None, "the mask offers a way out (%s)" % mask_button)
    # Note: in the headless runtime the canvas keeps its desktop width, so
    # this only proves the mask button is reachable. The phone scale version
    # of this check lives in assert_touch_scale.py (every menu, the mask
    # included, is measured there with --ui-scale = 0.7222).
    check(mask_button is not None and mask_button["h"] >= TOUCH_MIN - TOLERANCE,
          "the mask button is at least 44 screen px tall (%s)" % mask_button)
    rt.real_click("#vg-menu-portrait-outer button[data-action=\"enterPortraitDegraded\"]")
    rt.continue_frames(6)
    after = suite.dump("portrait_mask_forced_after.json", rt.state())
    check(after["orientationMode"] == "portraitDegraded",
          "the button enters the degraded mode (%s)" % after["orientationMode"])

errors = rt.console_errors()
check(not errors, "the console has no errors (%s)" % errors)
print("PORTRAIT_OK")
