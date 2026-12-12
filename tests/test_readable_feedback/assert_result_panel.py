"""Task 010 section 6: the settlement panel (prd.md 6.2 a - f, 6.3).

The acceptance points of prd.md 6.3:

  * a run that dies before the boss still shows the number of berserk pulses
    (as 0) and no "boss fight" row (Edge 8),
  * a run that reached the boss shows the length of the boss fight,
  * the final build is six active slots plus six passive slots, each with an
    icon; a slot that was not unlocked is a grey empty slot and the panel
    does not show an English id,
  * a won run has a comment, a lost run has a death cause that starts with
    "死于" and a retreated run says "主动撤退" (Edge 9),
  * the length of the run is written as m:ss,
  * the quality row shows the tier that was really used and marks the
    automatic tier with "自动" (Edge 15).

The DOM contract of plan.md section 5 is used:

  * the rows: `.vg-stat-row[data-stat="<key>"] .vg-stat-value` with the keys
    result / elapsed / bossTime / kills / level / berserk / quality /
    difficulty / starterSkill / comment / deathCause / retreat,
  * the slots: `.vg-build-slots[data-kind="active|passive"]
    .vg-build-slot[data-slot-id="<id>"]` with an `img`, a `data-icon-key` and
    a `.vg-build-level`.

The "grey empty slot" is a visual claim: the state proof is the `is-locked`
class, the picture is `result_build_slots.png`.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check  # noqa: E402
from feedbackkit import ICON_KEYS, PASSIVE_IDS, SKILL_IDS, Suite  # noqa: E402

suite = Suite(EVIDENCE)

CLOCK = re.compile(r"^\d+:[0-5]\d$")
STARTER = "returning_blades"


def stat(rows, key, chinese=None):
    """The value of a settlement row.

    The `data-stat` key of plan.md section 5 is the primary way to find a
    row; the Chinese label is the fallback, so a different label does not
    break the test while a missing row still does.
    """
    if key in (rows.get("stats") or {}):
        return rows["stats"][key]
    if chinese:
        for row in rows.get("rows") or []:
            if chinese in (row.get("key") or ""):
                return row.get("value")
    return None


def row_exists(rows, key, chinese=None):
    if key in (rows.get("stats") or {}):
        return True
    if chinese:
        for row in rows.get("rows") or []:
            if chinese in (row.get("key") or ""):
                return True
    return False


def kill_the_player(source="沙尘的接触"):
    """The player dies, so the run ends with a settlement panel."""
    suite.rt.eval(
        "const p = sceneTree.nodes.get('player');"
        "p.debugSetInvuln(0);"
        "p.takeDamage(9999, 1, 0, %s);"
        "return 'ok';" % ("'%s'" % source)
    )
    suite.rt.continue_frames(3)


def freeze_the_player():
    suite.rt.eval("sceneTree.nodes.get('player').debugSetInvuln(999); return 'ok';")


print("== a run that dies before the boss ==")
suite.reset()
suite.start_combat(starter=STARTER)
suite.quiet_field()
suite.tick(65.0)            # the run lasts more than a minute
freeze_the_player()
kill_the_player("沙尘的接触")
rows = suite.result_rows()
check(rows is not None, f"the settlement panel is in the DOM ({rows})")
check(rows.get("visible") is True, f"the settlement panel is on the screen ({rows})")
suite.dump("result_death.json", rows)

berserk = stat(rows, "berserk", "狂暴")
check(berserk is not None, f"the berserk row exists ({rows.get('rows')})")
check((berserk or "").strip() == "0",
      f"the berserk row shows 0 ({berserk})")
check(not row_exists(rows, "bossTime", "Boss"),
      f"there is no boss fight row ({rows.get('rows')})")

elapsed = stat(rows, "elapsed", "存活时长")
check(elapsed is not None, f"the elapsed row exists ({rows.get('rows')})")
check(bool(CLOCK.match((elapsed or "").strip())),
      f"the elapsed time is written as m:ss ({elapsed})")
minutes = int((elapsed or "0:00").split(":")[0])
check(minutes >= 1, f"the run really lasted more than a minute ({elapsed})")

death = stat(rows, "deathCause", "死因")
check(death is not None, f"the death cause row exists ({rows.get('rows')})")
check((death or "").startswith("死于"),
      f"the death cause starts with 死于 ({death})")
check("沙尘的接触" in (death or ""),
      f"the death cause names the source ({death})")
suite.shot("result_death.png")

print("== the final build: six active and six passive slots ==")
slots = suite.result_slots()
check(slots is not None, f"the build slots are in the DOM ({slots})")
groups = {group["kind"]: group["slots"] for group in (slots.get("groups") or [])}
check(len(groups.get("active") or []) == 6,
      f"there are six active slots ({len(groups.get('active') or [])})")
check(len(groups.get("passive") or []) == 6,
      f"there are six passive slots ({len(groups.get('passive') or [])})")
for kind in ("active", "passive"):
    for slot in groups.get(kind) or []:
        check(slot.get("hasIcon") is True,
              f"the slot {slot.get('id')} has an icon ({slot})")
        check((slot.get("iconKey") or "").endswith(slot.get("id") or ""),
              f"the icon of {slot.get('id')} belongs to it ({slot.get('iconKey')})")
active = {slot["id"]: slot for slot in groups.get("active") or []}
passive = {slot["id"]: slot for slot in groups.get("passive") or []}
check(set(active) == set(SKILL_IDS), f"the active slots are the six skills ({sorted(active)})")
check(set(passive) == set(PASSIVE_IDS), f"the passive slots are the six passives ({sorted(passive)})")

unlocked = [slot for slot in slots.get("slots") or [] if not slot.get("locked")]
locked = [slot for slot in slots.get("slots") or [] if slot.get("locked")]
check(len(unlocked) == 1, f"only the starter skill is unlocked ({len(unlocked)})")
check(unlocked and unlocked[0]["id"] == STARTER,
      f"the starter skill is the unlocked one ({unlocked})")
check(unlocked and unlocked[0]["level"].strip() != "",
      f"the unlocked slot shows its level ({unlocked})")
check(len(locked) == 11, f"the other eleven slots are locked ({len(locked)})")
for slot in locked:
    check(slot.get("level").strip() == "",
          f"the locked slot {slot.get('id')} shows no level ({slot})")
suite.dump("result_build_slots.json", slots)
suite.shot("result_build_slots.png")

print("== the panel shows no English id ==")
panel_text = slots.get("text") or ""
for skill_id in list(SKILL_IDS) + list(PASSIVE_IDS):
    check(skill_id not in panel_text,
          f"the panel does not show the id {skill_id}")
check("undefined" not in panel_text.lower(),
      f"the panel shows no undefined ({panel_text[:200]})")

print("== a missing slot counts as not unlocked (Edge 11) ==")
suite.rt.eval(
    "sceneTree.nodes.get('overlay').updateResultFields({"
    "resultLabel: '撤退', elapsedSeconds: 61, kills: 0, level: 1, xp: 0, xpToNext: 0,"
    "pickups: 0, hp: 10, maxHp: 100, deathCause: '', berserkCount: 0,"
    "bossElapsedSeconds: 0, qualityTier: 'auto', qualityEffectiveTier: 'high',"
    "difficultyLabel: '普通', starterSkillLabel: '回旋刃', modeLabel: '',"
    "skills: {returning_blades: 1}, passives: {}});"
    "return 'ok';"
)
slots = suite.result_slots()
groups = {group["kind"]: group["slots"] for group in (slots.get("groups") or [])}
check(len(groups.get("active") or []) == 6,
      f"the missing ids do not shorten the list ({len(groups.get('active') or [])})")
check(len(groups.get("passive") or []) == 6,
      f"the missing ids do not shorten the list ({len(groups.get('passive') or [])})")
missing = [slot for slot in slots.get("slots") or []
           if slot.get("id") != STARTER and not slot.get("locked")]
check(not missing, f"the missing ids are locked slots ({missing})")
check("undefined" not in (slots.get("text") or "").lower(),
      f"the panel shows no undefined ({slots.get('text')})")

print("== a run that reached the boss shows the boss fight length ==")
suite.reset()
suite.start_combat(starter=STARTER)
suite.quiet_field()
suite.summon_boss()
freeze_the_player()
suite.tick(70.0)
kill_the_player("深渊监工的挥击")
rows = suite.result_rows()
boss_time = stat(rows, "bossTime", "Boss")
check(boss_time is not None, f"the boss fight row exists ({rows.get('rows')})")
check(bool(CLOCK.match((boss_time or "").strip())),
      f"the boss fight length is written as m:ss ({boss_time})")
suite.dump("result_boss_time.json", rows)

print("== a retreated run says 主动撤退 ==")
suite.reset()
suite.start_combat(starter=STARTER)
suite.quiet_field()
suite.rt.eval(
    "sceneTree.nodes.get('overlay')._handleAction('pause', 'retreatResult');"
    "return 'ok';"
)
suite.rt.continue_frames(3)
rows = suite.result_rows()
panel_text = rows.get("text") or ""
check("主动撤退" in panel_text, f"the panel says 主动撤退 ({panel_text})")
retreat = stat(rows, "retreat", "撤退")
check(retreat is not None and "主动撤退" in retreat,
      f"the retreat row says 主动撤退 ({retreat})")
check(not row_exists(rows, "deathCause", "死因"),
      f"there is no empty death cause row ({rows.get('rows')})")
suite.dump("result_retreat.json", rows)
suite.shot("result_retreat.png")

print("== a won run has a comment ==")
suite.reset()
suite.start_combat(starter=STARTER)
suite.quiet_field()
suite.summon_boss()
freeze_the_player()
suite.tick(70.0)
suite.kill_boss()
suite.rt.continue_frames(4)
rows = suite.result_rows()
check(rows is not None and rows.get("visible") is True,
      f"the settlement panel is on the screen ({rows})")
comment = stat(rows, "comment", "评语")
check(comment is not None, f"the comment row exists ({rows.get('rows')})")
check((comment or "").strip() != "", f"the comment is not empty ({comment})")
check(not row_exists(rows, "deathCause", "死因"),
      f"a won run has no death cause row ({rows.get('rows')})")
suite.dump("result_victory.json", rows)
suite.shot("result_victory.png")

print("== the quality row shows the tier that was used ==")
suite.reset()
suite.rt.eval(
    "sceneTree.nodes.get('game_manager').setQualityTier('auto'); return 'ok';"
)
suite.start_combat(starter=STARTER)
suite.quiet_field()
freeze_the_player()
kill_the_player("沙尘的接触")
rows = suite.result_rows()
quality = stat(rows, "quality", "画质")
check(quality is not None, f"the quality row exists ({rows.get('rows')})")
check(any(word in (quality or "") for word in ("高", "中", "低")),
      f"the quality row shows the effective tier ({quality})")
check("自动" in (quality or ""),
      f"the quality row marks the automatic tier ({quality})")
stats = suite.result_stats()
check(stats.get("qualityTier") == "auto",
      f"the run used the automatic setting ({stats.get('qualityTier')})")
check(stats.get("qualityEffectiveTier") in ("high", "medium", "low"),
      f"the run knows the effective tier ({stats.get('qualityEffectiveTier')})")
suite.dump("result_quality.json", {"rows": rows, "stats": stats})
# The shared runtime stays in the state the other suites expect: the
# automatic quality tier and the random starter skill are the defaults of
# the project, both of them are kept in the local storage.
suite.rt.eval(
    "sceneTree.nodes.get('game_manager').setQualityTier('auto'); return 'ok';"
)
suite.rt.eval(
    "sceneTree.nodes.get('game_manager').setStarterSkillSelection('random');"
    "return 'ok';"
)

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("RESULT_PANEL_OK")
