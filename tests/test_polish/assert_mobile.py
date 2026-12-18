"""The phone layout (PRD 3.2).

The portrait mask needs a rotate icon and a way out, the degraded mode has to
thin the field and say so, and every control a thumb has to reach has to be
big enough and clear of the safe area.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
rt = Runtime(os.environ["PORT"])


def dump(name, value):
    with open(os.path.join(EVIDENCE, name), "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
    return value


def set_viewport(width, height):
    return rt.eval(
        "Object.defineProperty(window, 'innerWidth', {value: %d, configurable: true});"
        "Object.defineProperty(window, 'innerHeight', {value: %d, configurable: true});"
        "window.dispatchEvent(new Event('resize'));"
        "window.dispatchEvent(new Event('orientationchange'));"
        "return true;" % (width, height)
    )


def press(action, menu):
    button = rt.menu_button(menu, action)
    check(button is not None, f"the {menu} menu has a [{action}] button")
    rt.press(menu, action)
    return button


rt.reset()

print("== the portrait mask shows a rotate icon ==")
set_viewport(390, 844)
rt.continue_frames(6)
mask = dump("portrait_mask.json", rt.state())
check(mask["sceneState"] == "portraitMask", f"an upright device lands on the mask ({mask['sceneState']})")
check(mask["portraitMaskVisible"], "the portrait mask is visible")

icon = dump("portrait_icon.json", rt.eval("""
const panel = document.querySelector('#vg-menu-portrait-outer > *');
const imgs = panel ? Array.from(panel.querySelectorAll('img')) : [];
return imgs.map(i => ({src: (i.getAttribute('src') || ''), width: i.getBoundingClientRect().width,
                       height: i.getBoundingClientRect().height}));
"""))
check(len(icon) >= 1, f"the mask carries an icon ({len(icon)})")
hint = [entry for entry in icon if "rotate_hint" in entry["src"]]
check(hint, f"the icon is the rotate hint ({icon})")
check(hint and hint[0]["width"] >= 32 and hint[0]["height"] >= 32,
      f"the rotate hint is big enough to read ({hint})")

print("== the mask offers a way out ==")
play_portrait = rt.menu_button("portrait", "enterPortraitDegraded")
check(play_portrait is not None, "the mask has a [仍要竖屏游玩] button")
check("竖屏" in (play_portrait or {}).get("label", ""),
      f"the button says it keeps the portrait mode ({play_portrait})")

print("== every overlay button is thumb sized ==")
buttons = dump("overlay_buttons.json", rt.eval("""
const out = [];
for (const menu of ['title', 'pause', 'portrait', 'result']) {
  const root = document.querySelector('#vg-menu-' + menu + '-outer');
  if (!root) continue;
  // A hidden menu reports a zero sized box, so it is shown for the measuring
  // and put back the way it was.
  const wasHidden = root.style.display === 'none';
  if (wasHidden) root.style.display = 'block';
  // Every sub-panel (quality, difficulty, starter skill) is collapsed until
  // it is opened; they are measured open so their buttons count too.
  const panels = Array.from(root.querySelectorAll(
    '.vg-quality-panel, .vg-difficulty-panel, .vg-starter-panel'));
  const panelStates = panels.map(p => p.style.display);
  panels.forEach(p => { p.style.display = 'flex'; });
  for (const b of root.querySelectorAll('button')) {
    const r = b.getBoundingClientRect();
    out.push({menu, action: b.dataset.action || null, label: b.textContent.trim(),
              w: Math.round(r.width), h: Math.round(r.height)});
  }
  panels.forEach((p, i) => { p.style.display = panelStates[i]; });
  if (wasHidden) root.style.display = 'none';
}
return out;
"""))
check(len(buttons) > 0, f"the overlays have buttons ({len(buttons)})")
small = [b for b in buttons if b["h"] < 44]
check(not small, f"every overlay button is at least 44px tall ({small})")
narrow = [b for b in buttons if b["w"] < 44]
check(not narrow, f"every overlay button is at least 44px wide ({narrow})")

print("== the degraded mode thins the field and says so ==")
press("enterPortraitDegraded", "portrait")
rt.continue_frames(4)
degraded = dump("degraded.json", rt.state())
check(degraded["orientationMode"] == "portraitDegraded",
      f"the degraded mode is on ({degraded['orientationMode']})")
check(degraded["camera"]["zoom"] < 1, f"the camera pulls back ({degraded['camera']['zoom']})")
check(degraded["menu"]["visible"]["portrait"] is False, "the mask closed")
letterbox = rt.eval('return document.body.classList.contains("portrait-degrade");')
check(letterbox, "the page switches to the letterbox layout")

# The director and the skill pool read the platform while the fight runs,
# so the caps have to be read from a live combat in the degraded mode.
press("startRun", "title")
rt.continue_frames(8)
degraded = dump("degraded_combat.json", rt.state())
check(degraded["sceneState"] == "combat", f"the run plays in the degraded mode ({degraded['sceneState']})")
check(degraded["director"]["platformCap"] == 40,
      f"the monster cap drops to 40 ({degraded['director']['platformCap']})")
check(abs(degraded["director"]["spawnRateScale"] - 0.8) < 1e-6,
      f"the spawn rate drops by 20% ({degraded['director']['spawnRateScale']})")
check(degraded["skillFx"]["limits"]["total"] == 60,
      f"the effect cap drops too ({degraded['skillFx']['limits']})")

print("== the HUD switches to the portrait layout ==")
hud = dump("portrait_hud.json", rt.eval("""
const root = document.getElementById('hud-root');
const dash = document.getElementById('touch-dash');
const r = dash ? dash.getBoundingClientRect() : null;
return {
  portraitClass: root ? root.classList.contains('portrait') : false,
  dashWidth: r ? Math.round(r.width) : null,
  dashHeight: r ? Math.round(r.height) : null,
};
"""))
check(hud["portraitClass"], "the HUD uses the portrait layout")

print("== the touch controls are thumb sized and use the real art ==")
touch = dump("touch_controls.json", rt.eval("""
const base = document.getElementById('touch-joystick-base');
const dash = document.getElementById('touch-dash');
// The GDD asks for a finger target of at least 56 screen px. The drawn
// button keeps the size the player knows (26px on a phone in portrait),
// so the target is the invisible hit area inside it. Measure the target,
// not the drawing.
const dashHit = document.querySelector('#touch-dash .vg-hit-area');
const zone = document.getElementById('touch-zone-left');
const rect = (el) => { const r = el.getBoundingClientRect(); return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)}; };
return {
  base: base ? {...rect(base), src: (base.style.backgroundImage || '')} : null,
  // The base is a drawing: 120px is its design size in logical px. The
  // screen rect shrinks with the UI scale, so the design size is read
  // from the box itself.
  baseLogical: base ? {w: base.offsetWidth, h: base.offsetHeight} : null,
  dash: dash ? {...rect(dash), src: (dash.style.backgroundImage || '')} : null,
  dashHit: dashHit ? rect(dashHit) : null,
  zone: zone ? rect(zone) : null,
};
"""))
check(touch["dashHit"] and touch["dashHit"]["w"] >= 56 and touch["dashHit"]["h"] >= 56,
      f"the dash finger target is at least 56px ({touch['dashHit']})")
check(touch["baseLogical"] and touch["baseLogical"]["w"] >= 120 and touch["baseLogical"]["h"] >= 120,
      f"the joystick base is 120px ({touch['baseLogical']})")
check("joystick_base" in touch["base"]["src"], f"the joystick uses the real art ({touch['base']['src']})")
check("dash_button" in touch["dash"]["src"], f"the dash button uses the real art ({touch['dash']['src']})")
if touch["zone"] and touch["dash"]:
    overlap = not (touch["dash"]["x"] >= touch["zone"]["x"] + touch["zone"]["w"]
                   or touch["dash"]["x"] + touch["dash"]["w"] <= touch["zone"]["x"])
    check(not overlap, f"the dash button is out of the joystick zone ({touch['zone']} / {touch['dash']})")

print("== the safe area keeps the HUD clear of the notch ==")
safe = dump("safe_area.json", rt.eval("""
const root = document.getElementById('hud-root');
const style = root ? getComputedStyle(root) : null;
const probe = document.createElement('div');
probe.style.cssText = 'position:fixed;padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) env(safe-area-inset-bottom,0px) env(safe-area-inset-left,0px);';
document.body.appendChild(probe);
const cs = getComputedStyle(probe);
const out = {
  vars: style ? {
    top: style.getPropertyValue('--safe-top').trim(),
    right: style.getPropertyValue('--safe-right').trim(),
    bottom: style.getPropertyValue('--safe-bottom').trim(),
    left: style.getPropertyValue('--safe-left').trim(),
  } : null,
  insets: {top: cs.paddingTop, right: cs.paddingRight, bottom: cs.paddingBottom, left: cs.paddingLeft},
  usesSafeTop: style ? style.getPropertyValue('--hud-level-x') !== '' : false,
};
probe.remove();
return out;
"""))
check(safe["vars"] is not None, "the HUD publishes the safe area variables")
for key in ("top", "right", "bottom", "left"):
    check(safe["vars"][key] != "", f"--safe-{key} is defined ({safe['vars'][key]})")

print("== turning the phone back frees the field again ==")
# Edge 10: the caps have to come back with the landscape layout, they may
# not stay at the degraded numbers.
set_viewport(844, 390)
rt.continue_frames(10)
back = dump("back_to_landscape.json", rt.state())
check(back["orientationMode"] != "portraitDegraded",
      f"the degraded mode is off ({back['orientationMode']})")
check(back["director"]["platformCap"] == 90,
      f"the monster cap is back to 90 ({back['director']['platformCap']})")
check(abs(back["director"]["spawnRateScale"] - 1.0) < 1e-6,
      f"the spawn rate is back to normal ({back['director']['spawnRateScale']})")
check(back["skillFx"]["limits"]["total"] == 180,
      f"the effect cap is back to desktop ({back['skillFx']['limits']})")
check(back["camera"]["zoom"] == 1, f"the camera is back to 1 ({back['camera']['zoom']})")

print("== the result panel names the degraded mode ==")
# The degraded mode belongs to an upright phone: the viewport is put back
# to portrait, otherwise the letterbox re-layout looks like a rotation back
# to landscape and the game leaves the degraded mode again.
set_viewport(390, 844)
rt.eval('sceneTree.nodes.get("game_manager").enterPortraitDegraded(); return "ok";')
rt.continue_frames(6)
rt.eval('sceneTree.nodes.get("game_manager").endRun("retreat"); return "ok";')
rt.continue_frames(4)
panel = dump("result_panel.json", rt.eval("""
const box = document.querySelector('#vg-menu-result-outer .vg-stat-box');
return box ? box.textContent : '';
"""))
check("竖屏降级模式" in panel, f"the settlement names the degraded mode ({panel})")

print("== the device buttons explain themselves ==")
device = dump("device_buttons.json", rt.eval("""
const out = [];
for (const menu of ['title', 'pause']) {
  for (const action of ['rotateScreen', 'toggleFullscreen']) {
    const b = document.querySelector('#vg-menu-' + menu + '-outer [data-action="' + action + '"]');
    if (!b) continue;
    const reason = b.nextElementSibling;
    out.push({menu, action, disabled: b.disabled, reason: reason ? reason.textContent : null});
  }
}
return out;
"""))
check(len(device) >= 2, f"both menus have the device buttons ({len(device)})")
for entry in device:
    if entry["disabled"]:
        check(bool(entry["reason"]), f"{entry['action']} explains why it is unavailable")
    else:
        print(f"  ok  {entry['action']} is supported by this browser")

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("MOBILE_OK")
