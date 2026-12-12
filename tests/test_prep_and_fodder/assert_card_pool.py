"""Task 009 section 1: the level budget and the guaranteed card pool.

Covers plan.md section 6.2, rows 1-5:

  * the experience curve 18 + 8(n-1) (prd.md 1.2),
  * the candidate set is always three cards (prd.md 1.2 rule 5),
  * the depth guarantee: an owned Lv3+ object is always in the next set
    (prd.md 1.2 rule 1),
  * the owned slot and the free slot (prd.md 1.2 rules 2 and 3),
  * Edge 5: a maxed object is never offered again,
  * the first three upgrades always offer a NEW active skill (prd.md 1.2
    rule 4),
  * Edge 7: the starter skill is unlocked, so it never counts as NEW.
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

# The experience curve of prd.md 1.2: xpToNext(n) = 18 + 8 * (n - 1).
XP_CURVE = [18, 26, 34, 42]

print("== the experience curve is 18 + 8(n-1) ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
prog = suite.progression()
check(prog["xpToNext"] == XP_CURVE[0],
      f"level 1 costs {XP_CURVE[0]} XP ({prog['xpToNext']})")
for index in range(1, len(XP_CURVE)):
    suite.add_xp(prog["xpToNext"])
    suite.rt.continue_frames(2)
    prog = suite.progression()
    check(prog["level"] == index + 1, f"the run reached level {index + 1} ({prog['level']})")
    check(prog["xpToNext"] == XP_CURVE[index],
          f"level {index + 1} costs {XP_CURVE[index]} XP ({prog['xpToNext']})")
suite.dump("card_pool_xp_curve.json", prog)

print("== the first three upgrades offer a NEW active skill ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
build = suite.build()
check(build["skills"][NEUTRAL_STARTER] == 1,
      f"the starter skill starts at Lv1 ({build['skills']})")
for index in range(3):
    suite.open_upgrade()
    details = suite.field("progression", "optionDetails")
    check(len(details) == 3, f"upgrade {index + 1} offers three cards ({len(details)})")
    new_skills = [d for d in details if d.get("kind") == "skill" and d.get("isNew")]
    check(len(new_skills) >= 1,
          f"upgrade {index + 1} offers a NEW active skill ({new_skills})")
    starter_cards = [d for d in details if d.get("id") == NEUTRAL_STARTER]
    check(all(not d.get("isNew") for d in starter_cards),
          f"the starter skill is never NEW ({starter_cards})")
    suite.dump("card_pool_upgrade_%d.json" % (index + 1), details)
    suite.pick_card(1)

print("== the depth guarantee keeps the next level of an Lv3+ object ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.set_skill("returning_blades", 3)
suite.open_upgrade()
details = suite.field("progression", "optionDetails")
check(any(d.get("id") == "returning_blades" and d.get("level") == 4 for d in details),
      f"the Lv4 card of the Lv3 blade is in the set ({details})")
suite.dump("card_pool_depth.json", details)

print("== the owned slot fills, the maxed objects never come back ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
# Two maxed objects: they are locked out of the pool for good (Edge 5).
suite.set_skill("blood_scythe", 5)
suite.set_passive("sharpening", 5)
suite.open_upgrade()
details = suite.field("progression", "optionDetails")
check(len(details) == 3, f"the set still has three cards ({len(details)})")
check(not any(d.get("id") in ("blood_scythe", "sharpening") for d in details),
      f"the maxed objects are not offered ({details})")
check(any(d.get("id") == NEUTRAL_STARTER and d.get("level") == 2 for d in details),
      f"the owned slot offers the Lv2 card of the only unlocked skill ({details})")
suite.dump("card_pool_owned.json", details)

print("== a maxed object stays out of the pool ==")
for _ in range(3):
    suite.pick_card(1)
    suite.open_upgrade()
    details = suite.field("progression", "optionDetails")
    check(len(details) == 3, f"the set still has three cards ({len(details)})")
    check(not any(d.get("id") in ("blood_scythe", "sharpening") for d in details),
          f"the maxed objects are still not offered ({details})")
suite.dump("card_pool_maxed.json", details)

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("CARD_POOL_OK")
