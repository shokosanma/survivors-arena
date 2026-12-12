# Player (Phase A)

The regression suite of this task lives in `tests/test_readable_feedback/`.
Phase A only **writes** the tests: no runtime was started and nothing was
executed, so every assertion is still red - the implementation does not
exist yet.

## Files

| file | what it is |
|---|---|
| `tests/test_readable_feedback/feedbackkit.py` | the shared fixture: the readers of the runtime state contract, the run fixtures (title -> combat, quiet field, boss, portrait mask), the logic tick (`propagateUpdate` + the CSS animation clock) |
| `tests/test_readable_feedback/assert_pickup_ring.py` | prd.md 1.1 - 1.3 |
| `tests/test_readable_feedback/assert_damage_direction.py` | prd.md 2.1 - 2.3 |
| `tests/test_readable_feedback/assert_boss_intro.py` | prd.md 3.1 - 3.3 |
| `tests/test_readable_feedback/assert_phase_notice.py` | prd.md 4.1 - 4.3 |
| `tests/test_readable_feedback/assert_portrait_notice.py` | prd.md 5.1 - 5.3 |
| `tests/test_readable_feedback/assert_result_panel.py` | prd.md 6.1 - 6.3 |
| `tests/test_readable_feedback/assert_title_info.py` | prd.md 7.1 - 7.3 |
| `tests/test_readable_feedback/test.sh` | the entry point (`PORT` from the environment, the artifacts land in `evidence/`, a failed assertion leaves the runtime alive) |
| `tests/test_readable_feedback/README.md` | the full table of claims, the contract and the screenshot list |

## The claims of every file

* **§1 the pickup ring**: the ring shows the pickup radius (90 px), it grows
  with 拾荒直觉, the ring has no physics body, the magnet radius of the
  experience orbs stays the number of the build (an orb 6 px inside the range
  homes, an orb 6 px outside stays).
* **§2 the direction of a hit**: a monster hits the player from the left and
  from the right, the indicator points at the source in both cases, the two
  directions are opposite, the indicator is gone within 0.8 s, an invulnerable
  hit shows nothing, a hit without a direction points nowhere.
* **§3 the boss arrival**: the notice says 没有时间限制 and that the boss gets
  stronger with the phase and the time, it stays readable for 3 s, it shows up
  once per run (and again in the next run).
* **§4 the phase switch**: the notice names 狂暴 and the number agrees with the
  real number of stacks (phase 2 and phase 3), the new attack of the phase
  shows its windup (a ground telegraph or a windup state of the boss) before
  the player is hit by it for the first time.
* **§5 the portrait mode**: the notice says that the view was widened and that
  the density of the enemies was lowered, and it is readable behind the closed
  mask.
* **§6 the settlement panel**: 狂暴次数 is 0 without a boss, the Boss 战时长 row
  only after a boss, 6 + 6 icon slots with grey empty slots, no english id, a
  comment on a won run, 死于 on a lost run, 主动撤退 on a retreat, m:ss for the
  survival time, the quality tier with 自动.
* **§7 the title screen**: 4:20 (read from `config/director.json`) and 横屏推荐,
  also after a run.

## The Runtime State Contract this suite depends on

**The names are provisional** - `plan.md` has not been written yet.  Only two
new fields are needed:

| field | where | meaning |
|---|---|---|
| `visible` + `radius` | a node `pickup_ring` (or the tag `pickup_ring`, or a `pickupRing` field of the player / hud / game_manager) | the drawn radius of the pickup ring |
| `visible` + `dirX` + `dirY` (+ `remaining`) | a node `damage_indicator` (or the tag, or a `damageIndicator` field of the player / hud / game_manager) | the vector points **at** the source |

Everything else is read from fields that already exist: `build_state.pickupRadius`,
`build_state.pickupRadiusMultiplier`, the boss state (`phase`, `berserkStacks`,
`berserkCount`, `state`), `game_manager.run.elapsedSeconds` and the DOM of the
settlement panel and of the title menu.  The three notices (boss arrival,
phase switch, portrait mode) are read from the **readable text of the page**,
so they need no new state field.

## Claims that need a screenshot (not assertable from the state)

* the ring is a low opacity warm sand outline and not a solid block
  (`evidence/ring_start.png`, `evidence/ring_scavenging.png`),
* the damage indicator is an arrow a player can read at a glance
  (`evidence/damage_left.png`, `evidence/damage_right.png`),
* the unlocked slots show an icon and the locked ones are grey empty slots
  (`evidence/result_defeat.png`).

## An open question for the architect

`prd.md` 2.2 describes the vector of `Player.takeDamage()` as "the vector
from the source to the player" and asks for the opposite vector.  The code
does the other way round: `scripts/Enemy.js:538` hands over `enemy - player`,
the vector that points **at** the source (the knockback of
`scripts/Player.js` uses the same vector).  The assertion follows the player
visible truth of `prd.md` 2.3 ("the direction agrees with the source"): the
indicator has to point at the monster that hit the player.  The test lets a
real monster hit the player and reads the position of that monster, so it
does not depend on the sign of the internal vector.

# Player (Phase A · 按 plan.md 定稿契约对齐)

> 本节**取代**上面的 `# Player (Phase A)`：那一节写在 `plan.md` 落地之前，用的是临时字段名与临时文件名（`assert_damage_direction.py` / `assert_boss_intro.py` / `assert_phase_notice.py`）。architect 的 `plan.md` §5 已定稿，下面的文件与字段名以它为准。

Phase A 仍然**只写测试、不跑运行时**：本轮没有执行 `vibegame run` / `vibegame play` / 任何 `test.sh`，没有启动后台 runtime，所以断言全部还是红的（实现尚未落地）。

## 文件

| 文件 | 对应 prd.md | 覆盖的验收要点 |
|---|---|---|
| `tests/test_readable_feedback/feedbackkit.py` | — | 共享 fixture：Runtime 驱动（复用 `tests/lib/vgrt.py`）、plan.md §5 契约读取器、DOM 读取器、场景 fixture（title→combat / 空场 / Boss / 竖屏遮罩）、逻辑 tick（`sceneTree.propagateUpdate` + CSS 动画时钟） |
| `tests/test_readable_feedback/assert_pickup_ring.py` | §1 | 开局半径 ≈90；跟随玩家；「拾荒直觉」后变大；半径 ≤40 不绘制；不参与判定（无 physics body、无 collider，经验珠吸附半径不变） |
| `tests/test_readable_feedback/assert_damage_indicator.py` | §2 | 受击出现指示且朝向来源；≤0.8s 消失；重复受击刷新不叠加；无敌帧内不触发；零向量只闪烁；真实怪从左/从右命中朝向不同 |
| `tests/test_readable_feedback/assert_notices.py` | §3 + §4a | Boss 登场告知含「没有时间限制」「随阶段与时间变强」；可见 ≥3s；每局一次；阶段 2/3 告知层数 == `boss.berserkStacks`；跨段跳跃只发一次且显示最终层数；层数不超上限 |
| `tests/test_readable_feedback/assert_demo_attack.py` | §4b | 阶段 2 示范 `sandWall`、阶段 3 示范 `slam`；示范带地面预警；预警早于伤害；示范是该阶段第一次攻击 |
| `tests/test_readable_feedback/assert_portrait_notice.py` | §5 | 「视野已放大」「敌人密度已下调」；提示出现时遮罩已关闭（Edge 13） |
| `tests/test_readable_feedback/assert_result_panel.py` | §6 | 狂暴次数 0 也显示；Boss 战时长行（有 / 无）；6+6 图标槽；未解锁 `is-locked` 空槽且无等级；可见文本无英文 id；胜利评语非空；战败「死于」开头；撤退「主动撤退」；存活时长 `m:ss`；画质自动档显示实际档位并注明「自动」；槽位数据缺失按未解锁处理（Edge 11） |
| `tests/test_readable_feedback/assert_title_info.py` | §7 | 「4:20」「横屏推荐」；时长数字 == `config/director.json → boss.startSeconds` 格式化结果；回标题后仍常驻（Terminal 4） |
| `tests/test_readable_feedback/test.sh` | — | 入口：`PORT` 必填、产物只落 `evidence/`、断言失败不杀 runtime |
| `tests/test_readable_feedback/README.md` | — | 覆盖表、契约字段表、需截图清单、测试设计说明 |

旧的三份临时文件（`assert_damage_direction.py` / `assert_boss_intro.py` / `assert_phase_notice.py`）已移到 `.trash/010-*`（可恢复），避免留下两套命名。

## 依赖的 Runtime State Contract（= plan.md §5，字段名已定稿）

| 位置 | 字段 |
|---|---|
| 节点 `pickup_ring` | `radius` / `visible` / `x` / `y` |
| 节点 `damage_indicator` | `visible` / `dirX` / `dirY` / `angle` / `remaining` / `hitCount` / `flashOnly` |
| `overlay.notices.bossIntro` | `visible` / `text` / `showCount` |
| `overlay.notices.phaseNotice` | `visible` / `text` / `stacks` / `showCount` |
| `overlay.notices.portraitNotice` | `visible` / `text` / `showCount` |
| `overlay.resultStats` | `berserkCount` / `bossElapsedSeconds` / `elapsedSeconds` / `qualityTier` / `qualityEffectiveTier` / `comment` |
| `boss` | `demoAttack` / `demoShown{sandWall,slam}` / `telegraph{type,active,x,y,radius}` / `berserkStacks` |
| `wave_director.hazards[].state` | 地面危险体的 `telegraph` / `active` |

DOM 选择器（plan.md §5）：结算行 `.vg-stat-row[data-stat="<key>"] .vg-stat-value`（key：`result`/`elapsed`/`bossTime`/`kills`/`level`/`berserk`/`quality`/`difficulty`/`starterSkill`/`comment`/`deathCause`/`retreat`）、构筑槽 `.vg-build-slots[data-kind="active|passive"] .vg-build-slot[data-slot-id="<id>"]`（`img` / `data-icon-key` / `.vg-build-level` / `.is-locked`）、通知 `#vg-menu-<id>-outer .vg-notice-text`、标题 `#vg-title-info #vg-title-duration` / `#vg-title-orientation`。

## 需要截图 / 状态无法证明的条目

* §1.2「圆环是沙地上的范围圈而不是纯色块」→ 截图 `evidence/ring_start.png` / `ring_scavenging.png`，人工或 VLM 判读。
* §2.2「箭头一眼能读出方向」→ 截图 `evidence/damage_indicator.png`，人工判读。
* §4.3「玩家在第一次被新招命中前已经见过前摇」→ 状态只能证明「预警早于伤害、示范是该阶段第一次攻击」，「玩家已经看见」靠 reviewer 实机试玩。
* §6.3c「未解锁是灰色空槽」→ 状态证明是 `is-locked` + 无等级数字，灰色靠截图 `evidence/result_build_slots.png` 判读。
* §6.3d「评语贴合本局风格」→ 状态只证明非空，审美靠截图 `evidence/result_victory.png`。
* §5.2 / §7.2「文案真的帮玩家理解」→ 状态只证明两条事实出现在文本里，理解度靠 reviewer 实机。

## 断言设计上的取舍

* **不依赖偶然时机**：没有 `sleep`；帧用 `continue -f N`，逻辑用 tick（`propagateUpdate`），同一串输入总是同一状态。
* **时间类只断言上限**：`remaining <= 0.8` + 推进若干帧后 `visible == false`，不写死毫秒（引擎规范也要求 `continue` 只保证帧数）。
* **无敌帧**：两次直接伤害之间用 `player.debugSetInvuln(0)` 清窗口；观察期间用 `debugSetInvuln(999)` 让玩家活着。
* **方向约定**：prd.md §2.2 的向量是「来源 → 玩家」，指示器要取反；真实伤害路径靠 `Player.takeDamage(..., sourcePoint)` 传来源坐标，所以怪从左打 → `dirX < 0`、从右打 → `dirX > 0`。`angle` 的 y 轴朝向（屏幕向下 vs 契约的逆时针为正）属于渲染细节，断言只要求它与 `dirX/dirY` 一致。
* **共享 runtime 的副作用**：结果面板用例把画质档位与初始技能写进了 localStorage，文件末尾都恢复成项目默认（`auto` / `random`）。

## Phase B 的运行方式

```bash
export PORT=8765
export NO_PROXY="127.0.0.1,localhost,0.0.0.0"
tests/test_readable_feedback/test.sh
```

失败时 runtime 保持存活，可在失败帧上直接 `vibegame play --port 8765 snapshot` 复查。

## 本轮做过的静态自检（没有执行任何测试）

* 所有 Python 文件 `ast.parse` 通过；断言文件引用的 `Suite` 成员与 `feedbackkit` / `vgrt` 的导出名逐一核对通过。
* `feedbackkit.py` 里的 DOM helper JS 抽出后 `node --check` 通过。
* `bash -n test.sh` 通过。

# Lead（编排者）—— 任务 010 阶段记录

## 任务定位

用户本轮未提新需求。本任务由 lead 逐条核对 GDD v1.3《玩家可见》两张表与《结算界面必须展示的信息》表，
识别出**已写死但代码未落地**的 8 条可读性缺口，全部为**只增不改**的呈现层补全。

- PRD：`prd.md`（lead 编写，7 个 Feature Spec + 15 条 Edge Cases + 5 条 Terminal States）
- plan.md：`plan.md`（architect-010-readable-feedback 产出，含 Runtime State Contract 与 Verification Plan）
- context.json：已配置 all / programmer / auditor / player 四份注入清单
- 可复用规范：`.vibegame/spec/systems/readability-feedback.md`（新）

## Lead 对 architect §9 的 11 条 Risks 的裁决

| # | 议题 | 裁决 | 依据 |
|---|---|---|---|
| R1 | 告知条是否冻结世界 | **不冻结**（`pausesGame: false`），且**定位在屏幕上方**不遮挡战场中央 | 冻结 3s 会把阶段切换的 1.5s 无敌窗口拉长 = 改判定，违反 Terminal State 5；玩家在 Boss 登场瞬间需要立刻知道规则并开始躲 |
| R2 | Edge 5「无敌期间残留」 | 指示器 0.7s ≤ `hurtInvuln` 0.8s；无敌帧内 `hitCount` 不增长 | "受击即显示"与"无敌期间完全不显示"自相矛盾（受击必然开启无敌帧），功能不可实现；原意是"无敌帧内不重复触发"，由 `takeDamage` 早退保证 |
| R3 | 新招前摇示范强度 | **真实释放**（阶段 2 沙墙 / 阶段 3 坠击），**参数全不改，只改首次释放时机**，只发生一次 | GDD 原话是"新攻击**被释放**的一次明确前摇示范"；只画预警圈是"预告"不是"示范"，玩家第一次吃招仍措手不及 |
| R4/R5 | 圆环与箭头视觉规格 | 由 architect 自选：圆环暖沙 `0xd8b57e` / 线宽 2 / alpha≈0.5 / 16 段刻度 / depth 1；箭头填充三角+尾线 / 20px / 距中心 34px / 暖红 `0xd8603c` / depth 31 且**跟随玩家** | PRD 只规定语义不给数值 |
| R6 | 胜利评语规则 | 按已解锁等级最高的主动技能查固定表（6 句 + 1 句兜底），不引入随机；**兜底句也必须是风格评语** | PRD §6.2(d) 要求"恒非空"且是"本局风格评语" |
| R7 | `data-slot-id` 是否保留英文 id | **保留为属性**；可见文本不得出现内部 id | 供测试按 id 选槽；断言须查 `innerText` 不查 `innerHTML` |
| R8 | `run.qualityTier` 时机 | 每帧在 combat 状态同步 | 结算要显示"本局实际使用"的档位，自动降档发生在局内时也要计入（Edge 15） |
| R9 | 通知计数是否按局清零 | **按局清零**：`GameManager._resetRun()` 调 `overlay.resetNoticeCounters()`，`showCount` 绝对值 = 本局次数 | Terminal State 1 是"每局一次"；相对判断易漏测 |
| R10 | 事件冒泡 | 已核实 `engine/Node.js` 的 `emit()` 向 parent 冒泡（`this.parent.emit(event, {...})`），GameManager 是所有战斗节点的祖先 | 方案成立 |
| R11 | 零新增资产 | 确认。12 个 `ui_icon_*` 全部已在 manifest 登记且文件存在 | 实现中若发现不符须回报，不得用 TODO 掩盖 |

## Lead 对 PRD 的唯一改动

PRD §6.2(c) 按 R7 精确化：「**可见文本**中不得出现 `returning_blades` 这类内部 id；`data-slot-id` 这类**属性**可以保留」。
其余 PRD 未动（PRD 是 lead 拥有的产品输入，架构问题不下塞给下游）。

## 实现状态（Route A，architect 自实现）

改动规模：`scenes/main.scene.json` + 10 个脚本（`+451 / -42`），新增 3 个脚本 + 7 个断言文件 + 1 个可复用规范。

| 落点 | 内容 |
|---|---|
| `scripts/PickupRadiusRing.js`（新） | 地面层描边圆环（depth 1，暖沙色 + 16 段刻度），每帧读 `build_state.pickupRadius`；无 physics body，**不参与判定**；半径 ≤40 / 未就绪时不绘制不抛错 |
| `scripts/DamageDirectionIndicator.js`（新） | 受击方位箭头（depth 31，填充三角 + 尾线），0.7s 计时、末段淡出、重复受击刷新不叠加、零方向只闪烁无方向；**跟随玩家**不留在原地 |
| `scripts/resultText.js`（新） | 纯函数 `formatClock` / `qualityLabel` / `victoryComment` / `deathCauseLabel` |
| `scripts/Player.js` | `takeDamage()` 增加第 5 参 `sourcePoint`（来源世界坐标），伤害结算后调用 `damage_indicator.showDirection()`；**击退向量语义未变** |
| `scripts/Enemy.js` / `EnemyHazard.js` / `EnemyProjectile.js` / `enemyBehaviors.js` / `BossEnemy.js` | 5 处伤害调用点补传 `sourcePoint`，使箭头指向真正来源（比"取反击退向量"更精确） |
| `scripts/BossEnemy.js` | `_updatePhase()` 逐段补层后 `emit('boss_phase_changed')`（跨段只发一次、报最终层数）；`_runDemoAttack()` 走原有 `_startCooldown` + `_beginAttack` 路径做新招示范；`runtimeState()` 增 `demoAttack` / `demoShown` / `telegraph` |
| `scripts/GameManager.js` | 监听 `boss_spawned` / `boss_phase_changed` → `overlay.showNotice()`；`enterPortraitDegraded()` 遮罩关闭后发竖屏提示；`update()` 每帧同步 `run.qualityTier` / `qualityEffectiveTier`；`endRun()` 追加 `bossElapsedSeconds` / 画质 / 评语 / `result`；`_resetRun()` 调 `resetNoticeCounters()` |
| `scripts/OverlayMenus.js` | 通知层（`showNotice` / `resetNoticeCounters` / `runtimeState().notices`）；结算面板重写（`[data-stat]` 行、6+6 图标槽、灰化空槽、m:ss、Boss 战时长、狂暴次数恒显、画质"高（自动）"、死于/主动撤退/评语三态）；标题信息块 `#vg-title-info` |
| `scenes/main.scene.json` | 新增 `pickup_ring` / `damage_indicator` 两个纯脚本节点；三条通知菜单（均 `pausesGame: false`） |

## 已完成的验证

- `vibegame check .` **PASSED**（6 条 warning 为存量误报：三个脚本继承 `modules/` 下的模块，非本任务引入）。
- PRD → GDD 一致性：architect 逐条核对，结论一致（见 plan.md §0 对照表）。
- 零新增资产：12 个 `ui_icon_*` 全部已在 manifest 登记且文件存在。
- 判定未被改动（lead 自查 + auditor 复核中）：狂暴算法、Boss 参数、难度排除名单 `{boss, splitter_child}`、经验珠吸附逻辑均未动。

## 未完成 / 下一步（配额受限中断）

1. **auditor-010-readable-feedback**（pane %101）：静态审查进行中，尚未回报。已交代逐条对照 7 个 Feature Spec / 15 条 Edge Cases、
   Runtime State Contract 与 player 读取器的字段名对齐、判定未被改动的核对、lead 六条裁决的落实情况。
2. **player Phase B**（pane %100）：运行时验证未开始。Phase A 已交付 7 个断言文件（未跑运行时，断言当前必然全红）。
   Phase B 需跑 `tests/test_readable_feedback/test.sh`（`PORT=8765`，host `127.0.0.1`，`NO_PROXY="127.0.0.1,localhost,0.0.0.0"`）
   并产出 `evidence/pickup_ring.png` / `evidence/damage_indicator.png` 两张视觉证据（形状可读性属 Untestable，需人工判读）。
3. **既有套件复核**：`tests/test_hud_menus/` 的结算 DOM 结构发生变化（新增 `data-stat` / 构筑槽），player 需复核既有截图断言。
4. **全量回归**：10 个既有套件 + 新套件，Phase B 之后跑。
5. 验收后 `vibegame lead task modify 010-readable-feedback -k status -v done`。

## 中断原因

codex 团队（reviewer / auditor / player）共用 MiniMax Token Plan，本轮 5 小时窗口余量降至 15%。
按 `orchestrator.md`《Token Plan Quota》：额度耗尽时**改派 claude 侧**（architect / programmer / designer / artist，独立额度池）或**结束本轮**，
不得在额度将尽时空转轮询。窗口重开时间：2026-12-13 01:16:42（周额度余 31%）。
