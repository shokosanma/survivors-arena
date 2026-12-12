"""Task 009 sections 4 and 9: the boss phase budget and the experience rules.

Covers plan.md section 6.2, rows 13-20:

  * the boss arrival clears the ordinary monsters down to three and the
    cleared monsters still settle their experience (prd.md 4.3, Edge 10),
  * the experience orbs on the field fly to the player when the boss arrives
    (prd.md 9.1),
  * the boss phase spawns ordinary monsters at 0.6 per second and only from
    the narrowed type list (prd.md 4.2),
  * the boss minions have their own quota and do not take an ordinary slot
    (prd.md 4.2),
  * a refused summon shows no warning circle and is not queued (Edge 13),
  * phase 3 never summons (prd.md 4.2),
  * no monster of the boss phase drops an experience orb (prd.md 9, Edge 14).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check, close_to  # noqa: E402
from prepkit import NEUTRAL_STARTER, Suite  # noqa: E402

suite = Suite(EVIDENCE)

# The boss phase budgets of prd.md 4.2, per platform.
ORDINARY_CAP = {"mobile": 24, "desktop": 36, "portraitDegraded": 16}
MINION_CAP = {"mobile": 8, "desktop": 12, "portraitDegraded": 6}
# The narrowed ordinary type list of prd.md 4.2.
BOSS_PHASE_TYPES = {"charger", "splitter", "bladder", "dust_wisp", "shard"}
# The charger is worth 5 experience (config/progression.json).
CHARGER_XP = 5


def experience_total():
    """The collected experience plus the experience still lying on the field.

    A level-up eats progression.xp, so the collected part is rebuilt from the
    level and the curve of the run: the number is what the player owns, not
    what is left of the current level bar.
    """
    return suite.rt.eval(
        "const p = sceneTree.nodes.get('progression');"
        "let collected = p.xp;"
        "for (let i = 1; i < p.level; i++) collected += p.xpToNextFor(i);"
        "const onField = sceneTree.findByTag('xp_orb')"
        "  .filter(o => o && !o._collected)"
        "  .reduce((sum, o) => sum + (o.runtimeState().value || 0), 0);"
        "return {collected: collected, onField: onField, total: collected + onField};"
    )


print("== the boss arrival trims the field and the cleared monsters pay their xp ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.quiet_field()
suite.lock_all_skills()
suite.move_player(400.0, 900.0)
suite.make_player_untouchable()
suite.rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "for (let i = 0; i < 12; i++) d.debugSpawn('charger', 700 + i * 40, 900);"
    "return 'ok';"
)
suite.rt.continue_frames(4)
check(len(suite.ordinary_enemies()) == 12,
      f"the field was crowded before the boss ({len(suite.ordinary_enemies())})")
# Two orbs that are out of the magnet range, so they are still waiting.
suite.rt.eval(
    "const p = sceneTree.nodes.get('player').getPhysicsObject();"
    "const prog = sceneTree.nodes.get('progression');"
    "prog.spawnOrb(p.x + 300, p.y, 5);"
    "prog.spawnOrb(p.x + 320, p.y + 40, 5);"
    "return 'ok';"
)
suite.rt.continue_frames(2)
total_before = experience_total()
on_field_before = total_before["onField"]
check(on_field_before == 10, f"two orbs are waiting on the field ({on_field_before})")

# The boss arrives; the boss phase must not spawn while the trim is measured.
suite.rt.eval(
    "const d = sceneTree.nodes.get('wave_director'); d.debugSetElapsed(262); return 'ok';"
)
suite.rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "const row = d.timeline[d.phaseIndex]; if (row) row.spawnRate = 0;"
    "return 'ok';"
)
suite.rt.continue_frames(10)
ordinary = len(suite.ordinary_enemies())
total_after = experience_total()
check(ordinary <= 3, f"the boss arrival trimmed the field to {ordinary}")
check(total_after["total"] >= total_before["total"] + 9 * CHARGER_XP,
      f"the cleared monsters kept their experience "
      f"({total_before['total']} -> {total_after['total']})")

# The experience of the cleared monsters earns a level up and the upgrade
# overlay freezes the world: the cards are drained here so the experience
# orbs of the field can reach the player (prd.md 9.1).
suite.drain_upgrades()
suite.rt.continue_frames(40)
total_final = experience_total()
check(total_final["onField"] == 0,
      f"the orbs of the field flew to the player ({total_final['onField']} left)")
# `total_before["total"]` is the collected experience **plus** the experience
# that is still lying on the field, so the on-field part must not be added a
# second time here: the expectation is the experience the player owns plus
# the experience of the field plus the experience of the cleared monsters.
check(total_final["total"] >= total_before["collected"] + on_field_before + 9 * CHARGER_XP,
      f"the experience of the field was settled ({total_before['total']} -> {total_final['total']})")
suite.dump("boss_budget_arrival.json", {
    "ordinary": ordinary, "totalBefore": total_before, "totalAfter": total_after,
    "totalFinal": total_final, "onFieldBefore": on_field_before,
})

print("== the boss phase spawns ordinary monsters at 0.6 per second ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.summon_boss()
director = suite.director()
platform = director["platform"]
check(set(director["enemyTypes"]) == BOSS_PHASE_TYPES,
      f"the boss phase uses the narrowed type list ({director['enemyTypes']})")
close_to(director["spawnRate"], 0.6, 0.001, "the boss phase spawn rate")
check(suite.field("wave_director", "bossOrdinaryCap") == ORDINARY_CAP[platform],
      f"the boss phase ordinary cap of {platform} ({suite.field('wave_director', 'bossOrdinaryCap')})")
check(suite.field("wave_director", "minionCap") == MINION_CAP[platform],
      f"the boss minion cap of {platform} ({suite.field('wave_director', 'minionCap')})")
check(suite.field("wave_director", "difficultyTier") == "normal",
      f"the director knows the difficulty ({suite.field('wave_director', 'difficultyTier')})")
suite.dump("boss_budget_caps.json", director)

print("== the minions have their own quota ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.summon_boss()
suite.lock_all_skills()
suite.make_player_untouchable()
ordinary_cap = suite.field("wave_director", "bossOrdinaryCap")
# The boss arrival trims the field but keeps a few ordinary monsters, so
# the slots are filled up to the cap - not over it.
already = len(suite.ordinary_enemies())
suite.rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "for (let i = 0; i < %d; i++) d.debugSpawn('charger', 400 + (i %% 40) * 50, 1500);"
    "return 'ok';" % max(0, ordinary_cap - already)
)
suite.rt.continue_frames(4)
check(len(suite.ordinary_enemies()) == ordinary_cap,
      f"the ordinary slots are full ({len(suite.ordinary_enemies())})")
suite.rt.eval(
    "const b = sceneTree.nodes.get('wave_director').bossNode;"
    "b.debugSetHp(0.5); return 'ok';"
)
watch = suite.tick_watching_boss(16.0)
check("summonWindup" in watch["states"], f"the boss of phase 2 summons ({watch})")
circlers = len(suite.enemies_of("circler"))
check(circlers == 3, f"three circlers were summoned ({circlers})")
check(len(suite.ordinary_enemies()) > ordinary_cap,
      f"the minions did not take an ordinary slot ({len(suite.ordinary_enemies())} > {ordinary_cap})")
suite.dump("boss_budget_minion_quota.json", {"watch": watch, "circlers": circlers})

print("== a refused summon shows no warning circle ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.summon_boss()
suite.lock_all_skills()
suite.make_player_untouchable()
quota = suite.field("wave_director", "minionCap")
check(suite.boss_field("summonQuota") == quota,
      f"the boss knows the minion quota ({suite.boss_field('summonQuota')} vs {quota})")
suite.rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "for (let i = 0; i < %d; i++) d.spawnMinion('circler', 600 + i * 30, 1500, 'summon');"
    "return 'ok';" % quota
)
suite.rt.continue_frames(4)
before = len(suite.enemies_of("circler"))
check(before == quota, f"the minion quota is full ({before})")
suite.rt.eval(
    "const b = sceneTree.nodes.get('wave_director').bossNode;"
    "b.debugSetHp(0.5); return 'ok';"
)
watch = suite.tick_watching_boss(16.0)
check(watch["refused"] is not None and watch["refused"] >= 1,
      f"the summon was refused ({watch})")
check("summonWindup" not in watch["states"],
      f"the refused summon showed no warning circle ({watch})")
check(len(suite.enemies_of("circler")) == before,
      f"the refused summon was not queued ({len(suite.enemies_of('circler'))} vs {before})")
suite.dump("boss_budget_refused.json", watch)

print("== phase 3 never summons ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.summon_boss()
suite.lock_all_skills()
suite.make_player_untouchable()
before = len(suite.enemies_of("circler"))
suite.rt.eval(
    "const b = sceneTree.nodes.get('wave_director').bossNode;"
    "b.debugSetHp(0.2); return 'ok';"
)
watch = suite.tick_watching_boss(16.0)
check("summonWindup" not in watch["states"], f"phase 3 never summons ({watch})")
check(len(suite.enemies_of("circler")) == before,
      f"phase 3 summoned nothing ({len(suite.enemies_of('circler'))} vs {before})")
suite.dump("boss_budget_phase3.json", watch)

print("== the boss phase drops no experience ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.summon_boss()
suite.lock_all_skills()
suite.make_player_untouchable()
xp_before = suite.progression()["xp"]
orbs_before = suite.orb_count()
suite.rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.debugSpawn('charger', 1400, 900);"
    "d.spawnMinion('circler', 1500, 900, 'summon');"
    "return 'ok';"
)
suite.rt.continue_frames(4)
suite.rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "for (const e of sceneTree.findByTag('enemy')) {"
    "  if (e.type === 'boss') continue;"
    "  b.dealDamage(e, 9999);"
    "}"
    "return 'ok';"
)
suite.rt.continue_frames(8)
check(suite.progression()["xp"] == xp_before,
      f"no experience was granted in the boss phase ({suite.progression()['xp']} vs {xp_before})")
check(suite.orb_count() == orbs_before,
      f"no orb was dropped in the boss phase ({suite.orb_count()} vs {orbs_before})")

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("BOSS_BUDGET_OK")
