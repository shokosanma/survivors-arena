"""Task 009 section 7: the four low threat fodder types.

Covers plan.md section 6.2, rows 33-36:

  * the first wave is three dust wisps and one charger (prd.md 7.3),
  * the four kinds follow the table of prd.md 7.2: health, damage, speed,
    collider radius, tint and size,
  * the four kinds are told apart by their tint and their size, and they use
    the cold colours of the table (prd.md 7.3, Edge 12),
  * a fodder has no special ability: it approaches, it never hides, it never
    shoots and it leaves no children (prd.md 7.2),
  * a fodder never triggers the "new enemy" hint (prd.md 7.3, Edge 11).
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

# The fodder table of prd.md 7.2.
FODDER_TABLE = {
    "dust_wisp": {"hp": 8, "damage": 2, "speed": 55, "collider": 8, "xp": 3,
                  "tint": "#d6bb92", "scale": 0.5},
    "shard": {"hp": 14, "damage": 3, "speed": 75, "collider": 10, "xp": 4,
              "tint": "#9d9182", "scale": 0.7},
    "empty_jar": {"hp": 20, "damage": 4, "speed": 45, "collider": 11, "xp": 5,
                  "tint": "#93a49b", "scale": 0.85},
    "sand_husk": {"hp": 26, "damage": 5, "speed": 65, "collider": 12, "xp": 6,
                  "tint": "#8d7454", "scale": 0.9},
}

print("== the first wave is three dust wisps and one charger ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.rt.continue_frames(4)
spawns = suite.director()["lastSpawns"]
first_wave = [s["type"] for s in spawns[:4]]
check(sorted(first_wave) == ["charger", "dust_wisp", "dust_wisp", "dust_wisp"],
      f"the first wave is three dust wisps and one charger ({first_wave})")
check(len(suite.enemies_of("dust_wisp")) == 3,
      f"three dust wisps are on the field ({len(suite.enemies_of('dust_wisp'))})")
suite.dump("fodder_first_wave.json", spawns[:8])

print("== the four kinds follow the table ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.quiet_field()
suite.lock_all_skills()
for index, type_id in enumerate(FODDER_TYPES):
    suite.spawn(type_id, 700.0 + index * 70, 900.0)
suite.rt.continue_frames(4)
speeds = {
    row["type"]: row["speed"]
    for row in suite.rt.eval(
        "return sceneTree.findByTag('enemy').map(e => ({type: e.type, speed: e.speed}));"
    )
}
tints = []
scales = []
for type_id, data in FODDER_TABLE.items():
    enemies = suite.enemies_of(type_id)
    check(len(enemies) == 1, f"{type_id} is on the field ({len(enemies)})")
    if not enemies:
        continue
    enemy = enemies[0]
    check(enemy["maxHp"] == data["hp"], f"{type_id} has {data['hp']} HP ({enemy['maxHp']})")
    close_to(enemy["damage"], data["damage"], 0.001, f"{type_id} damage")
    check(enemy["colliderRadius"] == data["collider"],
          f"{type_id} has the collider radius {data['collider']} ({enemy['colliderRadius']})")
    close_to(enemy["visualScale"], data["scale"], 0.001, f"{type_id} size")
    check(str(enemy.get("tint", "")).lower() == data["tint"],
          f"{type_id} uses the tint {data['tint']} ({enemy.get('tint')})")
    close_to(speeds.get(type_id), data["speed"], 0.001, f"{type_id} speed")
    tints.append(str(enemy.get("tint", "")).lower())
    scales.append(enemy["visualScale"])
check(len(set(tints)) == len(FODDER_TYPES), f"the four tints differ ({tints})")
check(len(set(scales)) == len(FODDER_TYPES), f"the four sizes differ ({scales})")
suite.dump("fodder_table.json", {"tints": tints, "scales": scales, "speeds": speeds})
# The picture of the four kinds on the field: the readability of the colours
# and the sizes is a judgement for the reviewer (prd.md 7.3).
suite.rt.screenshot(os.path.join(EVIDENCE, "fodder_field.png"))

print("== a fodder drops its experience and nothing else ==")
suite.rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "for (const e of sceneTree.findByTag('enemy')) {"
    "  if (e.type === 'boss') continue;"
    "  b.dealDamage(e, 9999);"
    "}"
    "return 'ok';"
)
suite.rt.continue_frames(6)
orbs = sorted(o["value"] for o in (suite.rt.eval(
    "return sceneTree.findByTag('xp_orb').map(o => o.runtimeState());"
) or []))
check(orbs == [3, 4, 5, 6], f"the four kinds drop their experience ({orbs})")

print("== a fodder has no special ability ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.quiet_field()
suite.lock_all_skills()
suite.spawn("dust_wisp", 1200.0, 760.0)
suite.rt.continue_frames(4)
suite.tick(3.0)
enemy = suite.enemies_of("dust_wisp")
check(len(enemy) == 1, f"the dust wisp is still alive ({len(enemy)})")
if enemy:
    check(enemy[0]["state"] == "approach",
          f"the fodder only approaches ({enemy[0]['state']})")
    check(enemy[0]["hidden"] is False, f"the fodder never hides ({enemy[0]['hidden']})")
director = suite.director()
check(len(director["projectiles"]) == 0,
      f"the fodder never shoots ({director['projectiles']})")
check(len(director["hazards"]) == 0, f"the fodder leaves no hazard ({director['hazards']})")
before = len(suite.enemies())
suite.rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "const e = sceneTree.findByTag('enemy').filter(x => x.type === 'dust_wisp')[0];"
    "if (e) b.dealDamage(e, 9999);"
    "return 'ok';"
)
suite.rt.continue_frames(6)
check(len(suite.enemies()) == before - 1,
      f"the fodder leaves no children ({len(suite.enemies())} vs {before})")

print("== a fodder never triggers the new enemy hint ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.rt.continue_frames(6)
announced = suite.director()["announcedTypes"]
for type_id in FODDER_TYPES:
    check(type_id not in announced,
          f"{type_id} does not trigger the new enemy hint ({announced})")
suite.dump("fodder_announced.json", announced)

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("FODDER_OK")
