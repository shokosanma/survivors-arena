"""V17, V18: the portrait guidance mask and the portrait degraded mode.

The runtime browser window cannot be resized from the page, so the orientation
is emulated by overriding window.innerWidth/innerHeight and dispatching the
resize event the game listens to. That is exactly the signal a real rotation
produces.
"""
import json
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


def set_viewport(width, height):
    return rt.eval(
        "Object.defineProperty(window, 'innerWidth', {value: %d, configurable: true});"
        "Object.defineProperty(window, 'innerHeight', {value: %d, configurable: true});"
        "window.dispatchEvent(new Event('resize'));"
        "window.dispatchEvent(new Event('orientationchange'));"
        "return true;" % (width, height)
    )


def press(action, menu):
    """Press a menu button: assert the DOM contract, then run its action."""
    button = rt.menu_button(menu, action)
    check(button is not None, f"the {menu} menu has a [{action}] button")
    rt.press(menu, action)
    return button


rt.reset()

print("== portrait at boot ==")
set_viewport(390, 844)
rt.continue_frames(6)
boot = dump("boot_portrait.json", rt.state())
check(boot["sceneState"] == "portraitMask", f"an upright device lands on the mask ({boot['sceneState']})")
check(boot["portraitMaskVisible"], "the portrait mask is visible")
check(boot["menu"]["visible"]["portrait"], "the portrait menu is the visible menu")
check(not boot["menu"]["visible"]["title"], "the title menu does not stack on top of the mask")
rt.screenshot(os.path.join(EVIDENCE, "portrait_mask.png"))

print("== the mask blocks combat ==")
press("startRun", "title")
rt.continue_frames(4)
blocked = dump("portrait_blocks_combat.json", rt.state())
check(blocked["sceneState"] == "portraitMask", f"combat is refused while upright ({blocked['sceneState']})")

print("== V18 degraded mode ==")
before = rt.player()
press("enterPortraitDegraded", "portrait")
rt.continue_frames(6)
degraded = dump("degraded.json", {"player": rt.player(), "state": rt.state()})
check(degraded["state"]["orientationMode"] == "portraitDegraded", f"the degraded mode is active ({degraded['state']['orientationMode']})")
check(degraded["state"]["camera"]["zoom"] < 1, f"the camera zoom is widened ({degraded['state']['camera']['zoom']})")
check(not degraded["state"]["menu"]["visible"]["portrait"], "the mask closed")
check(not degraded["state"]["menu"]["visible"]["pause"], "no pause panel is left behind the mask")
close_to(degraded["player"]["x"], before["x"], 1.0, "the player world x did not jump")
close_to(degraded["player"]["y"], before["y"], 1.0, "the player world y did not jump")
check(degraded["state"]["sceneState"] == "title", f"the game returns to the title ({degraded['state']['sceneState']})")
letterbox = rt.eval('return document.body.classList.contains("portrait-degrade");')
check(letterbox, "the 4:3 letterbox class is applied")
rt.screenshot(os.path.join(EVIDENCE, "portrait_degraded.png"))

print("== rotating back restores the landscape layout ==")
set_viewport(844, 390)
rt.continue_frames(6)
landscape = dump("back_to_landscape.json", rt.state())
check(landscape["orientationMode"] == "landscape", f"the landscape layout is restored ({landscape['orientationMode']})")
close_to(landscape["camera"]["zoom"], 1.0, 0.001, "the camera zoom is back to 1")
letterbox = rt.eval('return document.body.classList.contains("portrait-degrade");')
check(not letterbox, "the letterbox class is removed")

print("== rotating into portrait during combat ==")
press("startRun", "title")
rt.continue_frames(4)
check(rt.state()["sceneState"] == "combat", "the run entered combat in landscape")
set_viewport(390, 844)
rt.continue_frames(6)
in_combat = dump("portrait_in_combat.json", rt.state())
check(in_combat["sceneState"] == "portraitMask", f"combat is interrupted by the mask ({in_combat['sceneState']})")
check(in_combat["menu"]["visible"]["portrait"], "the mask is visible")
check(not in_combat["menu"]["visible"]["pause"], "the pause panel does not stack on the mask")
frozen = rt.player()
rt.continue_frames(40)
still = rt.player()
close_to(still["x"], frozen["x"], 0.01, "the world is frozen behind the mask")
rt.screenshot(os.path.join(EVIDENCE, "portrait_in_combat.png"))

print("== the portrait HUD layout keeps the dash button clear ==")
press("enterPortraitDegraded", "portrait")
rt.continue_frames(6)
degraded_combat = dump("portrait_hud_combat.json", rt.state())
check(degraded_combat["sceneState"] == "combat",
      f"the run continues in the degraded mode ({degraded_combat['sceneState']})")
check(degraded_combat["orientationMode"] == "portraitDegraded",
      f"the degraded mode stays active ({degraded_combat['orientationMode']})")
layout = dump("portrait_hud_layout.json", rt.eval(
    """
    const rect = (sel) => {
      const el = document.querySelector(sel);
      if (!el) return null;
      const b = el.getBoundingClientRect();
      return {x: b.x, y: b.y, w: b.width, h: b.height, right: b.right, bottom: b.bottom};
    };
    const overlap = (a, b) =>
      !(a.right <= b.x || b.right <= a.x || a.bottom <= b.y || b.bottom <= a.y);
    const root = rect('#hud-root');
    const active = rect('#hud-active-slots');
    const passive = rect('#hud-passive-slots');
    const dash = rect('#touch-dash');
    const pause = rect('#hud-pause');
    return {root, active, passive, dash, pause,
            portraitClass: document.querySelector('#hud-root').classList.contains('portrait'),
            columnsOverlap: overlap(active, passive),
            dashOverlap: overlap(active, dash) || overlap(passive, dash),
            pauseOverlap: overlap(active, pause) || overlap(passive, pause),
            activeOutside: active.x < root.x || active.right > root.right
                            || active.y < root.y || active.bottom > root.bottom,
            passiveOutside: passive.x < root.x || passive.right > root.right
                            || passive.y < root.y || passive.bottom > root.bottom};
    """
))
check(layout["portraitClass"], "the HUD switches to the portrait layout")
check(layout["active"]["h"] > layout["active"]["w"],
      f"the active slots stack vertically ({layout['active']['w']:.0f}x{layout['active']['h']:.0f})")
check(layout["passive"]["h"] > layout["passive"]["w"],
      f"the passive slots stack vertically ({layout['passive']['w']:.0f}x{layout['passive']['h']:.0f})")
check(layout["root"]["right"] - layout["passive"]["right"] < 80,
      f"the passive column sits on the right edge ({layout['root']['right'] - layout['passive']['right']:.0f}px)")
check(layout["root"]["right"] - layout["active"]["right"] < 120,
      f"the active column sits next to it ({layout['root']['right'] - layout['active']['right']:.0f}px)")
check(not layout["columnsOverlap"], "the two slot columns do not overlap")
check(not layout["dashOverlap"], "the slot columns do not cover the dash button")
check(not layout["pauseOverlap"], "the slot columns do not cover the pause button")
check(not layout["activeOutside"] and not layout["passiveOutside"],
      "both slot columns stay inside the HUD bounds")
rt.screenshot(os.path.join(EVIDENCE, "portrait_combat_hud.png"))

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("PORTRAIT_DEGRADE_OK")
