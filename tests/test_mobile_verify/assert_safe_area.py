"""PRD 7.1-7.3 + Edge 17/18: the safe area is really avoided.

`env(safe-area-inset-*)` is always 0 in a headless browser, so the insets are
simulated: the HUD reads them from a probe element, so the probe padding is
filled with the values a phone would report and the layout is asked to
recompute. After that every element that hugs an edge has to keep the inset
between itself and the edge of the game frame.

Runtime state used (plan.md 3):
  hud.safe_area {top,right,bottom,left}   ("to be added" on HUD)
  hud.visible                             (already there)
DOM read: #hud-root and its children, #touch-dash, #touch-joystick-base,
.up-card and the HUD safe area probe.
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

INSETS = {"top": 44, "right": 30, "bottom": 34, "left": 24}

# The elements that hug an edge, and the edges they hug.
EDGE_ELEMENTS = [
    ("#hud-timer", ["top"]),
    ("#hud-level", ["left", "top"]),
    ("#hud-kills", ["left", "top"]),
    ("#hud-active-slots", ["left", "bottom"]),
    ("#hud-passive-slots", ["right", "bottom"]),
    ("#hud-pause", ["right", "top"]),
    ("#touch-dash", ["right", "bottom"]),
]

MEASURE_JS = """
const rootRect = __uiRoot() ? __uiRoot().getBoundingClientRect() : null;
const rectOf = (selector) => {
  const el = document.querySelector(selector);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {left: r.left, top: r.top, right: r.right, bottom: r.bottom, w: r.width, h: r.height};
};
const distance = (rect) => rootRect ? {
  left: rect.left - rootRect.left,
  right: rootRect.right - rect.right,
  top: rect.top - rootRect.top,
  bottom: rootRect.bottom - rect.bottom,
} : null;
const elements = {};
for (const selector of %s) elements[selector] = rectOf(selector);
const base = rectOf('#touch-joystick-base');
const canvas = document.querySelector('canvas');
const canvasRect = canvas ? canvas.getBoundingClientRect() : null;
const bars = {};
for (const id of ['hp_bar', 'xp_bar']) {
  const node = sceneTree.nodes.get(id);
  bars[id] = node && node.container ? {y: node.container.y, x: node.container.x} : null;
}
return {
  root: rootRect ? {left: rootRect.left, top: rootRect.top, right: rootRect.right, bottom: rootRect.bottom,
                    w: rootRect.width, h: rootRect.height} : null,
  canvas: canvasRect ? {left: canvasRect.left, top: canvasRect.top, width: canvasRect.width} : null,
  elements, base, bars,
  distances: Object.fromEntries(Object.entries(elements).map(([k, v]) => [k, v ? distance(v) : null])),
  baseDistance: base ? distance(base) : null,
};
"""

SHOW_CARDS_JS = """
const options = [
  {key: 'skill:returning_blades', kind: 'skill', id: 'returning_blades', level: 2,
   currentLevel: 1, category: 'offense', icon: '◈', iconKey: '',
   label: '回旋刃 Lv1→Lv2', desc: '环绕半径 90 → 120：刀从更外圈划过，覆盖范围明显变大。'},
  {key: 'skill:frost_nova', kind: 'skill', id: 'frost_nova', level: 2,
   currentLevel: 1, category: 'offense', icon: '◈', iconKey: '',
   label: '霜环 Lv1→Lv2', desc: '变为双环：内环高伤强击退，外环低伤减速。'},
  {key: 'skill:scorching_field', kind: 'skill', id: 'scorching_field', level: 2,
   currentLevel: 1, category: 'offense', icon: '◈', iconKey: '',
   label: '灼域 Lv1→Lv2', desc: '领域跟随玩家移动：核心质变，把停下来输出改造成拖着火走。'},
];
return sceneTree.nodes.get('upgrade_choice').debugShowOptions(options);
"""


def measure():
    return suite.dump("safe_area_measure.json",
                      suite.eval_dom(MEASURE_JS % repr([s for s, _ in EDGE_ELEMENTS])))


def safe_vars():
    """The safe area variables, wherever they are published."""
    return suite.eval_dom("""
const read = (el) => el ? {
  top: getComputedStyle(el).getPropertyValue('--safe-top').trim(),
  right: getComputedStyle(el).getPropertyValue('--safe-right').trim(),
  bottom: getComputedStyle(el).getPropertyValue('--safe-bottom').trim(),
  left: getComputedStyle(el).getPropertyValue('--safe-left').trim(),
} : null;
return {ui: read(__uiRoot()), hud: read(document.getElementById('hud-root')),
        html: read(document.documentElement)};
""")


def inject(insets):
    """Fill the HUD probe with the insets a phone would report."""
    return suite.eval_dom("""
const probe = __safeProbe();
if (!probe) return 'NO_PROBE';
probe.style.padding = '%(top)dpx %(right)dpx %(bottom)dpx %(left)dpx';
window.dispatchEvent(new Event('resize'));
return 'ok';
""" % insets)


def restore_probe():
    return suite.eval_dom("""
const probe = __safeProbe();
if (!probe) return 'NO_PROBE';
probe.style.removeProperty('padding');
window.dispatchEvent(new Event('resize'));
return 'ok';
""")


def published_vars():
    """The first place the safe area variables are published."""
    for name, candidate in safe_vars().items():
        if candidate and candidate.get("top"):
            return name, candidate
    return None, None


print("== the HUD has a safe area probe (the injection point) ==")
suite.reset()
suite.start_combat()
probe = suite.eval_dom("return __safeProbe() ? __safeProbe().getAttribute('style') : null;")
check(probe is not None,
      "the HUD probe that reads env(safe-area-inset-*) exists "
      "(if the HUD was rebuilt, update this test)")

print("== the baseline without an inset (Edge 17) ==")
baseline = measure()
check(baseline["root"] is not None, "the UI root is measured")
for selector, sides in EDGE_ELEMENTS:
    check(baseline["elements"].get(selector) is not None,
          "the element %s exists" % selector)

print("== the injected insets reach the HUD (7.1) ==")
check(inject(INSETS) == "ok", "the insets are injected into the probe")
rt.continue_frames(2)
vars_after = suite.dump("safe_area_vars.json", safe_vars())
source, published = published_vars()
check(published is not None, "the safe area variables are published (%s)" % vars_after)
scale = suite.eval_dom("""
const canvas = document.querySelector('canvas');
const rect = canvas ? canvas.getBoundingClientRect() : null;
return rect ? rect.width / 960 : 1;
""")
if published:
    for key, value in INSETS.items():
        close_to(float(published[key].replace("px", "")), value / scale, 0.5,
                 "the %s inset is published in logical px (%s, source: %s)"
                 % (key, published[key], source))

print("== the runtime state reports the safe area (7.1) ==")
state = suite.state()
safe_area = state.get("hud", {}).get("safeArea")
check(safe_area is not None,
      "the run reports the safe area (hud.safeArea: %s)" % safe_area)
if safe_area:
    for key, value in INSETS.items():
        close_to(float(safe_area[key]), value / scale, 0.5,
                 "the %s inset is reported in logical px (%s)" % (key, safe_area[key]))

print("== every element on an edge keeps the inset (7.3) ==")
suite.screenshot("safe_area_insets.png")
measured = measure()
for selector, sides in EDGE_ELEMENTS:
    distance = measured["distances"].get(selector)
    check(distance is not None, "the element %s is measured" % selector)
    if not distance:
        continue
    for side in sides:
        check(distance[side] >= INSETS[side] - 1.0,
              "%s keeps the %s inset (%.1f >= %s)"
              % (selector, side, distance[side], INSETS[side]))

print("== the status bars keep the top inset too (7.3) ==")
bars = measured["bars"]
canvas = measured["canvas"]
for bar_id in ("hp_bar", "xp_bar"):
    if bars.get(bar_id) and canvas:
        screen_y = bars[bar_id]["y"] * (canvas["width"] / 960.0)
        check(screen_y >= INSETS["top"] - 1.0,
              "the %s keeps the top inset (%.1f >= %s)" % (bar_id, screen_y, INSETS["top"]))

print("== the joystick base stays inside the safe box (7.3) ==")
base_distance = measured.get("baseDistance")
check(base_distance is not None, "the joystick base is measured")
if base_distance:
    for side in ("left", "right", "top", "bottom"):
        check(base_distance[side] >= INSETS[side] - 1.0,
              "the joystick base keeps the %s inset (%.1f >= %s)"
              % (side, base_distance[side], INSETS[side]))

print("== the upgrade cards stay inside the safe box (7.3) ==")
overlay_rule = suite.eval_dom("""
const rules = Array.from(document.styleSheets).flatMap((sheet) => {
  try { return Array.from(sheet.cssRules); } catch (e) { return []; }
}).map((rule) => rule.cssText || '').join('\\n');
const line = rules.split('\\n').find((text) => text.includes('#upgrade-overlay')) || '';
return {line, usesEnv: /safe-area-inset/.test(line), usesVar: /--safe-/.test(line)};
""")
check(overlay_rule["usesEnv"] or overlay_rule["usesVar"],
      "the upgrade overlay keeps the safe area in its own box (%s)" % overlay_rule["line"])
suite.eval_dom(SHOW_CARDS_JS)
rt.continue_frames(2)
cards = suite.dump("safe_area_cards.json", suite.eval_dom("""
const overlay = document.getElementById('upgrade-overlay');
if (!overlay) return {cards: [], container: null};
// The overlay reads env(safe-area-inset-*); on a phone those are the values
// of the simulation, so they are put in by hand here.
overlay.style.padding = '%(top)dpx %(right)dpx %(bottom)dpx %(left)dpx';
const container = document.getElementById('game-container').getBoundingClientRect();
const cards = Array.from(document.querySelectorAll('.up-card')).map((card) => {
  const r = card.getBoundingClientRect();
  return {left: r.left, top: r.top, right: r.right, bottom: r.bottom};
});
return {cards, container: {left: container.left, top: container.top,
                            right: container.right, bottom: container.bottom}};
""" % INSETS))
check(len(cards["cards"]) == 3,
      "the three upgrade cards are measured (%s)" % len(cards["cards"]))
for card in cards["cards"]:
    check(card["left"] >= cards["container"]["left"] + INSETS["left"] - 1.0,
          "an upgrade card keeps the left inset")
    check(card["right"] <= cards["container"]["right"] - INSETS["right"] + 1.0,
          "an upgrade card keeps the right inset")
    check(card["top"] >= cards["container"]["top"] + INSETS["top"] - 1.0,
          "an upgrade card keeps the top inset")
    check(card["bottom"] <= cards["container"]["bottom"] - INSETS["bottom"] + 1.0,
          "an upgrade card keeps the bottom inset")

print("== the insets go back to zero and nothing moves (Edge 17) ==")
check(restore_probe() == "ok", "the probe is cleared again")
rt.continue_frames(2)
restored = measure()
for selector, sides in EDGE_ELEMENTS:
    before = baseline["elements"].get(selector)
    after = restored["elements"].get(selector)
    if not before or not after:
        continue
    for side in sides:
        close_to(after[side], before[side], 0.5,
                 "%s keeps its %s place without an inset (%s)"
                 % (selector, side, after[side]))
source, restored_vars = published_vars()
if restored_vars:
    for key in INSETS:
        close_to(float(restored_vars[key].replace("px", "")), 0.0, 0.5,
                 "the %s inset is back to zero (%s)" % (key, restored_vars[key]))

print("== a rotation recomputes the layout (Edge 18) ==")
check(inject(INSETS) == "ok", "the insets are injected again")
suite.set_viewport(390, 844)
rt.continue_frames(4)
suite.set_viewport(844, 390)
rt.continue_frames(4)
rotated = measure()
for selector, sides in EDGE_ELEMENTS:
    distance = rotated["distances"].get(selector)
    if not distance:
        continue
    for side in sides:
        check(distance[side] >= INSETS[side] - 1.0,
              "%s keeps the %s inset after the rotation (%.1f)"
              % (selector, side, distance[side]))
check(restore_probe() == "ok", "the probe is cleared at the end")

errors = rt.console_errors()
check(not errors, "the console has no errors (%s)" % errors)
print("SAFE_AREA_OK")
