"""Task 009 section 5: the three difficulty tiers.

Covers plan.md section 6.2, rows 21-27:

  * the scaling of a tier is readable from the runtime state (prd.md 5.3),
  * the player side is the same in every tier (prd.md 5.2 constraint 1),
  * the monster HP / damage, the boss HP (1875 / 2500 / 3250) and the
    experience multiplier follow the tier (prd.md 5.2),
  * the damage that reaches the player follows the tier (prd.md Edge 9),
  * the berserk time track follows the tier (prd.md 5.2),
  * the fodder share follows the tier (prd.md 7.2),
  * the pause menu only shows the difficulty, the title screen changes it
    (prd.md 5.3, Edge 8),
  * the tier survives a reload (prd.md 5.3).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check, close_to  # noqa: E402
from prepkit import FODDER_TYPES, NEUTRAL_STARTER, Suite  # noqa: E402

suite = Suite(EVIDENCE)

# The scaling table of prd.md 5.2. The platform tables are written out per
# platform, because the test reads the cap of the platform it runs on.
TIERS = {
    "easy": {
        "label": "行沙",
        "enemyHpScale": 0.7,
        "enemyDamageScale": 0.6,
        "playerDamageScale": 0.75,
        "spawnRateScale": 0.75,
        "bossHpScale": 0.75,
        "berserkIntervalSeconds": 60,
        "xpScale": 1.15,
        "fodderShare": 0.45,
        "enemyCap": {"mobile": 40, "desktop": 60, "portraitDegraded": 26},
        "bossOrdinaryCap": {"mobile": 16, "desktop": 24, "portraitDegraded": 10},
        "bossMinionCap": {"mobile": 4, "desktop": 6, "portraitDegraded": 3},
    },
    "normal": {
        "label": "拾荒",
        "enemyHpScale": 1.0,
        "enemyDamageScale": 1.0,
        "playerDamageScale": 1.0,
        "spawnRateScale": 1.0,
        "bossHpScale": 1.0,
        "berserkIntervalSeconds": 45,
        "xpScale": 1.0,
        "fodderShare": 0.30,
        "enemyCap": {"mobile": 60, "desktop": 90, "portraitDegraded": 40},
        "bossOrdinaryCap": {"mobile": 24, "desktop": 36, "portraitDegraded": 16},
        "bossMinionCap": {"mobile": 8, "desktop": 12, "portraitDegraded": 6},
    },
    "hard": {
        "label": "监工",
        "enemyHpScale": 1.35,
        "enemyDamageScale": 1.4,
        "playerDamageScale": 1.0,
        "spawnRateScale": 1.25,
        "bossHpScale": 1.3,
        "berserkIntervalSeconds": 30,
        "xpScale": 0.85,
        "fodderShare": 0.18,
        "enemyCap": {"mobile": 60, "desktop": 90, "portraitDegraded": 40},
        "bossOrdinaryCap": {"mobile": 24, "desktop": 36, "portraitDegraded": 16},
        "bossMinionCap": {"mobile": 8, "desktop": 12, "portraitDegraded": 6},
    },
}
# The charger prototype of config/enemies.json.
CHARGER_HP = 24
CHARGER_DAMAGE = 8
BOSS_HP = 2500
# The share is read over a sample of spawns; prd.md 7.2 allows 15%.
SHARE_TOLERANCE = 0.15
MIN_SAMPLE = 30


def install_spawn_census():
    """Count every spawn of the director by type.

    The director logs every spawn it makes; the test wraps that hook and
    counts the types, so the share is measured over the whole sample and not
    over the monsters that are still alive.
    """
    return suite.rt.eval(
        "const d = sceneTree.nodes.get('wave_director');"
        "if (!d.__census) {"
        "  d.__census = {};"
        "  const original = d._recordSpawn;"
        "  if (typeof original !== 'function') { d.__census = null; return false; }"
        "  d._recordSpawn = function (point, type) {"
        "    d.__census[type] = (d.__census[type] || 0) + 1;"
        "    return original.call(d, point, type);"
        "  };"
        "}"
        "return true;"
    )


def spawn_census():
    return suite.rt.eval(
        "const d = sceneTree.nodes.get('wave_director');"
        "return d.__census ? {...d.__census} : null;"
    )


def sample_fodder_share():
    """The share of the fodder among the ordinary spawns of a tier."""
    install_spawn_census()
    suite.lock_all_skills()
    suite.make_player_untouchable()
    # Leave the boss phase behind and empty the field, so every slot of the
    # sample belongs to the campaign row. The director keeps running, only
    # the roster is cleared.
    suite.rt.eval(
        "const d = sceneTree.nodes.get('wave_director');"
        "d.stop(); d._clearEnemies();"
        "d.active = true;"
        "d.lastDespawn = null;"
        "return 'ok';"
    )
    # The late campaign row spawns fast and knows every monster kind.
    suite.rt.eval(
        "const d = sceneTree.nodes.get('wave_director'); d.debugSetElapsed(210); return 'ok';"
    )
    suite.tick(45.0)
    census = spawn_census()
    if census:
        total = sum(census.values())
        fodder = sum(census.get(t, 0) for t in FODDER_TYPES)
        return fodder, total
    # Fall back to the monsters that are still on the field.
    enemies = suite.ordinary_enemies()
    fodder = len([e for e in enemies if e.get("type") in FODDER_TYPES])
    return fodder, len(enemies)


player_side = {}
report = {}

for tier, data in TIERS.items():
    print("== the tier %s (%s) ==" % (tier, data["label"]))
    suite.reset()
    suite.start_combat(tier=tier, starter=NEUTRAL_STARTER)

    difficulty = suite.field("game_manager", "difficulty")
    check(difficulty.get("tier") == tier, f"the run uses the tier {tier} ({difficulty})")
    check(difficulty.get("label") == data["label"],
          f"the tier is called {data['label']} ({difficulty})")
    scaling = difficulty.get("scaling") or {}
    for key in ("enemyHpScale", "enemyDamageScale", "playerDamageScale",
                "spawnRateScale", "bossHpScale", "berserkIntervalSeconds", "xpScale"):
        close_to(scaling.get(key), data[key], 0.001, f"the scaling {key}")
    platform = suite.director()["platform"]
    for key in ("enemyCap", "bossOrdinaryCap", "bossMinionCap"):
        caps = scaling.get(key) or {}
        check(caps.get(platform) == data[key][platform],
              f"the scaling {key} of {platform} ({caps})")

    # The player side never moves (prd.md 5.2 constraint 1).
    player = suite.player()
    player_side[tier] = {
        "maxHp": player["maxHp"],
        "moveSpeed": player["moveSpeed"],
        "pickupRadius": player["pickupRadius"],
    }
    # The damage that reaches the player follows the tier (Edge 9).
    suite.rt.eval("sceneTree.nodes.get('player').debugSetInvuln(0); return 'ok';")
    hp_before = suite.player()["hp"]
    suite.rt.eval(
        "const p = sceneTree.nodes.get('player'); p.takeDamage(40, 1, 0, 'test'); return 'ok';"
    )
    hp_after = suite.player()["hp"]
    close_to(hp_before - hp_after, 40 * data["playerDamageScale"], 0.5,
             "the damage the player takes")

    # The monster side follows the tier.
    # The wave is still running and fills the field on its own, so the
    # roster is cleared first: the scenario measures the spawned charger,
    # not the spawns of the campaign row.
    suite.rt.eval(
        "const d = sceneTree.nodes.get('wave_director');"
        "d.stop(); d._clearEnemies();"
        "d.active = true;"
        "d.lastDespawn = null;"
        "return 'ok';"
    )
    suite.spawn("charger", 1300.0, 900.0)
    suite.rt.continue_frames(3)
    chargers = suite.enemies_of("charger")
    check(len(chargers) == 1, f"the charger is on the field ({len(chargers)})")
    if chargers:
        close_to(chargers[0]["maxHp"], CHARGER_HP * data["enemyHpScale"], 0.5,
                 "the charger health")
        close_to(chargers[0]["damage"], CHARGER_DAMAGE * data["enemyDamageScale"], 0.5,
                 "the charger damage")
    close_to(suite.field("progression", "xpScale"), data["xpScale"], 0.001,
             "the experience multiplier")

    # The boss and its berserk clock follow the tier.
    suite.summon_boss()
    boss = suite.boss()
    check(boss is not None, f"the boss is on the field ({boss})")
    close_to(boss["maxHp"], BOSS_HP * data["bossHpScale"], 1.0, "the boss health")
    suite.rt.eval(
        "const d = sceneTree.nodes.get('wave_director'); d.debugSetBossElapsed(0); return 'ok';"
    )
    state = suite.rt.eval("return sceneTree.nodes.get('wave_director').bossState();")
    close_to(state["nextBerserkIn"], data["berserkIntervalSeconds"], 0.5,
             "the first berserk pulse")

    # The fodder share follows the tier.
    close_to(suite.field("wave_director", "fodderShare"), data["fodderShare"], 0.001,
             "the fodder share of the director")
    fodder, total = sample_fodder_share()
    check(total >= MIN_SAMPLE, f"the sample is big enough ({total} spawns)")
    if total >= MIN_SAMPLE:
        share = fodder / total
        check(abs(share - data["fodderShare"]) <= SHARE_TOLERANCE,
              f"the fodder share of the spawns is {data['fodderShare']} ({share:.3f} over {total})")
    report[tier] = {"difficulty": difficulty, "playerSide": player_side[tier],
                    "fodderSample": {"fodder": fodder, "total": total}}

print("== the player side is the same in every tier ==")
for key in ("maxHp", "moveSpeed", "pickupRadius"):
    values = {tier: side[key] for tier, side in player_side.items()}
    check(len(set(values.values())) == 1,
          f"the player {key} never changes with the difficulty ({values})")
suite.dump("difficulty_report.json", report)

print("== the pause menu only shows the difficulty ==")
suite.reset()
suite.start_combat(tier="easy", starter=NEUTRAL_STARTER)
title_actions = suite.menu_actions("title")
title_text = suite.menu_text("title") or ""
for tier, data in TIERS.items():
    check(any(tier in action for action in title_actions) or data["label"] in title_text,
          f"the title screen offers the tier {tier} ({title_actions})")
# The tier is chosen on the title screen only: the pause menu must not offer
# the actions of the tier panel.
tier_actions = {a for a in title_actions if any(tier in a for tier in TIERS)}
suite.rt.eval("sceneTree.nodes.get('game_manager').pauseRun(); return 'ok';")
suite.rt.continue_frames(2)
pause_actions = suite.menu_actions("pause")
check(not (tier_actions & set(pause_actions)),
      f"the pause menu cannot change the tier ({pause_actions})")
pause_text = suite.menu_text("pause") or ""
check("行沙" in pause_text, f"the pause menu shows the tier of the run ({pause_text})")
suite.dump("difficulty_pause_menu.json", {"actions": pause_actions, "text": pause_text,
                                          "titleActions": title_actions})

print("== the tier survives a reload ==")
stored = suite.rt.eval('return window.localStorage.getItem("survivors:difficulty");')
check(stored == "easy", f"the tier is stored in localStorage ({stored})")
suite.rt.refresh()
suite.rt.activate()
suite.rt.continue_frames(6)
check(suite.field("overlay", "difficultyTier") == "easy",
      f"the title screen kept the tier ({suite.field('overlay', 'difficultyTier')})")
selection = suite.rt.eval(
    "const m = sceneTree.nodes.get('game_manager');"
    "return typeof m.getDifficultyTier === 'function' ? m.getDifficultyTier() : null;"
)
check(selection == "easy", f"the manager kept the tier ({selection})")

# Leave the stored tier at the default, so the other suites of the project
# are not affected by this file.
suite.rt.eval('sceneTree.nodes.get("game_manager").setDifficultyTier("normal"); return "ok";')

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("DIFFICULTY_OK")
