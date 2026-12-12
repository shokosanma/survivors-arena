"""Task 009 section 2: the three active skills change shape at Lv2.

Covers plan.md section 6.2, rows 6-7:

  * the shape parameters of prd.md 2.2, level by level, and the rule that
    they never shrink,
  * the damage numbers do not move (prd.md 2.2: the rewrite only touches the
    shape),
  * the card text names the new behaviour (prd.md 2.2, plan.md section 9 R10).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check  # noqa: E402
from prepkit import NEUTRAL_STARTER, Suite  # noqa: E402

suite = Suite(EVIDENCE)

# prd.md 2.2, the shape table (level 1 .. level 5).
SHAPE_TABLE = {
    "returning_blades": ("orbitRadius", [90, 120, 120, 120, 120]),
    "chain_lightning": ("chainRange", [180, 240, 240, 300, 300]),
    "stinger_swarm": ("blastRadius", [40, 70, 70, 70, 70]),
}
# The damage numbers of prd.md 2.2: the rewrite does not touch them.
DAMAGE_TABLE = {
    "returning_blades": 6,
    "chain_lightning": 9,
    "stinger_swarm": 4,
}
# The Lv2 counts of prd.md 2.2 (already at the target value, not rewritten).
COUNT_TABLE = {
    "returning_blades": ("bladeCount", 3),
    "chain_lightning": ("chainCount", 4),
    "stinger_swarm": ("swarmCount", 3),
}

print("== the shape parameters follow the table of prd.md 2.2 ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
report = {}
for skill_id, (param, values) in SHAPE_TABLE.items():
    previous = None
    for level in range(1, 6):
        suite.set_skill(skill_id, level)
        params = suite.skill_params(skill_id)
        check(params is not None, f"{skill_id} Lv{level} has parameters ({params})")
        if params is None:
            continue
        expected = values[level - 1]
        check(params.get(param) == expected,
              f"{skill_id} Lv{level} {param} is {expected} ({params.get(param)})")
        if previous is not None:
            check(params.get(param) >= previous,
                  f"{skill_id} Lv{level} {param} never shrinks ({previous} -> {params.get(param)})")
        previous = params.get(param)
        check(params.get("damage") == DAMAGE_TABLE[skill_id],
              f"{skill_id} Lv{level} still deals {DAMAGE_TABLE[skill_id]} damage ({params.get('damage')})")
        check(bool((params.get("desc") or "").strip()),
              f"{skill_id} Lv{level} has a card description ({params.get('desc')})")
        report.setdefault(skill_id, []).append({"level": level, "params": params})
    suite.set_skill(skill_id, 2)
    params = suite.skill_params(skill_id)
    count_param, count_value = COUNT_TABLE[skill_id]
    check(params.get(count_param) == count_value,
          f"{skill_id} Lv2 keeps {count_param} {count_value} ({params.get(count_param)})")
suite.dump("skill_shapes.json", report)

print("== the card text names the new shape ==")
for skill_id, (param, values) in SHAPE_TABLE.items():
    suite.set_skill(skill_id, 2)
    desc = suite.skill_params(skill_id).get("desc") or ""
    check(str(values[1]) in desc,
          f"the {skill_id} Lv2 text mentions the new {param} {values[1]} ({desc})")
# The retired chain range must be gone from every card text (plan.md R10:
# "180 -> 260" has to become "240 -> 300").
for level in range(1, 6):
    suite.set_skill("chain_lightning", level)
    desc = suite.skill_params("chain_lightning").get("desc") or ""
    check("260" not in desc, f"the chain Lv{level} text dropped the retired range 260 ({desc})")

print("== the card face shows the description of the offered level ==")
suite.set_skill("returning_blades", 4)
lv4_desc = suite.skill_params("returning_blades").get("desc")
suite.set_skill("returning_blades", 3)
suite.open_upgrade()
cards = suite.cards()
blade_cards = [c for c in cards if "回旋刃" in c["label"]]
check(len(blade_cards) == 1, f"the depth guarantee offered the blade card ({[c['label'] for c in cards]})")
if blade_cards:
    check(blade_cards[0]["desc"].strip() == (lv4_desc or "").strip(),
          f"the card face shows the Lv4 text ({blade_cards[0]['desc']} vs {lv4_desc})")
suite.dump("skill_shapes_card.json", cards)

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("SKILL_SHAPES_OK")
