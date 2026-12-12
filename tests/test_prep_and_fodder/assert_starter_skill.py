"""Task 009 section 6: the starter skill of the run.

Covers plan.md section 6.2, rows 28-32:

  * the chosen skill starts at Lv1 and every other skill stays at 0
    (prd.md 6.3),
  * the starter skill does not use one of the three-choice upgrades
    (prd.md 6.2, Edge 7),
  * the random option draws with the seed of the run, so the same seed draws
    the same skill (prd.md 6.3, Edge 6),
  * the settlement shows the tier of the run and the skill that was really
    drawn (prd.md 6.2, Terminal States).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check  # noqa: E402
from prepkit import SKILL_IDS, Suite  # noqa: E402

suite = Suite(EVIDENCE)

# The names of the six active skills (config/skills.json).
SKILL_LABELS = {
    "returning_blades": "回旋刃",
    "chain_lightning": "链式闪电",
    "scorching_field": "灼热领域",
    "stinger_swarm": "追猎蜂群",
    "frost_nova": "冰封新星",
    "blood_scythe": "血镰",
}


def invested_levels(build):
    total = 0
    for levels in (build.get("skills") or {}).values():
        total += int(levels)
    for levels in (build.get("passives") or {}).values():
        total += int(levels)
    return total


print("== every active skill can be the starter ==")
suite.reset()
for skill_id in SKILL_IDS:
    suite.back_to_title()
    suite.start_combat(starter=skill_id)
    build = suite.build()
    check(build.get("starterSkill") == skill_id,
          f"the build knows the starter skill ({build.get('starterSkill')})")
    check(build["skills"][skill_id] == 1,
          f"{skill_id} starts at Lv1 ({build['skills']})")
    others = {k: v for k, v in build["skills"].items() if k != skill_id}
    check(all(v == 0 for v in others.values()),
          f"every other skill stays at 0 ({others})")
    starter = suite.field("game_manager", "starterSkill")
    check(starter.get("selection") == skill_id, f"the selection is kept ({starter})")
    check(starter.get("resolved") == skill_id, f"the run resolved the skill ({starter})")
    check(starter.get("label") == SKILL_LABELS[skill_id],
          f"the skill is called {SKILL_LABELS[skill_id]} ({starter})")

print("== the starter skill does not use one of the upgrades ==")
suite.back_to_title()
suite.start_combat(starter="chain_lightning")
build = suite.build()
upgrade_count = suite.field("progression", "upgradeCount")
check(upgrade_count == 0, f"no upgrade was spent ({upgrade_count})")
check(invested_levels(build) == upgrade_count + 1,
      f"the total levels are the upgrades plus the starter ({invested_levels(build)})")
suite.open_upgrade()
suite.pick_card(1)
build = suite.build()
upgrade_count = suite.field("progression", "upgradeCount")
check(upgrade_count == 1, f"one upgrade was spent ({upgrade_count})")
check(invested_levels(build) == upgrade_count + 1,
      f"the total levels are still the upgrades plus the starter ({invested_levels(build)})")
suite.dump("starter_skill_upgrade_count.json", {"build": build, "upgradeCount": upgrade_count})

print("== the random option follows the seed of the run ==")
suite.reset()
suite.set_starter_skill("random")
suite.pin_seed(4242)
suite.start_combat(starter="random")
first = suite.field("game_manager", "starterSkill")
check(first.get("selection") == "random", f"the selection is random ({first})")
check(first.get("resolved") in SKILL_IDS,
      f"the random draw is one of the six skills ({first})")
check(first.get("label") == SKILL_LABELS.get(first.get("resolved")),
      f"the drawn skill is named ({first})")
check(suite.build().get("starterSkill") == first.get("resolved"),
      f"the build got the drawn skill ({suite.build().get('starterSkill')})")
suite.rt.eval('sceneTree.nodes.get("game_manager").restartRun(); return "ok";')
suite.rt.continue_frames(4)
second = suite.field("game_manager", "starterSkill")
check(second.get("resolved") == first.get("resolved"),
      f"the same seed draws the same skill ({first.get('resolved')} vs {second.get('resolved')})")
suite.dump("starter_skill_random.json", {"first": first, "second": second})

print("== the settlement shows the tier and the real skill ==")
suite.reset()
suite.start_combat(tier="normal", starter="chain_lightning")
suite.rt.eval(
    "const p = sceneTree.nodes.get('player');"
    "p.takeDamage(9999, 1, 0, 'test'); return 'ok';"
)
suite.rt.continue_frames(8)
check(suite.state()["sceneState"] == "result", f"the settlement is up ({suite.state()['sceneState']})")
stats = suite.field("overlay", "resultStats")
check(stats.get("difficultyLabel") == "拾荒",
      f"the settlement shows the tier of the run ({stats})")
check(stats.get("starterSkillLabel") == "链式闪电",
      f"the settlement shows the skill that was drawn ({stats})")
check(stats.get("starterSkillLabel") != "随机",
      f"the settlement does not write 'random' ({stats})")
suite.dump("starter_skill_result.json", stats)

# Leave the stored selection at the default, so the other suites of the
# project are not affected by this file.
suite.rt.eval(
    'sceneTree.nodes.get("game_manager").setStarterSkillSelection("random"); return "ok";'
)

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("STARTER_SKILL_OK")
