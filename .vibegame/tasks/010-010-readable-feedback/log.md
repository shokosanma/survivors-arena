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

# Auditor

> 静态审查（不跑运行时、不跑测试套件）。审查对象 = 提交 `0d2ecfc`。
> `vibegame check .` → **PASSED with 6 warning(s)**，6 条全是存量误报（`OverlayMenus`/`XpOrb`/`UpgradeChoice` 继承 `modules/` 下的模块），本任务新增的 3 个脚本与场景新增节点**未引入任何新 warning**。

## 0. 审查范围
读了 `prd.md`（7 Feature Spec / 15 Edge Cases / 5 Terminal States）、`plan.md`（§1 方案、§2 文件清单、§5 Runtime State Contract、§6 Verification Plan）、`log.md`（Player Phase A）、`context.json`、`.vibegame/spec/systems/readability-feedback.md`、`.vibegame/spec/contracts/game_overlay.md`、`.vibegame/spec/design/patterns/ui-conventions.md`、`modules/GameOverlayModule.js`、`modules/index.md`。
变更面 = `git show 0d2ecfc` 全量 + `tests/test_readable_feedback/` 全部读取器（只读，未执行）。

## 1. Feature Spec 逐条覆盖结论

| # | Feature Spec | 结论 | 证据 |
|---|---|---|---|
| §1 | 拾取范围边界可视化 | **覆盖** | `scripts/PickupRadiusRing.js`：每帧读 `build_state.pickupRadius`（`BuildState.js:126` getter = `playerCfg.pickupRadius ?? 90` × 倍率）——与 `XpOrb.js:119` 吸附判定**同一个数**；`strokeCircle` 只描边 + 16 段刻度，暖沙 `0xd8b57e` / alpha 0.5 / 线宽 2，depth 1；节点无 visual 无 collider → 无物理体、不参与判定；`GameManager.getSceneState()`（:143）存在 → 战斗态门控成立 |
| §2 | 伤害来源方位指示 | **覆盖** | `scripts/DamageDirectionIndicator.js`：`LIFETIME = 0.7`（≤ 0.8）；**填充三角 + 尾线**（非纯色矩形）、depth 31、每帧跟随玩家坐标；零向量 → `flashOnly = true` / `angle = null` / 只画闪烁圈（不显随机方向）；`Player.takeDamage()` 在 `DEAD` / `invulnerable` / `dmg<=0` 三道早退**之后**才调用 `damage_indicator.showDirection(...)`；单一 Graphics 实例 → 刷新不叠加 |
| §3 | Boss 登场规则告知 | **覆盖** | `scenes/main.scene.json` 新增 `bossIntro` 菜单（`pausesGame: false`）；`GameManager.js:82` `on('boss_spawned')` → `overlay.showNotice('bossIntro', '深渊监工 登场 · Boss 战开始了 · 没有时间限制 · 但它会随阶段与时间变强', 4)`；4s ≥ 3s；文案同时含「没有时间限制」「随阶段与时间变强」 |
| §4 | 阶段切换告知狂暴层数 + 新招前摇示范 | **覆盖** | 告知：`BossEnemy._updatePhase()`（:944）在 `_applyPhaseFloor(crossed)`（:957，**逐段补层在先**）之后才 `emit('boss_phase_changed', {…, berserkStacks})`（:966）→ 跨段跳跃报的是**最终层数**、一次切换**只 emit 一次**；`GameManager.js:92` 监听 → `showNotice('phaseNotice', '狂暴 ×N · 深渊监工进入「沙暴」阶段', 3.5, { stacks })`。示范：`_runDemoAttack()`（:574）阶段 2 → `sandWallWindup`、阶段 3 → `slamWindup`，**参数全部取自既有 config**（`_phaseConfig('p2').sandWall` / `p3.slam` 的 `telegraphSeconds` + `cooldownSeconds`），`_demoPending` 由 `_updatePhaseIdle()` **第一件事**释放（早于该阶段任何其它攻击），`_demoShown` 保证只一次 |
| §5 | 竖屏降级规则提示 | **覆盖** | `GameManager.js:341–356` `enterPortraitDegraded()`：先 `this._dismissPortraitMask()`（关遮罩）**再** `showNotice('portraitNotice', '竖屏降级模式 · 视野已放大以保证预警可见 · 敌人密度已下调', 4.5)` → Edge 13 成立；文案含「视野已放大」「敌人密度已下调」 |
| §6 | 结算面板补全 (a)–(f) | **覆盖** | (a) `berserk` 行**恒显示** `String(stats.berserkCount ?? 0)`；(b) `bossTime` 行仅 `Number(stats.bossElapsedSeconds) > 0` 时出现；(c) `_appendBuildRows()` 固定渲染 `SKILL_DEFS`(6) + `PASSIVE_DEFS`(6)，顺序与 `config/skills.json` / `config/passives.json` **完全一致**，每槽 `ui_icon_<id>`（12 个 manifest key 与 `assets/ui/icon_*.png` **全部存在**）、未解锁 → `is-locked` + `grayscale` + **不渲染等级**；(d) 末行三分支 victory→`comment` / retreat→「主动撤退」/ else→`死于 <来源>`；(e) `formatClock()` → `m:ss`；(f) `qualityLabel()` → 高/中/低，auto 时附「（自动）」 |
| §7 | 标题界面时长与横屏提示 | **覆盖** | `OverlayMenus.js:311–318`：`#vg-title-info` → `#vg-title-duration`（`formatClock(directorCfg.boss.startSeconds)` = `4:20`）+ `#vg-title-orientation`（「横屏推荐（竖屏会进入降级模式：视野更大、敌人更少）」）；`ready()` 里 `await loadJson('config/director.json')`；**代码内无 `260` 字面量**（grep 命中的 `260px` 是面板 CSS） |

## 2. Edge Case 逐条覆盖结论

| # | Edge Case | 结论 | 依据 |
|---|---|---|---|
| 1 | 圆环与技能视觉冲突 | 覆盖 | depth 1（低于危险预警 2 / 敌人 25 / 技能 27–29 / 玩家 30），只描边不填充 |
| 2 | `pickupRadius` 为 0 / 未就绪 | 覆盖 | `update()` 中 `!Number.isFinite(radius) \|\| radius <= MIN_RADIUS(40)` → `_hide()`（clear + `visible=false`），**不画点、不抛错**（`build` 缺失时 `Number(undefined)` = NaN → 同样走隐藏分支） |
| 3 | 零方向伤害 | 覆盖 | `showDirection()` 中 `length <= EPS` → `flashOnly = true` / `angle = null` / 只画闪烁圈，**不显示随机方向** |
| 4 | 多段伤害连续受击 | 覆盖 | 单一 Graphics 实例 + `_hitCount += 1` + `_remaining` 重置 = 刷新不叠加；`findByTag('damage_indicator')` 恒为 1 |
| 5 | 无敌帧内伤害 | 覆盖 | `takeDamage()` 在 `invulnerable` 处 `return false`，**根本不会调用**指示器 → `hitCount` 不增长；0.7s < `hurtInvuln` 0.8s → 不会在无敌期残留 |
| 6 | Boss 阶段跨段跳跃 | 覆盖 | `_applyPhaseFloor(crossed)` 循环在 emit **之前** → 告知携带**最终**层数；一次 `_updatePhase` 一次 emit → **只发一次**告知 |
| 7 | 狂暴已达上限 | 覆盖 | `_addBerserkStack()` 仍 `Math.min(stacks + 1, maxStacks)` 封顶；告知读的是 `berserkStacks` 实际值 → 不会显示超上限数值 |
| 8 | 未进 Boss 战就结算 | 覆盖 | `bossTime` 条件 `> 0` → **不显示该行**（不是 `0:00`）；`berserk` 行显示 `0` |
| 9 | 撤退没有死因 | 覆盖 | 末行按 `result` 分支，撤退走 `retreat`「主动撤退」，不出现空死因行 |
| 10 | 胜利没有死因 | 覆盖 | 胜利走 `comment` 行，**不出现**「死于 …」 |
| 11 | 槽位数据缺失 | 覆盖 | `const level = Number(levels?.[def.id]) \|\| 0` → 缺 id ⇒ level 0 ⇒ `locked` ⇒ `is-locked` + 不渲染等级 + 图标灰化 → **不出现 `undefined`** |
| 12 | 拾荒直觉后圆环突变 | 覆盖 | 圆环每帧读含倍率的 `pickupRadius` → 抽到后**立即**变大 |
| 13 | 竖屏提示与竖屏遮罩 | 覆盖 | 遮罩先关（`hideMenu('portrait')`）再发通知；`OverlayMenus.hideMenu(id)` 只隐藏**该**菜单，不会连带隐藏通知 |
| 14 | 标题时长与配置一致 | 覆盖 | 读 `config/director.json → boss.startSeconds` 运行时算出，代码内无常量 |
| 15 | 画质在结算时已被改过 | 覆盖 | `GameManager.update()` 在 `_state !== 'combat'` 时早退 → 画质**只在战斗中**每帧同步到 `run.qualityTier/qualityEffectiveTier`；结算面板读的是 `this.run.*` |

**Terminal States**：1 成立（`boss_spawned` 每局一次 + `resetNoticeCounters()` 按局清零）；2 成立（`BossEnemy.takeDamage()` 在 `this.dead` 时早退 → 死后不再 emit 阶段/狂暴提示）；3 成立（结算行与槽位全部在 DOM 中，`data-stat` / `data-slot-id` / `data-kind` / `data-icon-key` 齐备）；4 成立（标题信息块在 `ready()` 里建一次，回标题不重建不删除）；5 成立（见第 4 节）。

## 3. Runtime State Contract ↔ 实现 ↔ player 读取器（三方对齐）

| plan.md §5 字段 | 实现位置 | player 读取器（`tests/test_readable_feedback/feedbackkit.py`） | 对齐 |
|---|---|---|---|
| `pickup_ring.radius/visible/x/y` | `PickupRadiusRing.runtimeState()` | `RING_NODE = "pickup_ring"`（:85）+ 文档注释 :17 | ✅ |
| `damage_indicator.visible/dirX/dirY/angle/remaining/hitCount/flashOnly` | `DamageDirectionIndicator.runtimeState()` | `INDICATOR_NODE = "damage_indicator"`（:86）+ :18–21 + `assert_damage_indicator.py:107` 逐字段列举 | ✅ |
| `notices.bossIntro.visible/text/showCount` | `OverlayMenus._noticeState()` + `runtimeState().notices`（:1049） | :22、:648–654 | ✅ |
| `notices.phaseNotice.stacks` | `showNotice(..., { stacks })`（:219）→ `_noticeState()` 展开 `...meta` | :23–24；`assert_notices.py:113` 比对 `state["stacks"] == boss["berserkStacks"]` | ✅（`GameManager.js:92` 把 `data.berserkStacks` 传进 meta） |
| `notices.portraitNotice.visible/text/showCount` | 同上 | :25–26 | ✅ |
| `resultStats.berserkCount/bossElapsedSeconds/elapsedSeconds/qualityTier/qualityEffectiveTier/comment` | `endRun()` 组装（`GameManager.js:309–316`）+ `updateResultFields()` 存 `this._resultStats` | :26–27、:658 | ✅ |
| `game_manager.run.qualityTier/qualityEffectiveTier` | `GameManager.js:376–377`（combat 每帧） | 读 `game_manager.run.*` | ✅ |
| `boss.demoAttack/demoShown/telegraph` | `BossEnemy.js:312–314` | :369–371 | ✅ |

**结论：plan §5 的每一个字段都真的由实现暴露在契约指定的节点上，字段名与 player 读取器逐项一致 —— 没有一个对不上。** 上一轮遗留的三个 P1 全部结清：
- **P1-1 DOM 属性名**：`OverlayMenus.js:126 row.dataset.stat`、`:159 row.dataset.kind`、`:166 slot.dataset.slotId`、`:176 img.dataset.iconKey` → 渲染出的正是 `data-stat` / `data-kind` / `data-slot-id` / `data-icon-key`；player 读的就是 `row.dataset.stat` / `group.dataset.kind` / `slot.dataset.slotId` / `slot.dataset.iconKey`（`feedbackkit.py:194/217/224/225`）→ **完全对齐**。
- **P1-2 `vibegame check .`**：已跑，PASSED，仅 6 条存量误报。
- **P1-3 `phaseNotice.stacks`**：`GameManager.js:92–102` → `showNotice('phaseNotice', …, 3.5, { stacks })` → `_noticeState()` 的 `...meta` → `notices.phaseNotice.stacks` ✅。

## 4. DOM 选择器对照（plan §5 约定 ↔ 实现 ↔ player）

| 元素 | plan 约定 | 实现 | player 读取器 | 对齐 |
|---|---|---|---|---|
| 结算信息行 | `.vg-stat-box .vg-stat-row[data-stat="<key>"] .vg-stat-value` | `OverlayMenus.js:124–137`（`row.className='vg-stat-row'`、`row.dataset.stat=key`、`span.vg-stat-value`） | `feedbackkit.py:183–206` | ✅ key 集合：`result/elapsed/kills/level/xp/hp/pickups/berserk/bossTime/quality/difficulty/starterSkill/mode/comment/deathCause/retreat`（**比 plan 多 `xp/hp/pickups/mode` 四键**，见 P3-3） |
| 构筑槽 | `.vg-build-slots[data-kind="active\|passive"] .vg-build-slot[data-slot-id="<id>"]` | `:158 row.className='vg-build-slots'` + `row.dataset.kind`；`:165 slot.className='vg-build-slot is-locked'` + `:166 slot.dataset.slotId` | `feedbackkit.py:216–229` | ✅ |
| 等级角标 | `.vg-build-level` | `:187 badge.className='vg-build-level'` | `feedbackkit.py:220` 先查 `.vg-build-level` 再查 `.vg-build-slot-level` | ✅（spec 写的 `.vg-build-slot-level` 已由我改正，见第 8 节） |
| 图标 | `img[data-icon-key]` | `:176 img.dataset.iconKey = 'ui_icon_'+id`，`sceneTree.ui.setImage(img, key)`（`:180`，失败回退不破面板） | `feedbackkit.py:225` | ✅ |
| 通知文本 | `#vg-menu-<id>-panel .vg-notice-text` | `:298 label.className='vg-notice-text'`，挂在 panel 内 | `feedbackkit.py:249` `#vg-menu-<id>-panel .vg-notice-text` | ✅（`assert_notices.py:17` 写成 `-outer` 后代选择器，同样命中） |
| 标题信息 | `#vg-title-info #vg-title-duration` / `#vg-title-orientation` | `:311 / :315 / :318` | `feedbackkit.py:262–263` | ✅ |

## 5. 判定未被改动的核对（本任务红线）

| 红线项 | 结论 | 证据 |
|---|---|---|
| 狂暴算法（阶段轨 `[0,1,2]`、跨段逐段补层、上限） | **零改动** | `_phaseFloor()` 仍读 `directorCfg.berserk.phaseTrack`；`_applyPhaseFloor()` 仍按 `floor - berserkStacks` **逐层** `berserkCount += 1` + `_addBerserkStack()`；`_addBerserkStack()` 仍 `Math.min(stacks + 1, maxStacks)` 封顶。`git show 0d2ecfc -- scripts/BossEnemy.js` 的 diff 里**这三段函数一个字都没动**（只多了 `_demoPending` 字段与 `emit`）。`config/director.json` 未改动。 |
| Boss 的 HP / 伤害 / 前摇 / 冷却 / 范围 | **零改动** | `_runDemoAttack()` 只改**首次释放时机**：`_startCooldown('sandWall', sandWall.cooldownSeconds)` + `_beginAttack('sandWallWindup', sandWall.telegraphSeconds)`——与常规路径（`BossEnemy.js:522–524` / `553–555`）**同一 config 源、同一冷却键、同一状态名、同一参数**；`_updateDamage()`、`baseDamage*(1+perStack*stacks)`、`_phaseConfig` 全部未改。 |
| 难度缩放排除名单 `{boss, splitter_child}` | **零改动** | `scripts/difficulty.js` **不在 `0d2ecfc` 的变更文件里**；`UNSCALED_ENEMY_TYPES = new Set(['boss','splitter_child'])`（`difficulty.js:54`）原样。 |
| 拾取圆环不参与判定 | **成立** | 场景节点只有 `config/script/tags`，**无 visual 无 collider** → 无物理体、无 collider/overlap；`scripts/XpOrb.js` **不在 diff 内**，吸附逻辑一行未动；圆环只**读** `build_state.pickupRadius`。 |
| 方位指示不参与判定 | **成立** | `Player.takeDamage()` 只**新增可选第 5 参 `sourcePoint`**；伤害数值、击退向量（`this._knockDir` 仍用原 `dirX/dirY`）、无敌帧判定一行未改；指示器只被 `showDirection()` 读取。 |
| 刷怪 / 掉落 / 经验 / 难度缩放 | **零改动** | `0d2ecfc` 变更文件仅 10 个脚本 + 场景 + 3 新脚本 + 1 新 spec + tests；`config/*.json` **零改动**（`git show --stat -- config/` 为空）。 |

**结论：本任务是纯呈现层改动，红线全部成立。**

## 6. lead 裁决落实情况

| 裁决 | 结论 | 证据 |
|---|---|---|
| **R1** 三条告知 `pausesGame: false`（不冻结世界） | 落实 | `main.scene.json`：`bossIntro` / `phaseNotice` / `portraitNotice` 三条均 `"pausesGame": false`；`showNotice()` 直接改 `display` **不调用 `showMenu`** → 不会连带隐藏暂停/结算面板；`_syncPauseState()` 只在 `showMenu/hideMenu` 里调用，通知不触发它 → 世界不冻结 |
| **R1** 告知条定位屏幕上方、不挡视线 | 落实 | `_prepareNotice()`（`OverlayMenus.js:280–300`）：外层 `background: transparent` + `justify-content/align-items: flex-start`，面板 `position:absolute; left:8px; top:100px; width:340px` → **左上角横幅，非居中**；避开计时器/Boss 血条（顶部居中）与底部技能槽 |
| **R2** 指示器 0.7s ≤ `hurtInvuln` 0.8s；无敌帧内 `hitCount` 不增长 | 落实 | `DamageDirectionIndicator.js:24 LIFETIME = 0.7`；`Player.takeDamage()` 无敌早退在调用指示器**之前** → `hitCount` 不增长 |
| **R3** 新招前摇示范 = 真实释放、只改首次时机、参数全不改、只一次 | 落实 | `_runDemoAttack()` 走的是**真实**攻击状态（`sandWallWindup` / `slamWindup`）与真实冷却；参数取既有 config；`_demoPending` 用后即置 null + `_demoShown` 记录 → 只一次 |
| **R6** 评语恒非空，兜底句也是风格评语 | 落实 | `victoryComment()` 按已解锁等级最高的主动技能查固定表；`FALLBACK_COMMENT = '你用最朴素的方式活到了最后'` **是风格评语不是占位**；面板侧 `stats.comment \|\| victoryComment(stats) \|\| FALLBACK_COMMENT` 三重兜底 → 恒非空 |
| **R7** 结算面板可见文本无英文 id；`data-slot-id` 只作属性 | 落实 | 槽标题用 `def.label`（中文）；`img.alt = ''`；等级只显示数字；`data-slot-id` / `data-icon-key` 只在属性上。**可见文本里没有任何英文 id**（`assert_result_panel.py:159/181` 断言 `undefined` 不出现、`innerText` 无 id） |
| **R8** `run.qualityTier` / `qualityEffectiveTier` 每帧在 combat 同步 | 落实 | `GameManager.update()` 首行 `if (this._state !== 'combat') return` → 同步**只在战斗中**发生（`:376–377`） |
| **R9** `resetNoticeCounters()` 由 `GameManager._resetRun()` 调用，`showCount` = 本局次数 | 落实 | `GameManager.js:590 this.overlay?.resetNoticeCounters?.()`（在 `_resetRun()` 内）；`OverlayMenus.js:232` 把三条通知的计数清零并隐藏 → `showCount` 绝对值 = 本局次数（`assert_notices.py:69` 断言开局为 0、登场后为 1） |

## 7. 健壮性边界
- 结算 slot 数据缺失 → `Number(levels?.[def.id]) || 0` ⇒ 未解锁 ⇒ 灰化空槽、无等级、**无 `undefined`** ✅
- `pickupRadius` 为 0 / `build_state` 未就绪 → `Number.isFinite` 守卫 + `<= 40` 守卫 ⇒ 不画不抛 ✅
- 零方向伤害 → `flashOnly`，不显随机方向 ✅
- 跨段跳跃 1→3 → 逐段补层后**一次** emit，携带最终层数 ✅
- `OverlayMenus.ready()` 改为 `async` → 引擎 `engine/SceneTree.js:236 if (node.enabled) await node.ready()` **会 await** ⇒ 初始化顺序安全（`super.ready()` 在最前，`directorCfg` 在 `_prepareMenus()` 之前就绪）✅
- 通知计时走**游戏时钟**（`OverlayMenus.update(dt)`），不是 CSS 动画 ⇒ 逻辑 tick 推进即到期 ✅

## 8. 我直接就地修复的问题（3 个文件，均为局部、零行为风险）

1. **`scripts/EnemyProjectile.js:115–120`（局部 bug）** — 抛石（落地攻击）的 `sourcePoint` 原来传的是**投掷点** `{startX, startY}`，但伤害实际发生在**落点**（`_createWarning()` 在 `targetX/targetY` 画落地预警圈，`_resolve()` 也是按 `targetX/targetY` 判定命中），且同一次调用的 `dx/dy = player - target` 就是以落点为源。箭头会指向「石头被扔出的地方」而不是「石头砸下来的地方」。**改为传 `{x: this.targetX, y: this.targetY}`** —— 只改读数来源点，伤害/击退/判定一行未动。
2. **`scripts/resultText.js:24–31`（缺 guard）** — `qualityLabel()` 原来是 `labels[used] || String(used)`；若 `tier === 'auto'` 且 `effectiveTier` 为空，会把英文 `auto` 漏进结算面板可见文本（违反 §6.3 / R7）。**改为 `labels[used] || labels.high`** —— `high` 不是新口味，而是 `QualityManager.js:35` 自己定的 auto 落定档位。修复后 `qualityLabel('auto','')` → `高（自动）`。
3. **`.vibegame/spec/systems/readability-feedback.md`（规范与实现漂移，3 处）**
   - §5 构筑槽角标类名 `.vg-build-slot-level` → **`.vg-build-level`**（与 plan.md §1.6 的明确决策一致；plan 特意注明「不含 slot，否则槽内会再命中一个 `[class*="slot"]`，槽会被漏数」——规范若不改，未来任务按规范写就会踩这个坑）。
   - §3 方向约定补上 **`sourcePoint`** 机制（首选来源坐标、缺省才按「来源 → 玩家」取反），并写明「代码里两种约定并存，不要只靠向量取反」——原文只写了 PRD 的简化约定，与实现不符。
   - §7 可观测字段表补上 `dirX` / `dirY`（plan §5 与实现都暴露，规范漏了）。

修复后 `vibegame check .` 仍为 **PASSED with 6 warning(s)**（同样 6 条存量误报，无新增）。

## 9. 需要 lead 裁决的问题

### P2

1. **P2-1 呈现层数值仍硬编码在脚本顶部，未下沉到节点 `config`**
   - `scripts/DamageDirectionIndicator.js:24–29`：`LIFETIME = 0.7` / `FADE = 0.25` / `OFFSET = 34` / `LENGTH = 20` / `HALF_WIDTH = 7` / `COLOR = 0xd8603c`
   - `scripts/PickupRadiusRing.js:24–27`：`MIN_RADIUS = 40` / `SAND = 0xd8b57e` / `TICK_COUNT = 16` / `TICK_LENGTH = 7`
   - 两个节点的场景 config 都是 `{}`（plan.md §3 明确写 `config: {}`）。
   这些正是"设计师日后会想改而不用碰代码"的那一类（时长、偏移、最小半径、刻度密度），且本项目惯例（`entities/*.node.json` 把 `duration/radius/damage/telegraphSeconds` 放 config）支持下沉。
   → **影响**：不阻断 Phase B（行为完全正确），但违反 auditor 的数值硬编码规则。**是否本轮下沉到 `node.json:config`（纯重构、零判定影响）请你裁决** —— 因为 plan §3 已写死 `config: {}`，这属于「实现与已批准计划冲突」，我不擅自改。

2. **P2-2 plan.md §2 / §3 的文件清单与实现不符**
   plan 列出的 `entities/pickup_ring.node.json`、`entities/damage_indicator.node.json` **未创建**；实现改为在 `scenes/main.scene.json` 内联节点定义（`{id, name, script, tags, config:{}}`）。
   → **功能零风险**（`engine/boot.js:221` → `SceneTree.collectScripts()` 对**内联** `script` 字段同样收集并从 `scripts/` 加载；`vibegame check` 通过；节点已确认在场景里、`propagateUpdate` 会驱动它们的 `update()`），只是与 plan/引擎规范的表述不一致。**请裁决**：接受内联（则更新 plan §2/§3 的文件清单）还是补建两个模板文件。

### P3

3. **P3-1 结算行 `data-stat` 比 plan §5 多 4 个键**：实现额外产出 `xp` / `hp` / `pickups` / `mode`。不影响 player（只按需选键），属实现超出计划的小差异，记录备查。
4. **P3-2 `showMenu()` 会隐藏通知**（`OverlayMenus.js:330–337`）：按 plan §1.3 与 spec §4 这是**有意为之**（否则 `_syncPauseState()` 的「全部可见菜单都 pausesGame」判定会失效、导致暂停菜单开着但世界继续跑）。副作用：通知显示期间按 ESC 暂停，通知会立刻消失且计时仍在走（不会补发）。PRD 只要求「通知出现时能被读到」，未要求暂停后继续读 → 判定为可接受，但**建议 reviewer 实机确认一次**。
5. **P3-3 致命一击恰好跨阶段阈值**（`BossEnemy.js:210`）：`_updatePhase()` 在 `if (this.hp <= 0) this._die()` **之前**执行 → 会同时发出阶段告知并进入结算。`showMenu('result')` 会把通知一起隐藏（`showMenu` 隐藏其它菜单），因此不会叠在结算面板上 → 可接受；建议 reviewer 截图确认一次。
6. **P3-4 跨段跳跃 1→3 时阶段 2 的沙墙示范不会出现**（`BossEnemy.js:965` `_demoPending = DEMO_ATTACKS[phase]`，只安排最终阶段）：该阶段根本没进入过，与 PRD §4.2「进入阶段 2 / 3 时」一致 → 仅备注。

## 10. 留给 player（运行时）的验证点（本轮不做）
- 三条告知的**视觉位置与可读性**（左上横幅是否真的不挡战场中央 / Boss 血条 / 技能槽）→ 截图。
- 圆环「沙地上的范围圈」观感、箭头「一眼读出方向」观感、灰化空槽观感 → 截图 + reviewer 判读。
- 「玩家在第一次被新招命中前已经见过前摇」→ 只能实机判读。
- `assert_*.py` 全套执行（本轮**未执行任何测试**）。

## Verdict

**通过（PASS）**。7 个 Feature Spec、15 条 Edge Cases、5 条 Terminal States **逐条覆盖**；**判定红线逐条成立**（狂暴算法 / Boss 数值 / 难度缩放名单 / XpOrb 吸附 / 方位指示全部零改动，`config/*` 与 `modules/*` 零改动，`OverlayMenus` 是继承 `GameOverlayModule` 而非复制）；**plan §5 的 Runtime State Contract 每一个字段都真的在契约指定的节点上暴露，字段名与 player 读取器逐项一致，无一个对不上**；plan 约定的五组 DOM 选择器与实现一致且 player 读得到；lead 的 R1/R2/R3/R6/R7/R8/R9 **全部落实**；`vibegame check .` **PASSED**（仅 6 条存量误报）。
本轮就地修了 3 处（抛石来源点、`qualityLabel` 英文回退 guard、可读性规范 3 处漂移），修后复验仍 PASSED。
**待 lead 裁决**：P2-1（呈现层数值是否下沉到节点 config）、P2-2（plan §2/§3 的节点模板清单按内联更新还是补建文件）；两项均**不阻断 Phase B**，可与 Phase B 并行处理。

# Lead（编排者）—— 第二轮：验收收尾（4 条失败断言定性 + P2 裁决）

> auditor 的 Verdict 见上一节（PASS）。本节记录 lead 亲自做的四件事：4 条失败断言的定性、
> P2-1 / P2-2 裁决的落地、视觉证据的一个取景坑的发现、全量回归。

## 1. 4 条失败断言的定性（谁发现谁修）

| 断言 | 定性 | 处置 |
|---|---|---|
| `assert_damage_indicator.py:176` | **过期断言**，与 lead R2 裁决直接冲突：R2 说的是"无敌帧内**只保证不新增**"，断言却要求"屏幕上没有指示器"——上一击的指示器还有 0.7s 寿命，可能仍在屏上 | **改断言**：改成"被拒的受击**没有刷新**指示器"（`remaining` 不增加 + `visible` 不变）。`hitCount` 不变那条本来就对，保留 |
| `assert_notices.py:118` | **测试套件缺陷**：`Suite.helpers()` 只在首次注入 `window.__vgNoticeText`，但 `Suite.reset()` 会重载页面 → `window` 被清空 → 读取器报 `window.__vgNoticeText is not a function`。产品代码零问题（三个 `.vg-notice-text` 都在 DOM 里，文字也对） | **改 `feedbackkit.py`**：`reset()` 后把 `_helpers` 置回 `False` 重新注入；`helpers()` 额外做一次存在性检查，任何页面刷新后都不会再丢 |
| `assert_demo_attack.py:73` | **测试套件缺陷**：`__vgBossScan` 在一个**同步** for 循环里跑完 8 秒逻辑，而沙墙预警是 `spawnHazard()` 异步生成的（`instantiate()` 返回 promise），微任务队列在同步循环里根本不会执行 → 扫描期间 `director.hazards` 恒为空。产品代码零问题（玩家实机能看到预警） | **改 `feedbackkit.py`**：`__vgBossScan` 改成 `async`，每步之后冲刷微任务队列（`await Promise.resolve()` ×40） |
| `assert_result_panel.py:133` | **读取器缺陷**：`__vgResultSlots` 读 `slot.dataset.iconKey`，而实现把 manifest key 写在 **`<img>`** 上（`img.dataset.iconKey`，plan §1.6 本来就是这么写的），于是回退到 `src` 文件名 `icon_returning_blades.png`，`endswith(id)` 断言失败 | **改 `feedbackkit.py`**：优先读 `img.dataset.iconKey`（`ui_icon_<id>`），再回退 `src` 文件名 |

> **4 条里 0 条是产品代码 bug**：3 条是测试工具缺陷、1 条是过期断言。
> 产品的 3 处改动全部来自 auditor 的就地修复（抛石来源点、`qualityLabel` 英文回退 guard、可读性规范漂移），
> 本轮 lead **没有再动任何判定、数值或配置**。

## 2. Lead 裁决：P2-1 / P2-2

- **P2-1（呈现层数值下沉到节点 config）→ 接受并落地**。
  engine spec 明确 "Put tuning values in config"，而这两个节点的数值恰好是设计师日后会想改的
  （时长、偏移、最小半径、颜色、刻度密度）。落地：`scenes/main.scene.json` 的
  `pickup_ring.config` / `damage_indicator.config` 写入 4 + 6 个数值，
  脚本保留同名默认值兜底，**数值与改前逐项一致**（纯重构、零判定影响、零视觉变化）。
  plan.md §1.1 / §1.2 / §2 / §3 已同步。
- **P2-2（`.node.json` 模板 vs 场景内联）→ 接受内联**。
  两个节点没有 visual / collider，不需要独立模板；引擎对内联 `script` 字段同样收集并从 `scripts/` 加载
  （`engine/boot.js` → `SceneTree.collectScripts`），节点已确认在场景里、`propagateUpdate` 会驱动它们。
  plan.md 的文件清单已按内联口径更新（两个 `entities/*.node.json` 行删除）。

## 3. 视觉证据的取景坑：运行时接管下画布不重绘

reviewer 判读 `evidence/damage_indicator.png` 时发现**箭头根本没在画面里**（只有拾取圆环和玩家）。
定性：`engine/RuntimeClock.js` 把 `requestAnimationFrame` 换成了受控的 `setTimeout`
（`shouldAdvanceTime: false`），所以运行时接管期间**Phaser 的一帧都不会重绘**；
`feedbackkit.__vgAdvance()` 走的是 `sceneTree.propagateUpdate()`，只更新逻辑、不渲染。
于是：

- 拾取圆环**每帧**都重画 → 截图里有（虽然很淡）；
- 受击箭头**只在受击那一瞬间**画一次 → 截图里没有；
- `demo_sand_wall.png` 停在 Boss 登场那一帧，也是同一个原因。

这不是产品 bug，是**取证方式**的缺陷。处置：`Suite.shot()` 先走一次真实帧
（`window.__vibegameClock.step(16)`，与运行时自己的 stepping 路径同源）再截图，
让画面与状态一致。


## 4. Phase B（运行时验证）与全量回归

### 4.1 新套件（`tests/test_readable_feedback/`，7 个子套件）

| 子套件 | 结果 |
|---|---|
| `assert_pickup_ring` | ✅ `PICKUP_RING_OK` |
| `assert_damage_indicator` | ✅ `DAMAGE_INDICATOR_OK` |
| `assert_notices` | ✅ `NOTICES_OK` |
| `assert_demo_attack` | ✅ `DEMO_ATTACK_OK` |
| `assert_portrait_notice` | ✅ `PORTRAIT_NOTICE_OK` |
| `assert_result_panel` | ✅ `RESULT_PANEL_OK` |
| `assert_title_info` | ✅ `TITLE_INFO_OK` |

`tests/test_readable_feedback/test.sh` → **`TEST_READABLE_FEEDBACK_OK`**。

### 4.2 全量回归（11 个套件，串行，同一个运行时）

```
PASS test_combat_loop        PASS test_prep_and_fodder
PASS test_hud_menus          PASS test_restart_after_death
PASS test_monsters           PASS test_settings_quality
PASS test_player_move        PASS test_skills
PASS test_polish             PASS test_readable_feedback
PASS test_portrait_degrade
REGRESSION_DONE failed=[]
```

**11/11 全绿。** `vibegame check .` → PASSED with 6 warning(s)（全是存量误报：`OverlayMenus` / `XpOrb` / `UpgradeChoice`
继承 `modules/` 下的模块，本任务零新 warning）。

### 4.3 视觉判读（lead 代 reviewer，Untestable 部分）

| 证据 | 判读 |
|---|---|
| `evidence/ring_scavenging.png` | 圆环**在画面里**（暖沙描边 + 16 段刻度），但在沙地上对比度低，属"看得出但不跳眼"；PRD 写死的就是"低不透明度暖沙色描边"，实现与 PRD 一致。若日后想更醒目，改 `pickup_ring.config` 的 `color` / `tickCount` 即可，不用碰代码 |
| `evidence/damage_indicator.png` | 箭头**指向来源**（受击来自 -x 侧 → 箭头朝左），形状是实心三角 + 尾线，一眼能读出方向 ✅ |
| `evidence/demo_sand_wall.png` | 阶段 2 的沙墙预警**带地面条带**（从 Boss 指向玩家的竖向条带 + 斜纹边框）✅ |
| `evidence/demo_slam.png` | 阶段 3 的坠击预警是**地面大圆圈**（半径 200，明显盖在玩家脚下）✅ |
| `evidence/notice_phase_2.png` | 左上横幅写着「狂暴 ×1 · 深渊监工进入「沙暴」阶段」，不挡战场中央、不压 HUD ✅ |
| `evidence/result_build_slots.png` | 6 主动 + 6 被动槽位，未解锁的灰化 + 角标等级，可见文本里没有英文 id ✅ |

> 取景修复后（`Suite.shot()` 先走一帧真实帧）这批图才真正对得上状态：
> 之前 `damage_indicator.png` 里没有箭头、`demo_sand_wall.png` 停在 Boss 登场那一帧，
> 原因见上一节第 3 条（运行时接管下画布不重绘）。

### 4.4 仍留给人工的事项

- **拾取圆环的对比度**：PRD 写死"低不透明度暖沙色"，实现照做；在真实沙地背景上偏淡。
  属设计口味，不是缺陷；如要加醒目度走 `config` 即可（见 P2-1 的收益）。
- **P3-2 / P3-3**（auditor 备注）：按 ESC 暂停会隐藏正在显示的告知；
  致命一击恰好跨阶段阈值时，阶段告知与结算同帧发生（两者不会叠在一起）。
  两次都建议真机各确认一次。

## Verdict（本轮）

**任务 010 验收通过。** 7 个 Feature Spec / 15 条 Edge Cases / 5 条 Terminal States 全部覆盖并落地；
判定红线（狂暴算法 / Boss 数值 / 难度缩放 / XpOrb 吸附 / 方位指示）**零改动**；
`config/*` 与 `modules/*` 零改动；新套件 7/7 + 全量回归 11/11 全绿；`vibegame check .` PASSED。
本轮 lead 的改动只在**测试工具**（3 处缺陷）、**过期断言**（1 处）与**呈现层数值下沉到节点 config**（纯重构，数值不变）。
