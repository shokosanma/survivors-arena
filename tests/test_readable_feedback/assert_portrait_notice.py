"""Task 010 section 5: the rules of the portrait degraded mode (prd.md 5.3).

The acceptance point of prd.md 5.3:

  * after the portrait degraded mode starts the player can read that the
    view is wider and that the density of the monsters is lower.

The state comes from the Runtime State Contract of plan.md section 5,
`notices.portraitNotice`: `visible`, `text`, `showCount`.  The same text is
read from the DOM, because the notice is what the player reads.

Edge 13 of prd.md: the notice may not be hidden by the portrait mask, so the
mask has to be closed while the notice is on the screen.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check  # noqa: E402
from feedbackkit import Suite  # noqa: E402

suite = Suite(EVIDENCE)

RULES = ["视野已放大", "敌人密度已下调"]
PORTRAIT = (390, 844)
LANDSCAPE = (844, 390)


def menu_visible(menu_id):
    """Is the menu on the screen right now?"""
    state = suite.rt.state()
    return ((state.get("menu") or {}).get("visible") or {}).get(menu_id)


print("== in the landscape there is no portrait notice ==")
suite.reset()
suite.rt.continue_frames(4)
state = suite.notice("portraitNotice")
check(state.get("showCount") == 0,
      f"the portrait notice was not shown ({state})")
check(state.get("visible") is False, f"the portrait notice is off ({state})")

print("== the portrait mask asks before the degraded mode ==")
suite.set_viewport(*PORTRAIT)
suite.rt.continue_frames(6)
check(menu_visible("portrait") is True, "the portrait mask is on the screen")
suite.shot("portrait_mask.png")

print("== the degraded mode tells the player the two rules ==")
button = suite.rt.menu_button("portrait", "enterPortraitDegraded")
check(button is not None, f"the mask has the degraded mode button ({button})")
suite.rt.press("portrait", "enterPortraitDegraded")
suite.rt.continue_frames(4)
state = suite.notice("portraitNotice")
dom = suite.notice_text("portraitNotice")
check(state.get("visible") is True, f"the portrait notice is on ({state})")
for phrase in RULES:
    check(phrase in (state.get("text") or ""),
          f"the notice says {phrase} ({state.get('text')})")
for phrase in RULES:
    check(phrase in (dom.get("text") or ""),
          f"the DOM shows {phrase} ({dom.get('text')})")
check(state.get("showCount") == 1, f"the notice showed once ({state})")
suite.dump("portrait_notice.json", {"state": state, "dom": dom})
suite.shot("portrait_notice.png")

print("== the notice is not hidden by the mask (Edge 13) ==")
check(menu_visible("portrait") is False, "the mask is closed")
check(menu_visible("pause") is False, "no pause panel is left behind")

print("== the landscape comes back ==")
suite.set_viewport(*LANDSCAPE)
suite.rt.continue_frames(6)
state = suite.rt.state()
check(state.get("orientationMode") == "landscape",
      f"the landscape layout is back ({state.get('orientationMode')})")

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("PORTRAIT_NOTICE_OK")
