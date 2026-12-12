"""Task 010 section 7: the title screen (prd.md 7.3).

The acceptance points of prd.md 7.3:

  * the title screen shows "4:20" and "横屏推荐",
  * the number is the one of `config/director.json -> boss.startSeconds` and
    not a constant of the code (Edge 14).

The DOM contract of plan.md section 5 is used:

  * `#vg-title-info #vg-title-duration`,
  * `#vg-title-info #vg-title-orientation`.

Terminal State 4 of prd.md: the two lines stay on the screen after a run
ended and the player is back on the title screen.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.abspath(os.path.join(HERE, "..", ".."))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check  # noqa: E402
from feedbackkit import Suite  # noqa: E402

suite = Suite(EVIDENCE)


def format_clock(seconds):
    """The m:ss of the plan (`scripts/resultText.js -> formatClock`)."""
    total = int(seconds)
    return "%d:%02d" % (total // 60, total % 60)


def boss_start_seconds():
    with open(os.path.join(PROJECT, "config", "director.json"), encoding="utf-8") as handle:
        config = json.load(handle)
    return config.get("boss", {}).get("startSeconds")


print("== the title screen explains the length of a run ==")
suite.reset()
suite.rt.continue_frames(4)
start_seconds = boss_start_seconds()
check(start_seconds is not None, f"the config has a boss start time ({start_seconds})")
expected = format_clock(start_seconds)
info = suite.title_info()
check(info.get("duration") is not None,
      f"the title has the duration line ({info})")
check(expected in (info.get("duration") or ""),
      f"the duration line shows {expected} ({info.get('duration')})")
check(info.get("durationVisible") is True,
      f"the duration line is on the screen ({info})")
suite.dump("title_info.json", info)
suite.shot("title_info.png")

print("== the title screen recommends the landscape ==")
orientation = info.get("orientation") or ""
check(orientation != "", f"the title has the orientation line ({info})")
check("横屏推荐" in orientation or ("横屏" in orientation and "推荐" in orientation),
      f"the orientation line recommends the landscape ({orientation})")
check(info.get("orientationVisible") is True,
      f"the orientation line is on the screen ({info})")

print("== the title screen tells how long a run usually takes ==")
panel_text = info.get("text") or ""
check("分钟" in panel_text,
      f"the title mentions the length of a run in minutes ({panel_text})")

print("== the two lines stay on the screen after a run (Terminal 4) ==")
suite.start_combat()
suite.quiet_field()
suite.back_to_title()
suite.rt.continue_frames(3)
info = suite.title_info()
check(info.get("durationVisible") is True,
      f"the duration line is still on the screen ({info})")
check(info.get("orientationVisible") is True,
      f"the orientation line is still on the screen ({info})")
check(expected in (info.get("duration") or ""),
      f"the duration line still shows {expected} ({info.get('duration')})")
suite.dump("title_info_after_run.json", info)
suite.shot("title_info_after_run.png")

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("TITLE_INFO_OK")
