# Game Guide

Quick reference for testing the agent. Read before testing.

---

## How to Run

```bash
vibegame run .
```

---

## Core Gameplay

**深渊狩猎** — a survivors-like arena hunt. You stand in the ruins of a sunken
temple, walk the field on foot and let your skills do the killing. The
campaign runs 4:20; the boss 深渊监工 wakes at the end of it. You win by
killing the boss.

**Player Actions:**
- Move with `WASD` / the arrow keys (there is no attack key — the skills fire
  on their own cooldown).
- Dash with `Space` / `Shift` (short invulnerable burst, on a cooldown).
- Pick one of three upgrade cards when the level-up overlay opens.
- The boss bar at the bottom shows three segments; the segment borders are
  the berserk marks (see 狂暴 below).

**Game Over Conditions:**
- **Win**: the boss 深渊监工 reaches 0 HP.
- **Lose**: the player reaches 0 HP. The player may also leave the run early
  through the pause menu (撤退并结算) — that is a settlement, not a victory.

**Controls:**
- `WASD` / arrows — move
- `Space` / `Shift` — dash
- `Esc` — pause menu (the difficulty tier and the starter skill are **read
  only** there; they can only be changed on the title screen)

---

## Run Setup (title screen)

Three things are chosen on the title screen, before the run starts:

| Option | Values | Storage key |
|---|---|---|
| 难度档位 | 行沙 (easy) / 拾荒 (normal, default) / 监工 (hard) | `survivors:difficulty` |
| 初始技能 | 随机 (default) / 回旋刃 / 链式闪电 / 灼热领域 / 追猎蜂群 / 冰封新星 / 血镰 | `survivors:starterSkill` |
| 画质档位 | auto / high / medium / low | `survivors:quality` |

- The difficulty scales **the monsters and the experience only** — the
  player's HP, speed, dash, damage and cooldowns never change.
- The starter skill starts at **Lv1**; it is a starting point, not a gift.
  The player still gets the same number of three-card choices.
- The settlement screen shows the tier and the starter skill of the run.

---

## Units / Characters

| Unit | Strong Against | Weak Against | Range | Notes |
|---|---|---|---|---|
| 玩家 (player) | — | — | — | 100 HP, dash with i-frames |
| 冲刺兽 (charger) | — | — | contact | charges in straight lines |
| 分裂体 (splitter) | — | — | contact | splits into two children on death |
| 爆囊 (bladder) | — | — | contact | explodes when it dies |
| 盾卫 (shieldbearer) | — | — | contact | its **front 120°** takes zero damage |
| 沙壳 / 空陶瓮 / 碎陶片 / 沙尘 | — | — | contact | low threat fillers, no abilities |
| 深渊监工 (boss) | — | — | melee + storm | three HP segments, three phases |

---

## Skills (active)

Six active skills, five levels each. Every skill has a **shape change** at
Lv2 — that is the first real power spike.

| Skill | Lv2 shape |
|---|---|
| 回旋刃 returning_blades | orbit radius 90 → 120, 2 → 3 blades |
| 链式闪电 chain_lightning | chain range 180 → 240, 3 → 4 jumps |
| 追猎蜂群 stinger_swarm | blast radius 40 → 70, 3 bees |
| 灼热领域 scorching_field | burning field |
| 冰封新星 frost_nova | freezing nova |
| 血镰 blood_scythe | blood scythe |

Six passives (swift_stride, bloodline, scavenging_intuition, swift_casting,
fatal_weakness, sharpening) fill the other cards. The card pool has **three
slots**: the depth guarantee (an object at Lv3+ offers its next level), the
owned guarantee, and one free slot. A maxed out object never shows up.

---

## Boss 狂暴 (berserk) — the only time pressure

The boss has **no hard time limit**. The pressure is the berserk:

- **Phase track**: entering phase 2 means at least 1 stack, phase 3 at least 2
  — so every kill of the boss sees at least two berserks.
- **Time track**: one stack every 45 s on the normal tier (60 s on 行沙,
  30 s on 监工); after the third stack the interval tightens to 30 s.
- A berserk only changes the attack rate and the damage — never the range,
  the wind-up or the telegraphs.

Four signals announce a berserk: the boss glows red, the screen flashes red,
a sound plays, and the boss bar shows the 狂暴 mark with the counter.

---

## What to look for when testing

- The boss bar has **three segments**; the segment borders are the berserk
  marks.
- The pause menu shows the tier and the starter skill as **read-only rows**.
- The settlement screen shows the tier and the starter skill of the run.
- Ordinary monsters keep spawning during the boss phase, but **nothing drops
  experience any more** — the orbs of the quiet phase are settled at the
  boss' arrival.
- The four fillers never announce themselves: no name banner, no new-beat
  slot.
