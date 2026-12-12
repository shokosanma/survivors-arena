"""Task 010 sections 3 and 4a: the notices of the boss (prd.md 3.3, 4.3).

Two notices are checked here:

  * the boss intro notice (prd.md 3.3): after the boss arrives the player can
    read "没有时间限制" and "随阶段与时间变强", and the notice shows once
    per run,
  * the phase notice (prd.md 4.3): after a phase switch the notice tells the
    new number of berserk stacks, and the number is the one the boss really
    has.

The state comes from the Runtime State Contract of plan.md section 5:

  * `notices.bossIntro`: `visible`, `text`, `showCount`,
  * `notices.phaseNotice`: `visible`, `text`, `stacks`, `showCount`.

The same text is read from the DOM (`#vg-menu-<id>-outer .vg-notice-text`),
because the notice is what the player actually reads.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.abspath(os.path.join(HERE, "..", ".."))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check  # noqa: E402
from feedbackkit import Suite  # noqa: E402

suite = Suite(EVIDENCE)

MIN_READ_TIME = 3.0     # prd.md 3.3: the notice has to stay readable for 3s
RULES = ["没有时间限制", "随阶段与时间变强"]


def compact(text):
    """The text without the white spaces (the notices may be split up)."""
    return re.sub(r"\s+", "", text or "")


def read_notice(notice_id):
    """The notice of the runtime state and the same text from the DOM."""
    state = suite.notice(notice_id)
    dom = suite.notice_text(notice_id)
    return state or {}, dom or {}


def berserk_max_stacks():
    with open(os.path.join(PROJECT, "config", "director.json"), encoding="utf-8") as handle:
        config = json.load(handle)
    return config.get("berserk", {}).get("maxStacks", 3)


def freeze_the_player():
    """The player survives the observation (the boss hits hard)."""
    suite.rt.eval(
        "sceneTree.nodes.get('player').debugSetInvuln(999); return 'ok';"
    )


print("== the boss intro notice waits for the boss ==")
suite.reset()
suite.start_combat()
suite.quiet_field()
state, dom = read_notice("bossIntro")
check(state.get("showCount") == 0,
      f"the boss intro notice was not shown yet ({state})")
check(state.get("visible") is False, f"the boss intro notice is off ({state})")

print("== the boss arrives and its rules are on screen ==")
suite.summon_boss()
check(suite.boss() is not None, "the boss is on the field")
state, dom = read_notice("bossIntro")
check(state.get("visible") is True, f"the boss intro notice is on ({state})")
for phrase in RULES:
    check(phrase in compact(state.get("text", "")),
          f"the notice says {phrase} ({state.get('text')})")
check(dom.get("visible") is True, f"the notice is on the screen ({dom})")
for phrase in RULES:
    check(phrase in compact(dom.get("text", "")),
          f"the DOM shows {phrase} ({dom.get('text')})")
check(state.get("showCount") == 1, f"the notice showed once ({state})")
suite.dump("notice_boss_intro.json", {"state": state, "dom": dom})
suite.shot("notice_boss_intro.png")

print("== the boss intro notice stays readable for at least 3s (prd.md 3.3) ==")
freeze_the_player()
watch = suite.watch("没有时间限制", 6.0, 0.05, suite.notice_selector("bossIntro"))
blocks = watch.get("blocks") or []
longest = max((block["end"] - block["start"] for block in blocks), default=0.0)
check(longest >= MIN_READ_TIME,
      f"the notice was readable for {longest:.2f}s (at least {MIN_READ_TIME}s)")
suite.dump("notice_boss_intro_watch.json", watch)

print("== the boss intro notice does not come back (once per run) ==")
state, dom = read_notice("bossIntro")
check(state.get("showCount") == 1, f"the notice still showed once ({state})")
check(state.get("visible") is False, f"the notice faded out ({state})")

print("== phase 2 tells the player the new number of berserk stacks ==")
suite.reset()
suite.start_combat()
suite.quiet_field()
suite.summon_boss()
freeze_the_player()
suite.boss_hp_ratio(0.6)
state, dom = read_notice("phaseNotice")
boss = suite.boss()
check(state.get("visible") is True, f"the phase notice is on ({state})")
check(state.get("stacks") == boss.get("berserkStacks"),
      f"the notice shows the real stack count ({state.get('stacks')} vs {boss.get('berserkStacks')})")
check(state.get("stacks") == 1, f"phase 2 brings one stack ({state})")
check("狂暴×1" in compact(state.get("text", "")),
      f"the notice says 狂暴 ×1 ({state.get('text')})")
check("狂暴×1" in compact(dom.get("text", "")),
      f"the DOM says 狂暴 ×1 ({dom.get('text')})")
check(state.get("showCount") == 1, f"the notice showed once ({state})")
suite.dump("notice_phase_2.json", {"state": state, "dom": dom, "boss": boss})
suite.shot("notice_phase_2.png")

print("== phase 3 tells the player the new number of berserk stacks ==")
suite.tick(4.0)          # let the first notice fade out
suite.boss_hp_ratio(0.3)
state, dom = read_notice("phaseNotice")
boss = suite.boss()
check(state.get("visible") is True, f"the phase notice is on ({state})")
check(state.get("stacks") == boss.get("berserkStacks"),
      f"the notice shows the real stack count ({state.get('stacks')} vs {boss.get('berserkStacks')})")
check(state.get("stacks") == 2, f"phase 3 brings two stacks ({state})")
check("狂暴×2" in compact(state.get("text", "")),
      f"the notice says 狂暴 ×2 ({state.get('text')})")
check(state.get("showCount") == 2, f"the notice showed twice ({state})")
suite.dump("notice_phase_3.json", {"state": state, "dom": dom, "boss": boss})

print("== a jump over two phases shows one notice with the final count (Edge 6) ==")
suite.reset()
suite.start_combat()
suite.quiet_field()
suite.summon_boss()
freeze_the_player()
suite.boss_hp_ratio(0.3)
state, dom = read_notice("phaseNotice")
boss = suite.boss()
check(state.get("showCount") == 1, f"the notice showed once ({state})")
check(state.get("stacks") == 2, f"the notice shows the final stack count ({state})")
check(state.get("stacks") == boss.get("berserkStacks"),
      f"the notice shows the real stack count ({state.get('stacks')} vs {boss.get('berserkStacks')})")
check("狂暴×2" in compact(state.get("text", "")),
      f"the notice says 狂暴 ×2 ({state.get('text')})")
suite.dump("notice_phase_jump.json", {"state": state, "dom": dom, "boss": boss})

print("== the notice never shows more stacks than the cap (Edge 7) ==")
suite.reset()
suite.start_combat()
suite.quiet_field()
suite.summon_boss()
freeze_the_player()
suite.boss_elapsed(600)
boss = suite.boss()
max_stacks = berserk_max_stacks()
check(boss.get("berserkStacks") == max_stacks,
      f"the berserk is capped at {max_stacks} ({boss.get('berserkStacks')})")
suite.boss_hp_ratio(0.6)
state, dom = read_notice("phaseNotice")
check(state.get("stacks") is not None, f"the notice has a stack count ({state})")
check(state.get("stacks") <= max_stacks,
      f"the notice does not exceed the cap ({state.get('stacks')} <= {max_stacks})")
check(state.get("stacks") == boss.get("berserkStacks"),
      f"the notice shows the real stack count ({state.get('stacks')} vs {boss.get('berserkStacks')})")
suite.dump("notice_phase_capped.json", {"state": state, "dom": dom, "boss": boss})

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("NOTICES_OK")
