"""PRD 8: the title screen really lets the player pick difficulty / skill / quality.

The three entry buttons of the title screen open a sub panel; every button in
that sub panel has to answer a **real click**. The old automation called
`overlay._handleAction(...)` directly, which runs the handler *without* the
button - so a button without a listener still looked like it worked. That is
exactly the bug the player reported on a phone: the sub panel buttons do
nothing.

Every click in this file is a real DOM click (`el.click()` with the runtime
clock's `dispatching` flag raised, so the capture phase blocker of the runtime
lets the event through). The runtime clock keeps running, so the state after a
click is observed the same way as in a real game.

Runtime state: `game_manager.difficulty.tier`, `game_manager.starterSkill`,
`game_manager.qualityTier`, `game_manager.build.skills` / `build.starterSkill`
and the overlay's `difficultyPanelOpen` / `starterSkillPanelOpen` /
`qualityPanelOpen` (all of them exist today, see plan.md 3).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import check, fail  # noqa: E402
from mobilekit import Suite  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
suite = Suite(EVIDENCE)
rt = suite.rt

TITLE = "#vg-menu-title-outer"

ENTRY_JS = """
const entryText = (action) => {
  const button = document.querySelector(
    '#vg-menu-title-outer button[data-action="' + action + '"]');
  return button ? (button.textContent || '').trim() : null;
};
const panelState = (cls) => {
  const panel = document.querySelector('#vg-menu-title-outer ' + cls);
  if (!panel) return null;
  const list = panel.parentElement?.querySelector('.vg-menu-list');
  return {display: getComputedStyle(panel).display,
          listDisplay: list ? getComputedStyle(list).display : null};
};
"""


def entry_text(action):
    return rt.eval(ENTRY_JS + "\nreturn entryText(%r);" % action)


def panel_state(cls):
    return rt.eval(ENTRY_JS + "\nreturn panelState(%r);" % cls)


def click(selector, note, shot):
    """A real DOM click, with a screenshot before and after it."""
    suite.screenshot("%s_before.png" % shot)
    result = rt.real_click(selector)
    check(result == "clicked", "the button %s exists and was clicked (%s)" % (selector, result))
    rt.continue_frames(2)
    suite.screenshot("%s_after.png" % shot)
    suite.mark(note, {"selector": selector, "result": result})
    return result


print("== the title screen offers the three entries ==")
suite.reset()
initial = suite.dump("menu_click_initial.json", rt.eval("""
const manager = sceneTree.nodes.get('game_manager');
return {difficulty: manager.getDifficultyTier(),
        starter: manager.getStarterSkillSelection(),
        quality: manager.getQualityTier()};
"""))

for action in ("openDifficulty", "openStarterSkill", "openQuality"):
    exists = rt.eval(
        "return !!document.querySelector('#vg-menu-title-outer button[data-action=\"%s\"]');" % action
    )
    check(exists, "the title screen has a [%s] entry" % action)

print("== the difficulty really changes (PRD 8) ==")
before_difficulty = entry_text("openDifficulty")
click("%s button[data-action=\"openDifficulty\"]" % TITLE, "difficulty.open", "menu_click_difficulty")
opened = panel_state(".vg-difficulty-panel")
check(opened is not None and opened["display"] != "none",
      "the difficulty panel is open after the click (%s)" % opened)
check(rt.eval("return sceneTree.nodes.get('overlay').runtimeState().difficultyPanelOpen;"),
      "the overlay reports the difficulty panel as open")
click("%s .vg-difficulty-panel button[data-action=\"difficulty:easy\"]" % TITLE,
      "difficulty.easy", "menu_click_difficulty_selected")
after_difficulty = entry_text("openDifficulty")
check(after_difficulty is not None and "行沙" in after_difficulty,
      "the title entry shows the picked tier (%s -> %s)" % (before_difficulty, after_difficulty))
check(rt.eval("return sceneTree.nodes.get('game_manager').getDifficultyTier();") == "easy",
      "the game manager took the tier")
click("%s .vg-difficulty-panel button[data-action=\"closeDifficulty\"]" % TITLE,
      "difficulty.back", "menu_click_difficulty_back")
closed = panel_state(".vg-difficulty-panel")
check(closed is not None and closed["display"] == "none",
      "the back button closes the difficulty panel (%s)" % closed)

print("== the starter skill really changes (PRD 8) ==")
before_starter = entry_text("openStarterSkill")
click("%s button[data-action=\"openStarterSkill\"]" % TITLE, "starter.open", "menu_click_starter")
opened = panel_state(".vg-starter-panel")
check(opened is not None and opened["display"] != "none",
      "the starter skill panel is open after the click (%s)" % opened)
click("%s .vg-starter-panel button[data-action=\"starterSkill:frost_nova\"]" % TITLE,
      "starter.frost_nova", "menu_click_starter_selected")
after_starter = entry_text("openStarterSkill")
check(after_starter is not None and "冰封新星" in after_starter,
      "the title entry shows the picked skill (%s -> %s)" % (before_starter, after_starter))
check(rt.eval("return sceneTree.nodes.get('game_manager').getStarterSkillSelection();") == "frost_nova",
      "the game manager took the skill")
click("%s .vg-starter-panel button[data-action=\"closeStarterSkill\"]" % TITLE,
      "starter.back", "menu_click_starter_back")
closed = panel_state(".vg-starter-panel")
check(closed is not None and closed["display"] == "none",
      "the back button closes the starter skill panel (%s)" % closed)

print("== the quality tier really changes (PRD 8) ==")
before_quality = entry_text("openQuality")
click("%s button[data-action=\"openQuality\"]" % TITLE, "quality.open", "menu_click_quality")
opened = panel_state(".vg-quality-panel")
check(opened is not None and opened["display"] != "none",
      "the quality panel is open after the click (%s)" % opened)
click("%s .vg-quality-panel button[data-action=\"quality:medium\"]" % TITLE,
      "quality.medium", "menu_click_quality_selected")
after_quality = entry_text("openQuality")
check(after_quality is not None and "中" in after_quality,
      "the title entry shows the picked tier (%s -> %s)" % (before_quality, after_quality))
check(rt.eval("return sceneTree.nodes.get('quality_manager').runtimeState().tier;") == "medium",
      "the quality manager took the tier")
click("%s .vg-quality-panel button[data-action=\"closeQuality\"]" % TITLE,
      "quality.back", "menu_click_quality_back")
closed = panel_state(".vg-quality-panel")
check(closed is not None and closed["display"] == "none",
      "the back button closes the quality panel (%s)" % closed)

print("== the choices reach the next run (PRD 8, Edge 23) ==")
click("%s button[data-action=\"startRun\"]" % TITLE, "startRun", "menu_click_start_run")
rt.continue_frames(6)
state = suite.dump("menu_click_run.json", suite.state())
check(state["sceneState"] == "combat", "the run started (%s)" % state["sceneState"])
check(state["difficulty"]["tier"] == "easy",
      "the run uses the picked difficulty (%s)" % state["difficulty"]["tier"])
check(state["starterSkill"]["resolved"] == "frost_nova",
      "the run uses the picked starter skill (%s)" % state["starterSkill"]["resolved"])
check(state["qualityTier"] == "medium",
      "the run uses the picked quality tier (%s)" % state["qualityTier"])
check(state["build"]["starterSkill"] == "frost_nova",
      "the build starts with the picked skill (%s)" % state["build"]["starterSkill"])
check(state["build"]["skills"].get("frost_nova") == 1,
      "the picked skill starts at level 1 (%s)" % state["build"]["skills"].get("frost_nova"))

print("== the choices are put back (the choice is stored) ==")
rt.eval("""
const manager = sceneTree.nodes.get('game_manager');
manager.setDifficultyTier(%r);
manager.setStarterSkillSelection(%r);
manager.setQualityTier(%r);
return 'restored';
""" % (initial["difficulty"], initial["starter"], initial["quality"]))
after_restore = rt.eval("""
const manager = sceneTree.nodes.get('game_manager');
return {difficulty: manager.getDifficultyTier(),
        starter: manager.getStarterSkillSelection(),
        quality: manager.getQualityTier()};
""")
check(after_restore == initial,
      "the stored choices are back to their original value (%s -> %s)" % (initial, after_restore))

errors = rt.console_errors()
check(not errors, "the console has no errors (%s)" % errors)
print("MENU_CLICK_OK")
