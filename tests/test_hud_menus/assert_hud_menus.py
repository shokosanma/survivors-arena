"""V11-V16, V25: HUD shell, title/pause/result menus, freeze and resume."""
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


def press(action, menu):
    """Press a menu button: assert the DOM contract, then run its action."""
    button = rt.menu_button(menu, action)
    check(button is not None, f"the {menu} menu has a [{action}] button")
    rt.press(menu, action)
    return button


def press_hud_pause():
    """Press the HUD pause button: assert the DOM contract, then toggle the pause."""
    button = rt.eval(
        'const b = document.querySelector("#hud-pause");'
        'return b ? {action: b.dataset.action, disabled: b.disabled} : null;'
    )
    check(button is not None, "the HUD has a pause button")
    check(button["action"] == "pauseToggle", "the HUD pause button is wired to pauseToggle")
    rt.eval('sceneTree.nodes.get("overlay").togglePause(); return "ok";')
    return button


rt.reset()

print("== V16 title screen ==")
title = dump("title.json", rt.state())
check(title["sceneState"] == "title", f"the run starts on the title screen ({title['sceneState']})")
check(not title["hud"]["visible"], "the HUD is hidden on the title screen")
check(not title["menu"]["visible"]["title"] is False, "the title menu is visible")
check(title["hud"]["timerText"] == "4:20", f"the countdown reads 4:20 ({title['hud']['timerText']})")
check(title["run"]["totalSeconds"] == 260, "the run length is 260 seconds")
canvas_bars = rt.eval(
    'const hp = sceneTree.nodes.get("hp_bar").container;'
    'const xp = sceneTree.nodes.get("xp_bar").container;'
    'return {hp: hp.visible, xp: xp.visible};'
)
check(canvas_bars["hp"] is False, "the canvas HP bar is hidden on the title screen")
check(canvas_bars["xp"] is False, "the canvas XP bar is hidden on the title screen")
rt.screenshot(os.path.join(EVIDENCE, "title.png"))

print("== V16 the title screen runs on a live world ==")
world = rt.eval(
    'return {'
    '  enemies: sceneTree.findByTag("enemy").length,'
    '  taggedNodes: [...sceneTree.nodes.values()].filter(n => (n.tags || []).includes("enemy")).length,'
    '  drift: (() => { const s = document.querySelector("#vg-menu-title-outer .vg-drift-strip");'
    '    return s ? getComputedStyle(s).animationName : null; })(),'
    '  canvasPainted: (() => { const c = document.querySelector("canvas");'
    '    return !!(c && c.width > 0 && c.height > 0); })()'
    "};"
)
check(title["arena"]["width"] == 2400 and title["arena"]["height"] == 1800,
      "the arena exists behind the title screen")
check(world["enemies"] == 0, f"no enemies on the title screen ({world['enemies']})")
check(world["taggedNodes"] == 0,
      f"no enemy-tagged nodes on the title screen ({world['taggedNodes']})")
check(world["canvasPainted"], "the game canvas is live behind the title screen")
check(world["drift"] == "vg-drift-scroll", f"the title background drifts ({world['drift']})")
check(title["player"]["hp"] == title["player"]["maxHp"], "the player takes no damage on the title screen")
rt.continue_frames(30)
still_title = rt.state()
check(still_title["player"]["hp"] == still_title["player"]["maxHp"],
      "the player still takes no damage while the title is up")

print("== V11 HUD shell ==")
press("startRun", "title")
rt.continue_frames(4)
hud = dump("hud.json", rt.state())
check(hud["sceneState"] == "combat", f"the run entered combat ({hud['sceneState']})")
check(hud["hud"]["visible"], "the HUD is visible during combat")
check(hud["hud"]["slotCount"] == 6, f"6 active skill slots ({hud['hud']['slotCount']})")
check(hud["hud"]["activeSlots"] == 6, f"6 active slots rendered ({hud['hud']['activeSlots']})")
check(hud["hud"]["passiveSlots"] == 6, f"6 passive slots rendered ({hud['hud']['passiveSlots']})")
dom = rt.eval(
    'return {'
    'timer: !!document.querySelector("#hud-timer-digits"),'
    'pause: !!document.querySelector("#hud-pause"),'
    'active: document.querySelectorAll("#hud-active-slots .hud-slot").length,'
    'passive: document.querySelectorAll("#hud-passive-slots .hud-slot").length'
    "};"
)
check(dom["timer"], "the countdown element exists")
check(dom["pause"], "the pause button exists")
check(dom["active"] == 6, f"6 active slot elements in the DOM ({dom['active']})")
check(dom["passive"] == 6, f"6 passive slot elements in the DOM ({dom['passive']})")
rt.screenshot(os.path.join(EVIDENCE, "combat.png"))

print("== V11 the slot rows are laid out, not stacked ==")
layout = dump("hud_layout.json", rt.eval(
    """
    const rect = (sel) => {
      const el = document.querySelector(sel);
      if (!el) return null;
      const b = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      return {x: b.x, y: b.y, w: b.width, h: b.height, right: b.right, bottom: b.bottom,
              position: s.position, display: s.display};
    };
    const overlap = (a, b) =>
      !(a.right <= b.x || b.right <= a.x || a.bottom <= b.y || b.bottom <= a.y);
    const root = rect('#hud-root');
    const active = rect('#hud-active-slots');
    const passive = rect('#hud-passive-slots');
    const dash = rect('#touch-dash');
    return {root, active, passive, dash,
            rowsOverlap: overlap(active, passive),
            dashOverlap: overlap(passive, dash),
            activeOutside: active.x < root.x || active.right > root.right
                            || active.y < root.y || active.bottom > root.bottom,
            passiveOutside: passive.x < root.x || passive.right > root.right
                            || passive.y < root.y || passive.bottom > root.bottom};
    """
))
check(layout["active"]["position"] == "absolute",
      f"the active slot row is positioned absolutely ({layout['active']['position']})")
check(layout["active"]["display"] == "flex",
      f"the active slot row is a flex row ({layout['active']['display']})")
check(layout["passive"]["position"] == "absolute",
      f"the passive slot row is positioned absolutely ({layout['passive']['position']})")
check(layout["active"]["w"] > layout["active"]["h"],
      f"the active slots run horizontally ({layout['active']['w']:.0f}x{layout['active']['h']:.0f})")
check(layout["passive"]["w"] > layout["passive"]["h"],
      f"the passive slots run horizontally ({layout['passive']['w']:.0f}x{layout['passive']['h']:.0f})")
check(layout["active"]["x"] - layout["root"]["x"] < 60,
      f"the active row sits on the left edge ({layout['active']['x'] - layout['root']['x']:.0f}px)")
check(layout["root"]["bottom"] - layout["active"]["bottom"] < 60,
      f"the active row sits on the bottom edge ({layout['root']['bottom'] - layout['active']['bottom']:.0f}px)")
check(layout["root"]["right"] - layout["passive"]["right"] < 80,
      f"the passive row sits on the right edge ({layout['root']['right'] - layout['passive']['right']:.0f}px)")
check(not layout["rowsOverlap"], "the active and passive rows do not overlap")
check(not layout["dashOverlap"], "the passive row does not cover the dash button")
check(not layout["activeOutside"] and not layout["passiveOutside"],
      "both slot rows stay inside the HUD bounds")

print("== V12 pause freezes the world ==")
rt.hold("move_right")
rt.continue_frames(30)
press_hud_pause()
frozen_before = dump("pause_before.json", {"player": rt.player(), "state": rt.state()})
check(frozen_before["state"]["sceneState"] == "paused", f"the pause menu opened ({frozen_before['state']['sceneState']})")
rt.continue_frames(60)
frozen_after = dump("pause_after.json", {"player": rt.player(), "state": rt.state()})
check(
    abs(frozen_after["player"]["x"] - frozen_before["player"]["x"]) < 0.01,
    "the player did not move while paused",
)
check(
    abs(frozen_after["state"]["run"]["remainingSeconds"] - frozen_before["state"]["run"]["remainingSeconds"]) < 0.01,
    "the countdown did not drift while paused",
)
rt.screenshot(os.path.join(EVIDENCE, "pause.png"))

print("== V13 resume restarts the countdown ==")
press("resume", "pause")
rt.continue_frames(60)
resumed = dump("resume.json", {"player": rt.player(), "state": rt.state()})
check(resumed["state"]["sceneState"] == "combat", f"the run resumed ({resumed['state']['sceneState']})")
moved = resumed["player"]["x"] - frozen_after["player"]["x"]
check(moved > 100, f"input works again after resuming ({moved:.1f}px)")
check(
    resumed["state"]["run"]["remainingSeconds"] < frozen_after["state"]["run"]["remainingSeconds"] - 0.5,
    "the countdown runs again after resuming",
)
rt.release("move_right")

print("== V25 an open overlay blocks the touch controls ==")
press_hud_pause()
rt.continue_frames(2)
check(rt.state()["sceneState"] == "paused", "the run is paused again")
touch_before = rt.player()
rt.touch_pointer(7, "pointerdown", 200, 300)
rt.touch_pointer(7, "pointermove", 260, 300)
rt.continue_frames(30)
touch_after = rt.player()
check(not rt.state()["touch"]["active"], "the stick stays inactive while a menu is open")
close_to(touch_after["x"], touch_before["x"], 0.01, "the stick does not move the player while a menu is open")
cooldown_before = touch_after["dashCooldownRemaining"]
rt.touch_pointer(8, "pointerdown", 700, 480, target="touch-dash")
rt.continue_frames(10)
check(rt.player()["dashCooldownRemaining"] == cooldown_before,
      "the dash button does not dash while a menu is open")
press("resume", "pause")
rt.continue_frames(2)

print("== V26 ESC toggles the pause menu ==")
rt.key("Escape")
rt.continue_frames(2)
check(rt.state()["sceneState"] == "paused", "ESC pauses the run")
rt.key("Escape")
rt.continue_frames(2)
check(rt.state()["sceneState"] == "combat", "ESC resumes the run")

print("== V27 losing focus pauses, the countdown resumes ==")
rt.eval('window.dispatchEvent(new Event("blur")); return "ok";')
rt.continue_frames(4)
check(rt.state()["sceneState"] == "paused", "losing the window focus pauses the run")
rt.eval('window.dispatchEvent(new Event("focus")); return "ok";')
rt.continue_frames(4)
countdown = rt.eval(
    'const el = document.getElementById("vg-resume-countdown");'
    "return el ? {display: el.style.display, text: el.textContent} : null;"
)
check(countdown is not None and countdown["display"] == "block",
      f"the resume countdown is shown ({countdown})")
rt.continue_frames(70)
check(rt.state()["sceneState"] == "paused", "the run stays paused during the countdown")
rt.continue_frames(200)
check(rt.state()["sceneState"] == "combat", "the run resumes after the countdown")

print("== V15 retreat settles the run ==")
press_hud_pause()
rt.continue_frames(2)
press("retreatResult", "pause")
rt.continue_frames(4)
result = dump("result.json", rt.state())
check(result["sceneState"] == "result", f"the run settled ({result['sceneState']})")
label = rt.eval(
    'const o = sceneTree.nodes.get("overlay");'
    'return o.runtimeState().resultStats ? o.runtimeState().resultStats.resultLabel : null;'
)
check(label == "撤退", f"the settlement is labelled as a retreat ({label})")
rt.screenshot(os.path.join(EVIDENCE, "result.png"))

press("backToTitle", "result")
rt.continue_frames(4)
back = dump("back_to_title.json", rt.state())
check(back["sceneState"] == "title", f"the game returned to the title ({back['sceneState']})")
check(not back["menu"]["visible"]["result"], "the settlement screen is closed")

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("HUD_MENUS_OK")
