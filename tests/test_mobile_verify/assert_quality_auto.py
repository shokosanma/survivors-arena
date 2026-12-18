"""PRD 5.1-5.3 + Edge 13/14/15: the automatic quality downgrade.

Three seconds below 24fps drop the tier by one step, the player is told, the
tier never goes back up on its own, a locked tier is never touched and the
gameplay numbers are the same before and after the downgrade.

Runtime state used (plan.md 3):
  quality_tier / quality_effective_tier / quality_locked / quality_params /
  quality.auto_downgrades                      (already there)
  fps_threshold / sample_seconds / low_seconds / forced_fps / banner_text
                                                ("to be added" on QualityManager)
DOM read: #vg-quality-banner (display, text).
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

BANNER_JS = """
const el = document.getElementById('vg-quality-banner');
return el ? {display: el.style.display, text: el.textContent} : null;
"""


def force_fps(fps):
    """Inject the frame rate the quality manager samples (D4 debug hook)."""
    result = rt.eval(
        "const q = sceneTree.nodes.get('quality_manager');"
        "if (typeof q.debugForceFps !== 'function') return 'NO_HOOK';"
        "q.debugForceFps(%s);"
        "return 'ok';" % ("null" if fps is None else float(fps))
    )
    check(result == "ok",
          "the quality manager has the low frame rate hook (debugForceFps: %s)" % result)
    return result


def gameplay():
    """The numbers a quality tier must never touch."""
    state = rt.state()
    build = state["build"]
    return {
        "platformCap": state["director"]["platformCap"],
        "spawnRateScale": state["director"]["spawnRateScale"],
        "cap": state["director"]["cap"],
        "phaseCap": state["director"]["phaseCap"],
        "difficultyCap": state["director"]["difficultyCap"],
        "damageBonus": build.get("damageBonus"),
        "critChance": build.get("critChance"),
        "critMultiplier": build.get("critMultiplier"),
        "moveSpeedMultiplier": build.get("moveSpeedMultiplier"),
    }


print("== the automatic tier starts at the high one (5.1) ==")
suite.reset()
suite.start_combat()
rt.eval("sceneTree.nodes.get('game_manager').setQualityTier('auto'); return 'ok';")
rt.continue_frames(2)
start = suite.dump("quality_start.json", {"state": suite.state(), "quality": suite.quality()})
check(start["state"]["qualityTier"] == "auto",
      "the tier is on automatic (%s)" % start["state"]["qualityTier"])
check(start["state"]["qualityEffectiveTier"] == "high",
      "the automatic tier starts high (%s)" % start["state"]["qualityEffectiveTier"])
check(start["state"]["qualityLocked"] is False,
      "the automatic tier is not locked (%s)" % start["state"]["qualityLocked"])
check(start["quality"].get("fpsThreshold") == 24,
      "the frame rate threshold is 24 (%s)" % start["quality"].get("fpsThreshold"))
check(start["quality"].get("sampleSeconds") == 3,
      "the sample window is 3 seconds (%s)" % start["quality"].get("sampleSeconds"))

print("== three low seconds drop exactly one tier (5.2) ==")
before = gameplay()
force_fps(10)
suite.wait(2.4)
early = suite.dump("quality_early.json", {"state": suite.state(), "quality": suite.quality()})
check(early["state"]["qualityEffectiveTier"] == "high",
      "two seconds of low frames are not enough (%s)" % early["state"]["qualityEffectiveTier"])
check(early["state"]["quality"]["autoDowngrades"] == 0,
      "no downgrade yet (%s)" % early["state"]["quality"]["autoDowngrades"])
low_seconds = early["quality"].get("lowSeconds")
check(low_seconds is not None,
      "the quality manager reports the low seconds counter (lowSeconds: %s)" % low_seconds)
if low_seconds is not None:
    check(low_seconds >= 1,
          "the low seconds counter counts the low windows (%s)" % low_seconds)

downgraded = suite.wait_until(
    "sceneTree.nodes.get('game_manager').runtimeState().qualityEffectiveTier !== 'high'", 4.0)
check(downgraded, "the tier went down after three low seconds")
after = suite.dump("quality_downgraded.json", {"state": suite.state(), "quality": suite.quality()})
check(after["state"]["qualityEffectiveTier"] == "medium",
      "the tier dropped one step to medium (%s)" % after["state"]["qualityEffectiveTier"])
check(after["state"]["quality"]["autoDowngrades"] == 1,
      "exactly one downgrade happened (%s)" % after["state"]["quality"]["autoDowngrades"])
check(after["quality"].get("forcedFps") == 10,
      "the forced frame rate is reported (%s)" % after["quality"].get("forcedFps"))
banner = suite.dump("quality_banner.json", rt.eval(BANNER_JS))
suite.screenshot("quality_banner.png")
check(banner is not None and banner["display"] == "block",
      "the downgrade banner is shown (%s)" % banner)
check(banner is not None and "画质已降至" in banner["text"],
      "the banner names the new tier (%s)" % (banner or {}).get("text"))
banner_text = after["quality"].get("bannerText")
check(banner_text is not None,
      "the quality manager reports the banner text (bannerText: %s)" % banner_text)
if banner_text is not None:
    check("画质已降至" in banner_text,
          "the reported banner names the new tier (%s)" % banner_text)

print("== the downgrade only touches the presentation (5.2) ==")
now = gameplay()
for key in before:
    check(now[key] == before[key],
          "the gameplay number %s did not change (%s -> %s)" % (key, before[key], now[key]))
check(after["state"]["qualityParams"] != start["state"]["qualityParams"],
      "the presentation did change (%s -> %s)"
      % (start["state"]["qualityParams"], after["state"]["qualityParams"]))

print("== the tier never goes back up on its own (Edge 13) ==")
force_fps(60)
suite.wait(4.0)
recovered = suite.dump("quality_recovered.json", suite.state())
check(recovered["qualityEffectiveTier"] == "medium",
      "a good frame rate does not raise the tier (%s)" % recovered["qualityEffectiveTier"])
check(recovered["quality"]["autoDowngrades"] == 1,
      "no second downgrade happened (%s)" % recovered["quality"]["autoDowngrades"])

print("== a locked tier is never touched (Edge 15) ==")
rt.eval("sceneTree.nodes.get('game_manager').setQualityTier('low'); return 'ok';")
rt.continue_frames(2)
locked = suite.dump("quality_locked.json", suite.state())
check(locked["qualityLocked"] is True, "the tier is locked (%s)" % locked["qualityLocked"])
check(locked["qualityEffectiveTier"] == "low",
      "the locked tier is the low one (%s)" % locked["qualityEffectiveTier"])
force_fps(10)
suite.wait(4.0)
still_locked = suite.dump("quality_still_locked.json", suite.state())
check(still_locked["qualityEffectiveTier"] == "low",
      "a locked tier survives the low frames (%s)" % still_locked["qualityEffectiveTier"])
check(still_locked["quality"]["autoDowngrades"] == 0,
      "a locked tier does not downgrade (%s)" % still_locked["quality"]["autoDowngrades"])

print("== the lowest tier does not go lower (Edge 14) ==")
rt.eval("sceneTree.nodes.get('game_manager').setQualityTier('auto'); return 'ok';")
rt.continue_frames(2)
force_fps(10)
bottom = suite.wait_until(
    "sceneTree.nodes.get('game_manager').runtimeState().qualityEffectiveTier === 'low'", 12.0)
check(bottom, "the tier walked down to the low one")
suite.wait(4.0)
floor = suite.dump("quality_floor.json", suite.state())
check(floor["qualityEffectiveTier"] == "low",
      "the tier stays at the low one (%s)" % floor["qualityEffectiveTier"])
check(floor["quality"]["autoDowngrades"] <= 2,
      "the downgrade counter stops at the maximum (%s)" % floor["quality"]["autoDowngrades"])

errors = rt.console_errors()
check(not errors, "the console has no errors (%s)" % errors)

# The tier lives in the browser storage: put the default back.
rt.eval("sceneTree.nodes.get('game_manager').setQualityTier('auto'); return 'ok';")
print("QUALITY_AUTO_OK")
