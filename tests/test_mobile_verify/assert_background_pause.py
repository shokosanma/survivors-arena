"""PRD 3.1-3.3 + Edge 7/8/9: the background pause.

Losing the window (or the tab) pauses the run without a penalty, coming back
starts a three second countdown while the world stays frozen, and the
countdown is not stacked twice.

Both trigger paths are checked: the window blur/focus and the
`visibilitychange` with `document.hidden` (the real phone signal, D6).

Runtime state used (plan.md 3):
  scene_state / menu.visible / run.xp / player.hp   (already there)
  paused_by_blur                                     ("to be added")
DOM read: #vg-resume-countdown (display, text, how many of them there are).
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

COUNTDOWN_JS = """
const el = document.getElementById('vg-resume-countdown');
return el ? {display: el.style.display, text: el.textContent,
              count: document.querySelectorAll('#vg-resume-countdown').length} : null;
"""

print("== losing the window pauses the run without a penalty (3.2) ==")
suite.reset()
suite.start_combat()
before = suite.state()
rt.eval("window.dispatchEvent(new Event('blur')); return 'ok';")
rt.continue_frames(4)
paused = suite.dump("background_paused.json", suite.state())
check(paused["sceneState"] == "paused",
      "the run is paused (%s)" % paused["sceneState"])
check(paused.get("pausedByBlur") is True,
      "the run reports that the background paused it (pausedByBlur: %s)"
      % paused.get("pausedByBlur"))
check(paused["player"]["hp"] == before["player"]["hp"],
      "the player loses no hp (%s -> %s)" % (before["player"]["hp"], paused["player"]["hp"]))
check(paused["run"]["xp"] == before["run"]["xp"],
      "the player loses no xp (%s -> %s)" % (before["run"]["xp"], paused["run"]["xp"]))

print("== coming back starts the three second countdown (3.2) ==")
rt.eval("window.dispatchEvent(new Event('focus')); return 'ok';")
rt.continue_frames(2)
countdown = suite.dump("background_countdown.json", rt.eval(COUNTDOWN_JS))
check(countdown is not None, "the countdown element exists")
check(countdown["display"] == "block", "the countdown is shown (%s)" % countdown)
check(countdown["text"] == "3", "the countdown starts at 3 (%s)" % countdown["text"])
check(countdown["count"] == 1, "there is exactly one countdown (%s)" % countdown["count"])
suite.screenshot("background_countdown.png")

print("== the world is frozen during the countdown (3.2) ==")
frozen = rt.player()
suite.wait(1.2)
still = rt.player()
close_to(still["x"], frozen["x"], 0.01, "the player does not move during the countdown")
check(rt.state()["sceneState"] == "paused", "the run stays paused during the countdown")
countdown = rt.eval(COUNTDOWN_JS)
check(countdown["text"] == "2", "the countdown counts down (%s)" % countdown["text"])

print("== a second background event does not stack a second timer (Edge 7) ==")
rt.eval("window.dispatchEvent(new Event('blur')); return 'ok';")
rt.continue_frames(2)
stacked = suite.dump("background_stacked.json", rt.eval(COUNTDOWN_JS))
check(stacked["count"] == 1, "there is still exactly one countdown (%s)" % stacked["count"])
check(stacked["text"] == "2",
      "the countdown did not restart (%s)" % stacked["text"])
check(rt.state()["sceneState"] == "paused", "the run is still paused")

print("== the countdown ends and the run continues (3.2) ==")
suite.wait(2.4)
resumed = suite.dump("background_resumed.json", suite.state())
check(resumed["sceneState"] == "combat",
      "the run continues after the countdown (%s)" % resumed["sceneState"])
check(rt.eval(COUNTDOWN_JS)["display"] == "none", "the countdown is hidden again")

print("== the title screen does not open a pause menu (Edge 9) ==")
suite.reset()
title = suite.state()
check(title["sceneState"] == "title", "the game is on the title screen")
rt.eval("window.dispatchEvent(new Event('blur')); return 'ok';")
rt.continue_frames(4)
after_blur = suite.dump("background_title.json", suite.state())
check(after_blur["sceneState"] == "title",
      "the title screen stays the title screen (%s)" % after_blur["sceneState"])
check(not after_blur["menu"]["visible"].get("pause"),
      "no pause menu opens on the title screen (%s)" % after_blur["menu"]["visible"])
check(rt.eval(COUNTDOWN_JS) is None or rt.eval(COUNTDOWN_JS)["display"] == "none",
      "no countdown starts on the title screen")

print("== the visibilitychange path pauses the run too (D6) ==")
suite.reset()
suite.start_combat()
rt.eval(
    "Object.defineProperty(document, 'hidden', {value: true, configurable: true});"
    "document.dispatchEvent(new Event('visibilitychange', {bubbles: true}));"
    "return 'ok';"
)
rt.continue_frames(4)
hidden = suite.dump("background_visibility.json", suite.state())
check(hidden["sceneState"] == "paused",
      "a hidden document pauses the run (%s)" % hidden["sceneState"])
check(hidden.get("pausedByBlur") is True,
      "the run reports that the background paused it (pausedByBlur: %s)"
      % hidden.get("pausedByBlur"))
rt.eval(
    "Object.defineProperty(document, 'hidden', {value: false, configurable: true});"
    "document.dispatchEvent(new Event('visibilitychange', {bubbles: true}));"
    "return 'ok';"
)
rt.continue_frames(2)
visible = suite.dump("background_visibility_countdown.json", rt.eval(COUNTDOWN_JS))
check(visible is not None and visible["display"] == "block",
      "a visible document starts the countdown (%s)" % visible)
check(visible["text"] == "3", "the countdown starts at 3 (%s)" % visible["text"])
# The stub is removed again, so the page keeps its own `document.hidden`.
rt.eval("delete document.hidden; return 'ok';")

errors = rt.console_errors()
check(not errors, "the console has no errors (%s)" % errors)
print("BACKGROUND_PAUSE_OK")
