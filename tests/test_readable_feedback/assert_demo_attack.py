"""Task 010 section 4b: the demonstration of the new attack (prd.md 4.3).

The acceptance point of prd.md 4.3:

  * the new attack of phase 2 / phase 3 is released at least once with its
    ground warning, so the player sees the warning before the attack lands.

What can be asserted from the state (plan.md section 5, the boss):

  * `demoAttack` - the attack of the last demonstration,
  * `demoShown` - `{sandWall, slam}`: the demonstration of every phase,
  * `telegraph` - the ground circle the boss draws right now,
  * the hazards of the wave director (`state == 'telegraph'` is the warning
    of a ground band).

The order matters: the warning has to be on the screen *before* the attack
becomes active and before the player is hit by it. That order is what the
scan below records.

"the player has seen it" is a statement about the player, not about the
state: the reviewer reads the screenshot `demo_sand_wall.png` and plays the
fight once.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check  # noqa: E402
from feedbackkit import Suite, js  # noqa: E402

suite = Suite(EVIDENCE)

SCAN_SECONDS = 8.0
STEP = 0.05


def first_time(samples, predicate):
    """The time of the first sample that matches, or None."""
    for sample in samples:
        if predicate(sample):
            return sample["t"]
    return None


def prepare():
    """A quiet field with a boss and a player that survives the fight."""
    suite.reset()
    suite.start_combat()
    suite.quiet_field()
    suite.lock_all_skills()
    suite.summon_boss()
    suite.set_player_hp(10000)


def capture_ground_warning(name, limit=140, step=0.1):
    """Advance the fight until the boss is in the given state.

    The whole loop runs inside one evaluation, so the picture can be taken
    exactly in the frame the ground warning is drawn.  The warning of the
    sand wall is a hazard, and a hazard is spawned asynchronously on the
    **second** update of the windup, so the loop keeps two more steps and
    lets the micro tasks run between them.
    """
    suite.helpers()
    return suite.rt.eval(
        "return (async () => {"
        "  const boss = () => sceneTree.nodes.get('wave_director').bossNode;"
        "  const dir = () => sceneTree.nodes.get('wave_director');"
        "  for (let i = 0; i < %d; i++) {"
        "    window.__vgAdvance(%f, %f);"
        "    const b = boss();"
        "    if (b && b.state === %s) {"
        "      for (let k = 0; k < 2; k++) {"
        "        window.__vgAdvance(%f, %f);"
        "        for (let j = 0; j < 40; j++) await Promise.resolve();"
        "      }"
        "      const hazards = (dir().runtimeState().hazards || []);"
        "      return {found: true, steps: i, hazards: hazards.length,"
        "              states: hazards.map((h) => h.state),"
        "              state: boss().state,"
        "              telegraph: (boss().runtimeState().telegraph || {}).type};"
        "    }"
        "    for (let j = 0; j < 4; j++) await Promise.resolve();"
        "  }"
        "  return {found: false};"
        "})();"
        % (limit, step, step, js(name), step, step)
    )


print("== phase 2 demonstrates the sand wall with a ground warning ==")
prepare()
suite.boss_hp_ratio(0.6)
scan = suite.boss_scan(SCAN_SECONDS, STEP)
samples = scan["samples"]
boss = suite.boss()
check(boss.get("phase") == 2, f"the boss is in phase 2 ({boss.get('phase')})")
check(boss.get("demoAttack") == "sandWall",
      f"the demonstrated attack is the sand wall ({boss.get('demoAttack')})")
shown = boss.get("demoShown") or {}
check(shown.get("sandWall") is True,
      f"the phase 2 demonstration happened ({shown})")
check(shown.get("slam") is False,
      f"the phase 3 demonstration did not happen yet ({shown})")

telegraph_at = first_time(samples, lambda s: (s.get("telegraphs") or 0) > 0)
check(telegraph_at is not None,
      "the ground warning of the sand wall was on the screen")
active_at = first_time(
    samples,
    lambda s: any(state == "active" for state in (s.get("hazardStates") or [])),
)
check(active_at is not None, "the sand wall became active")
if telegraph_at is not None and active_at is not None:
    check(telegraph_at < active_at,
          f"the warning came before the damage ({telegraph_at} < {active_at})")

windup_at = first_time(samples, lambda s: s.get("bossState") == "sandWallWindup")
check(windup_at is not None, "the boss used the sand wall windup")
first_attack = first_time(
    samples,
    lambda s: s.get("bossState") not in (None, "arrival", "phaseShift", "phaseIdle"),
)
check(first_attack is not None, "the boss attacked after the phase switch")
if windup_at is not None and first_attack is not None:
    check(first_attack == windup_at,
          f"the demonstration was the first attack of the phase "
          f"({first_attack} == {windup_at})")

hits = [event for event in scan["events"] if "沙墙" in (event.get("source") or "")]
if hits:
    hit_at = hits[0]["t"]
    check(telegraph_at is not None and telegraph_at <= hit_at,
          f"the player was hit by the sand wall after the warning "
          f"({telegraph_at} <= {hit_at})")
else:
    print("  note  the player was not hit by the sand wall during the scan")
suite.dump("demo_sand_wall.json", {"boss": boss, "scan": scan})

print("== the ground warning of the sand wall is on the screen ==")
prepare()
suite.boss_hp_ratio(0.6)
windup = capture_ground_warning("sandWallWindup")
check(windup.get("found") is True,
      f"the sand wall windup was reached for the picture ({windup})")
check(windup.get("hazards", 0) >= 1,
      f"the ground warning of the sand wall is there ({windup})")
suite.shot("demo_sand_wall.png")

print("== phase 3 demonstrates the slam with a ground warning ==")
prepare()
# The boss walks through phase 2 first, so the phase 3 demonstration is the
# second one of the fight (a jump over both phases would only demonstrate
# the last phase, see prd.md Edge 6).
suite.boss_hp_ratio(0.6)
suite.boss_scan(4.0, STEP)
suite.boss_hp_ratio(0.3)
scan = suite.boss_scan(SCAN_SECONDS, STEP)
samples = scan["samples"]
boss = suite.boss()
check(boss.get("phase") == 3, f"the boss is in phase 3 ({boss.get('phase')})")
check(boss.get("demoAttack") == "slam",
      f"the demonstrated attack is the slam ({boss.get('demoAttack')})")
shown = boss.get("demoShown") or {}
check(shown.get("slam") is True, f"the phase 3 demonstration happened ({shown})")
check(shown.get("sandWall") is True,
      f"the phase 2 demonstration happened on the way ({shown})")

telegraph_at = first_time(
    samples, lambda s: (s.get("telegraph") or {}).get("active") is True
)
check(telegraph_at is not None, "the boss drew the ground circle of the slam")
telegraph_type = None
for sample in samples:
    if (sample.get("telegraph") or {}).get("active") is True:
        telegraph_type = (sample.get("telegraph") or {}).get("type")
        break
check(telegraph_type == "slam",
      f"the ground circle belongs to the slam ({telegraph_type})")
windup_at = first_time(samples, lambda s: s.get("bossState") == "slamWindup")
check(windup_at is not None, "the boss used the slam windup")
first_attack = first_time(
    samples,
    lambda s: s.get("bossState") not in (None, "arrival", "phaseShift", "phaseIdle"),
)
check(first_attack is not None, "the boss attacked after the phase switch")
if windup_at is not None and first_attack is not None:
    check(first_attack == windup_at,
          f"the demonstration was the first attack of the phase "
          f"({first_attack} == {windup_at})")
hits = [event for event in scan["events"] if "坠击" in (event.get("source") or "")]
if hits:
    hit_at = hits[0]["t"]
    check(telegraph_at is not None and telegraph_at <= hit_at,
          f"the player was hit by the slam after the warning "
          f"({telegraph_at} <= {hit_at})")
else:
    print("  note  the player was not hit by the slam during the scan")
suite.dump("demo_slam.json", {"boss": boss, "scan": scan})

print("== the ground circle of the slam is on the screen ==")
prepare()
suite.boss_hp_ratio(0.6)
suite.boss_scan(4.0, STEP)
suite.boss_hp_ratio(0.3)
windup = capture_ground_warning("slamWindup")
check(windup.get("found") is True,
      f"the slam windup was reached for the picture ({windup})")
check(windup.get("telegraph") == "slam",
      f"the ground circle of the slam is drawn ({windup})")
suite.shot("demo_slam.png")

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("DEMO_ATTACK_OK")
