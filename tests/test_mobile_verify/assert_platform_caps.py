"""PRD 4.1-4.3 + Edge 10/11/12: the on screen caps.

The platform decides how much is on screen (never a judgement), the difficulty
adds its own budget, the boss phase keeps ordinary monsters and minions in
separate budgets, and a full field stops the director instead of queueing a
backlog.

Runtime state used (plan.md 3, all "already there"):
  director.platform / platform_cap / spawn_rate_scale / cap / phase_cap /
  difficulty_cap / difficulty_tier / boss_ordinary_cap / minion_cap /
  ordinary_count / summoned_count / enemy_count / spawned_total /
  boss_drops_blocked / phase
  progression.orb_count / progression.orb_cap   ("to be added" on game_manager)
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

SET_TOUCH = """
Object.defineProperty(navigator, 'maxTouchPoints', {value: %d, configurable: true});
return true;
"""


def force_platform(touch_points, expected):
    """Switch the platform bucket and make sure it really changed."""
    rt.eval(SET_TOUCH % touch_points)
    rt.continue_frames(3)
    platform = rt.state()["director"]["platform"]
    check(platform == expected,
          "the platform is %s (the browser reports maxTouchPoints=%d -> %s)"
          % (expected, touch_points, platform))
    return platform


def director():
    return rt.state()["director"]


print("== the mobile budget (4.2) ==")
suite.reset()
# The difficulty lives in the browser storage: start from the default tier,
# so a previous suite cannot change the numbers below.
rt.eval("sceneTree.nodes.get('game_manager').setDifficultyTier('normal'); return 'ok';")
suite.start_combat()
force_platform(5, "mobile")
mobile = suite.dump("caps_mobile.json", director())
check(mobile["platformCap"] == 60,
      "the mobile cap is 60 (%s)" % mobile["platformCap"])
close_to(mobile["spawnRateScale"], 1.0, 1e-6,
         "the mobile spawn rate is the normal one (%s)" % mobile["spawnRateScale"])

print("== the desktop budget (4.2) ==")
force_platform(0, "desktop")
desktop = suite.dump("caps_desktop.json", director())
check(desktop["platformCap"] == 90,
      "the desktop cap is 90 (%s)" % desktop["platformCap"])
close_to(desktop["spawnRateScale"], 1.0, 1e-6,
         "the desktop spawn rate is the normal one (%s)" % desktop["spawnRateScale"])

print("== the sandbox difficulty budget (4.2) ==")
suite.reset()
rt.eval("sceneTree.nodes.get('game_manager').setDifficultyTier('easy'); return 'ok';")
suite.start_combat()
force_platform(5, "mobile")
easy_mobile = suite.dump("caps_easy_mobile.json", director())
check(easy_mobile["difficultyTier"] == "easy",
      "the run uses the sandbox tier (%s)" % easy_mobile["difficultyTier"])
check(easy_mobile["difficultyCap"] == 40,
      "the mobile sandbox budget is 40 (%s)" % easy_mobile["difficultyCap"])
force_platform(0, "desktop")
easy_desktop = suite.dump("caps_easy_desktop.json", director())
check(easy_desktop["difficultyCap"] == 60,
      "the desktop sandbox budget is 60 (%s)" % easy_desktop["difficultyCap"])

print("== the boss phase keeps two budgets apart (4.3, Edge 12) ==")
rt.eval("sceneTree.nodes.get('wave_director').debugSetPhase('boss'); return 'ok';")
rt.continue_frames(4)
force_platform(5, "mobile")
boss_mobile = suite.dump("caps_boss_mobile.json", director())
check(boss_mobile["phase"] == "boss", "the run is in the boss phase (%s)" % boss_mobile["phase"])
check(boss_mobile["bossOrdinaryCap"] == 16,
      "the mobile boss budget for ordinary monsters is 16 (%s)" % boss_mobile["bossOrdinaryCap"])
check(boss_mobile["minionCap"] == 4,
      "the mobile boss budget for the minions is 4 (%s)" % boss_mobile["minionCap"])
force_platform(0, "desktop")
boss_desktop = suite.dump("caps_boss_desktop.json", director())
check(boss_desktop["bossOrdinaryCap"] == 24,
      "the desktop boss budget for ordinary monsters is 24 (%s)" % boss_desktop["bossOrdinaryCap"])
check(boss_desktop["minionCap"] == 6,
      "the desktop boss budget for the minions is 6 (%s)" % boss_desktop["minionCap"])

print("== the boss phase blocks the experience drops (Edge 12) ==")
# The boss walks in before the drops are blocked, so the flag is waited for
# instead of guessed with a fixed number of frames.
blocked = suite.wait_until(
    "sceneTree.nodes.get('wave_director').runtimeState().bossDropsBlocked", 8.0)
check(blocked, "the boss arrived and the experience drops are blocked")
before_orbs = suite.dump("boss_orbs_before.json", suite.state())
check(before_orbs["director"]["bossDropsBlocked"] is True,
      "the boss phase blocks the experience drops (%s)"
      % before_orbs["director"]["bossDropsBlocked"])
orbs_before = len(before_orbs["xp_orbs"])
suite.wait(2.0)
after_orbs = suite.dump("boss_orbs_after.json", suite.state())
check(len(after_orbs["xp_orbs"]) <= orbs_before,
      "no new experience orb appears in the boss phase (%d -> %d)"
      % (orbs_before, len(after_orbs["xp_orbs"])))
progression = after_orbs.get("progression")
check(progression is not None and "orbCount" in progression,
      "the run reports the orb counter (progression: %s)" % progression)
if progression:
    check(progression["orbCount"] <= orbs_before,
          "the orb counter does not grow in the boss phase (%s)" % progression["orbCount"])
    check(progression.get("orbCap", 0) > 0,
          "the orb cap is published (%s)" % progression.get("orbCap"))

print("== a full field stops the director, it does not queue (Edge 10) ==")
suite.reset()
# The platform is read while the fight runs: on the title screen the world
# is paused (the title menu pauses it), so nothing refreshes the platform
# budget there. Every other section of this file starts the fight first.
suite.start_combat()
force_platform(5, "mobile")
filled = suite.dump("caps_full_field.json", rt.eval("""
const d = sceneTree.nodes.get('wave_director');
d.debugClearField();
const state = d.runtimeState();
const cap = state.cap;
for (let i = 0; i < cap; i++) {
  await d.debugSpawn('dust_wisp', 200 + (i % 8) * 60, 160 + Math.floor(i / 8) * 60);
}
const after = d.runtimeState();
return {cap, ordinaryCount: after.ordinaryCount, spawnedTotal: after.spawnedTotal};
"""))
check(filled["ordinaryCount"] == filled["cap"],
      "the field is full (%s of %s)" % (filled["ordinaryCount"], filled["cap"]))
suite.wait(5.0)
full = suite.dump("caps_full_field_after.json", director())
check(full["ordinaryCount"] <= full["cap"],
      "the field never grows past the cap (%s of %s)" % (full["ordinaryCount"], full["cap"]))
check(full["spawnedTotal"] == filled["spawnedTotal"],
      "the director spawned nothing more (%s -> %s)"
      % (filled["spawnedTotal"], full["spawnedTotal"]))

print("== the degraded portrait budget is a posture, not a quality tier (Edge 11) ==")
# The phone is upright: the orientation hook replaces the answer of
# `_isPortrait()` (the headless browser cannot be rotated). Without it the
# letterbox re-layout would look like a rotation back to landscape and the
# degraded mode would switch itself off again.
rt.eval("window.__vibegameForceOrientation('portrait'); return 'ok';")
rt.eval("sceneTree.nodes.get('game_manager').enterPortraitDegraded(); return 'ok';")
rt.continue_frames(6)
portrait = suite.dump("caps_portrait.json", suite.state())
check(portrait["orientationMode"] == "portraitDegraded",
      "the run is in the degraded mode (%s)" % portrait["orientationMode"])
check(portrait["director"]["platform"] == "portraitDegraded",
      "the platform bucket is the degraded one (%s)" % portrait["director"]["platform"])
check(portrait["director"]["platformCap"] == 40,
      "the degraded cap is 40 (%s)" % portrait["director"]["platformCap"])
close_to(portrait["director"]["spawnRateScale"], 0.8, 1e-6,
         "the degraded spawn rate is 0.8 (%s)" % portrait["director"]["spawnRateScale"])

# The difficulty choice lives in the browser storage: put it back, so the
# next suite starts on the default tier.
rt.eval("sceneTree.nodes.get('game_manager').setDifficultyTier('normal'); return 'ok';")
rt.eval("window.__vibegameForceOrientation(null); return 'ok';")
rt.eval("Object.defineProperty(navigator, 'maxTouchPoints', {value: 0, configurable: true});"
        "return 'ok';")

errors = rt.console_errors()
check(not errors, "the console has no errors (%s)" % errors)
print("PLATFORM_CAPS_OK")
