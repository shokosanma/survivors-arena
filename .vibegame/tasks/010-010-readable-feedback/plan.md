# Technical Plan: 010-readable-feedback

把 GDD v1.3《玩家必须能读到》里**已写死但代码未落地**的可读性缺口补齐：拾取范围圆环、受击方位指示、Boss 登场规则告知、阶段切换狂暴告知与新招前摇示范、竖屏降级规则提示、结算面板补全、标题界面时长与横屏提示。

**全部为呈现层改动**：判定、数值、狂暴算法、难度缩放、刷怪、掉落一律不动。

现有基线（实现前必读，不重新发明）：`scripts/HUD.js`（DOM HUD + 横幅/提示条/血条/槽位）、`scripts/OverlayMenus.js`（DOM 菜单 + 结算面板）、`scripts/GameManager.js`（状态机 + `endRun` + `enterPortraitDegraded`）、`scripts/BossEnemy.js`（三阶段 + 狂暴双轨 + `_enterPhaseShift`）、`scripts/Player.js`（`takeDamage(amount, dirX, dirY, source)`）、`scripts/BuildState.js`（`pickupRadius` + 导出的 `SKILL_DEFS` / `PASSIVE_DEFS`）、`scripts/EnemyHazard.js`（区域危险：telegraph → active）、`modules/GameOverlayModule.js`（DOM 覆盖层模块）。

---

## 0. PRD → GDD 一致性检查（结论：一致，可直接实现）

| prd.md 章节 | GDD 出处 | 结论 |
|---|---|---|
| §1 拾取范围边界可视化 | 《必须被告知发生的事》「拾取范围边界」+《玩家可见数值》拾取范围（基础）90 px +《拾荒直觉》+125%（90→202） | 一致（PRD 的 202 与 GDD 的 90×2.25=202.5 同源，PRD 取整） |
| §2 伤害来源方位指示 | 《必须被告知发生的事》「玩家受击」条 | 一致（GDD 只要求"明确的方位指示"，闪红与抖动已存在，PRD 只补方位） |
| §3 Boss 登场必须告知规则 | 《必须被告知发生的事》「Boss 登场」条 | 一致 |
| §4 阶段切换告知狂暴层数 + 新招前摇示范 | 《必须被告知发生的事》「Boss 阶段切换」条 +《狂暴（双轨）》阶段轨 `[0,1,2]` | 一致（PRD 明确"具体做法由 architect 决定"） |
| §5 竖屏降级模式规则差异 | 《必须被告知发生的事》「进入竖屏降级模式」条 | 一致 |
| §6 结算面板补全（a–f） | 《结算界面必须展示的信息》全表（存活时长/最终技能配置/狂暴次数/画质档位/死因·评语） | 一致（逐行对应，GDD 原文逐字一致） |
| §7 标题界面时长与横屏提示 | 《玩家必须能读到的数值》「标题 | 单局时长说明（战役 4:20 + Boss 战）、适配提示（横屏推荐）」+《Game Flow》单局时长 5:00–6:00 | 一致；`config/director.json → boss.startSeconds = 260` 与 GDD 的 4:20 一致 |

Edge Cases（15 条）与 Terminal States（5 条）是 lead 的任务级裁决，不需要 GDD 背书。

**资产核对**：结算面板需要的 12 个 `ui_icon_*` 全部已在 `assets/manifest.json` 登记（`type: image`），文件均存在于 `assets/ui/`（`icon_*.png`）。**无 `[ASSETS GAP]`**，本任务零新增资产、零资产引用改动。

**lead 裁决（R1，2026-12-12）**：Task Constraints 里 `dom-overlay-with-phaser-pause` 的适用范围**收窄到结算面板**（结算面板是 `pausesGame: true` 的暂停覆盖层，世界真冻结）。三条告知（Boss 登场 / 阶段切换 / 竖屏降级）**复用 GameOverlayModule 的 DOM 覆盖层机制，但不冻结世界**（`pausesGame: false`）：冻结 3–4s 会把 Boss 阶段切换的 1.5s 无敌窗口拉长（改判定，违反 PRD Terminal State 5），而 GDD 要的是**信息到达**而不是世界停止。告知期间玩家仍可被打，因此三条告知必须**避开战场中央与 HUD 的战斗信息区**，定位在**屏幕上方**（左上横幅带，不与 Boss 血条 / 计时器 / 技能槽重叠）。

---

## 1. 技术方案

### 1.1 拾取范围圆环（prd §1）

- 新节点 `PickupRadiusRing`（`scripts/PickupRadiusRing.js`），在 `scenes/main.scene.json` 里**内联**定义（**lead 裁决 P2-2**：纯脚本节点没有 visual/collider，不需要单独的 `.node.json` 模板；引擎对内联 `script` 字段同样收集并加载脚本），作为 `GameManager` 的子节点（**节点 id = `pickup_ring`**，tag = `pickup_ring`），**无 visual / 无 collider**（纯脚本节点）。
- 每帧读 `build_state.pickupRadius`（与 `scripts/XpOrb.js` 吸附判定**同一个数**），读 `player` 物理对象坐标作为圆心。
- 绘制：`scene.add.graphics()`，`setDepth(1)`（地面层：低于 `EnemyHazard` 预警 2 / 敌人 25 / 技能 27–29 / 玩家 30），`strokeCircle` 暖沙色 `0xd8b57e` 线宽 2、alpha ≈0.5，**只描边不填充**（PRD 禁止实心色块），外圈再画 16 段短刻度线让它读起来是"范围圈"而不是一个纯圆轮廓。
- **呈现数值在节点 `config` 里**（**lead 裁决 P2-1**，engine spec "Put tuning values in config"）：`minRadius` / `color` / `tickCount` / `tickLength`；脚本保留同名默认值兜底，数值与本节完全一致（纯重构，零行为变化）。
- 半径无效（非有限 / ≤ 40）时 `clear()` 并 `visible = false`（Edge 2：不是画半径 0 的点，不抛错）。
- **不参与任何碰撞与判定**：该节点没有物理体，不注册任何 collider/overlap；`XpOrb` 的吸附逻辑一行不改。

### 1.2 受击方位指示（prd §2）

- 新节点 `DamageDirectionIndicator`（`scripts/DamageDirectionIndicator.js`），在 `scenes/main.scene.json` 里**内联**定义（同 P2-2），`GameManager` 子节点（**节点 id = `damage_indicator`**，tag = `damage_indicator`）。
- **呈现数值在节点 `config` 里**（**lead 裁决 P2-1**）：`lifetime` / `fade` / `offset` / `length` / `halfWidth` / `color`；脚本保留同名默认值兜底，数值与 §1.2 完全一致。
- 触发点：`scripts/Player.js → takeDamage()` 在**伤害真正结算之后**（即已经通过 `invulnerable` / `DEAD` / `dmg <= 0` 三道早退之后）调用
  `this.sceneTree.nodes.get('damage_indicator')?.showDirection?.(...)`。
  - 无敌帧内的伤害在早退处就返回，**根本不会调用**（Edge 5；lead R2 确认这条读法：`hitCount` 在无敌帧内不增长）。
  - **方向来源（重要）**：PRD §2.2 的括号说 `dirX/dirY` 是"来源 → 玩家"的向量、需取反。但代码现实是**两种约定并存**：`Enemy._applyContactDamage` / `BossEnemy._applyContactDamage` / 隐匿者闪现传的是 `敌人 - 玩家`（**指向来源**），而 Boss 挥击 / 沙暴 / 环游者斩击 / 爆囊自爆 / 盾卫横扫传的是 `玩家 - 来源`（**来源 → 玩家**）。
    因此**不能只靠向量取反**：`Player.takeDamage()` 增加一个**可选**参数 `sourcePoint = {x, y}`（伤害来源的世界坐标），各伤害调用点把自己知道的位置传进来（**纯附加，不改任何判定**：击退仍然用原来的 `dirX/dirY`，数值与手感一律不动）。
    指示方向 = `sourcePoint - 玩家坐标` 的单位向量；**没有 sourcePoint 时**回退到"取反后的向量"（PRD 写死的约定，供测试与外部调用使用）。
  - 零向量且无 sourcePoint → 不画箭头，只在玩家身上做一次无方向的闪烁环（Edge 3）。
- 表现：`scene.add.graphics()`，`setDepth(31)`（高于玩家本体 30，不被玩家精灵挡住；HUD 是 DOM，不受影响）。箭头为**填充三角形 + 尾线**（长约 20px，距玩家中心 34px，指向来源），暖红 `0xd8603c`；**不得是纯色矩形**。箭头**每帧跟随玩家位置**（受击击退时箭头跟着走，不留在原地）。
- 时长 **0.7s**（≤ PRD 的 0.8s），最后 0.25s 淡出；期间再次受击 → **刷新计时与方向**（Edge 4，不叠加实例）。
- 0.7s ≤ `config/player.json → hurtInvuln = 0.8s`：指示器绝不会比无敌帧活得更久（lead R2 采纳该读法）。

### 1.3 Boss 登场规则告知（prd §3）

- 覆盖层机制：`scenes/main.scene.json` 的 `Overlay.config.menus` 新增三条**通知型菜单**（无按钮）：
  `bossIntro` / `phaseNotice` / `portraitNotice`，均 **`pausesGame: false`**（lead R1：复用 GameOverlayModule 的 DOM 覆盖层机制，但**不冻结世界**）。
- `scripts/OverlayMenus.js` 新增通知层能力：
  - `_prepareMenus()` 对通知型菜单改用**横幅皮肤**：外层透明、面板**不居中**而是贴在**屏幕左上**（`left: 8px; top: 100px; width: 340px`），避开计时器（顶部居中）、Boss 血条（顶部居中 y 84–96）、阶段名（y 90）与技能槽（底部）；面板内建**唯一**文本载体 `<div class="vg-notice-text">`（删掉模块默认的 h2 / p，避免同一屏出现两个含「狂暴」的叶子节点）。
  - `showNotice(id, text, duration)`：直接显示该通知 div 并启动倒计时（**不调用 `showMenu`**，避免连带隐藏暂停/结算面板）；`update(dt)` 递减计时并到期隐藏（**游戏时钟**，不是 CSS 动画——逻辑 tick 不推进 CSS transition）。
  - `showMenu()` 的"隐藏其它菜单"行为保持不变（通知也在其中）——否则暂停菜单与通知同屏会让 `_syncPauseState()` 的 `every(pausesGame)` 判定失败，导致暂停失效。
  - `resetNoticeCounters()`：把三条通知的 `showCount` 清零，由 `GameManager._resetRun()` 调用（lead R9：`showCount` 的绝对值 = 本局次数）。
- 触发：`scripts/GameManager.js` 监听 `boss_spawned`（`wave_director` 子节点事件冒泡到 GameManager），文本固定为
  `深渊监工 登场 · Boss 战开始了 · 没有时间限制 · 但它会随阶段与时间变强`，时长 **4s**（≥3s）。
- 每局一次：`WaveDirector._spawnBoss()` 每次只生成一个 Boss，回标题再开一局会重新生成 → 每局各一次（Terminal State 1）。

### 1.4 阶段切换告知 + 新招前摇示范（prd §4）

**（a）狂暴层数告知（事件驱动）**

- `scripts/BossEnemy.js → _updatePhase()`：在**逐段补层完成之后**（`_applyPhaseFloor` 循环结束、`this.phase` 赋值之后）`this.emit('boss_phase_changed', { phase, phaseName, berserkStacks, berserkCount, crossed })`。
  - 跨段跳跃（一次大伤 1→3）时该 emit **只发生一次**，`berserkStacks` 是**跨段后的最终层数**（Edge 6）。
  - 层数封顶由既有 `_addBerserkStack()` 保证（≤ `berserk.maxStacks`），告知直接读实际值（Edge 7）。
- `scripts/GameManager.js` 监听 `boss_phase_changed`（Boss 是 `wave_director` 的子节点，事件冒泡到 GameManager）→
  `overlay.showNotice('phaseNotice', \`狂暴 ×${stacks} · 深渊监工进入「${phaseName}」阶段\`, 3.5s)`。
- 阶段切换告知只发一次；Boss 死后不再有阶段变化 → 结算阶段不会有残留提示（Terminal State 2）。

**（b）新攻击的前摇示范**

- `scripts/BossEnemy.js` 新增 `_demoPending` 标记：`_updatePhase()` 进入**阶段 2** 时置 `'sandWall'`，进入**阶段 3** 时置 `'slam'`（阶段 1 无新招）。
- `_updatePhaseIdle()` 在本阶段的**常规攻击选择之前**检查 `_demoPending`：若对应攻击可用，就**先释放它一次**（走原有 `_startCooldown` + `_beginAttack` 路径），随后清空标记。
  - **lead R3 的两条硬约束**：① **一个数字都不改**——前摇时长、伤害、范围、冷却全部用 `config/director.json` 的原参数；只改"何时第一次释放"。② **只发生一次**（`_demoPending` 清空 + `demoShown` 标记），且**必须早于该阶段的任何其它攻击**。
  - 阶段 2 示范 = `sandWall`：其预警由 `EnemyHazard` 的 `telegraph` 阶段绘制（地面条带预警圈，`telegraphSeconds = 1.0`）。
  - 阶段 3 示范 = `slam`：其预警由 Boss 自己的 `_updateVisuals()` 绘制（地面圆，`telegraphSeconds = 0.9`）。
- 可观测：`BossEnemy.runtimeState()` 新增 `demoAttack`（最近一次示范的攻击名）与 `demoShown`（`{sandWall, slam}` 布尔），并新增 `telegraph`（当前绘制的地面预警圈 `{type, active, x, y, radius}`，`type ∈ ''/'slam'/'teleport'/'summon'/'storm'`）。

### 1.5 竖屏降级规则提示（prd §5）

- `scripts/GameManager.js → enterPortraitDegraded()`：在 `this._dismissPortraitMask()` **之后**调用
  `overlay.showNotice('portraitNotice', '竖屏降级模式 · 视野已放大以保证预警可见 · 敌人密度已下调', 4.5s)`。
  顺序保证提示出现在遮罩关闭之后（Edge 13），不会被遮罩盖住。
- 只提示，不改任何布局/密度参数（视野放大与密度下调由既有 `rig.setOrientationMode` / 难度缩放负责）。

### 1.6 结算面板补全（prd §6）

**数据侧（`scripts/GameManager.js → endRun()`）** 追加进 `resultStats`：

| 字段 | 来源 | 说明 |
|---|---|---|
| `bossElapsedSeconds` | `this.run.bossElapsedSeconds` | 0 表示未进入 Boss 战 |
| `qualityTier` | `this.run.qualityTier` | 本局战斗中生效的**设置**（auto/high/medium/low） |
| `qualityEffectiveTier` | `this.run.qualityEffectiveTier` | 本局**实际生效**档位（high/medium/low） |
| `comment` | `scripts/resultText.js → victoryComment(stats)` | 胜利评语（非空） |

- `run.qualityTier` / `run.qualityEffectiveTier` 在 `GameManager.update()` 的 **combat 状态**每帧从 `quality_manager` 同步一次 → 结算显示的是"本局实际使用"的档位，不会被结算那一刻的设置污染（Edge 15）；自动降档发生在局内时也会被记录到。
- `victoryComment(stats)`：按本局**已解锁等级最高的主动技能**从固定表取一句中文评语（`灼热领域/血镰 → 你把自己变成了火` 等），无技能时用**兜底句**——兜底句**也是一句风格评语**（lead R6），不得是"无评语"这类占位文本。**恒非空**（prd §6.3）。

**面板侧（`scripts/OverlayMenus.js → updateResultFields()`）**：

| 行 | 规则 |
|---|---|
| 结果 | 胜/败/撤退三态沿用现有 `resultLabel` |
| 存活时长 | `m:ss`（`3:47`），替换现有 `${秒} 秒` |
| 狂暴次数 | **始终显示**；未进入 Boss 战显示 `0`（prd §6a） |
| Boss 战时长 | 仅当 `bossElapsedSeconds > 0` 时显示，`m:ss`；为 0 时**不显示该行**（Edge 8） |
| 画质档位 | `高/中/低`（= 实际生效档位）；设置为 `auto` 时附「（自动）」，例 `高（自动）` |
| 死因 | 战败：`死于 <damageSource>`；撤退：不显示死因行，改为「结束方式 = 主动撤退」；胜利：改为「评语」行 |
| 评语 | 胜利时显示 `stats.comment`（非空） |

**最终构筑（替换 `_appendBuildRows`）**：固定渲染 **6 个主动槽 + 6 个被动槽**，顺序 = `BuildState` 导出的 `SKILL_DEFS` / `PASSIVE_DEFS`（与 `config/skills.json` / `config/passives.json` 的键顺序一致，是唯一真相源）。
- 每槽 = `<div class="vg-build-slot" data-slot-id="<id>">` + **直接子元素** `<img>`（`ui_icon_<id>`，用 `sceneTree.ui.setImage`，另加 `data-icon-key="ui_icon_<id>"`）+ `<span class="vg-build-level">`。
  - **类名约定（与测试探针对齐）**：槽 = `vg-build-slot`，等级角标 = `vg-build-level`（**不含 "slot"**，否则槽内会再命中一个 `[class*="slot"]`，槽会被漏数），容器 = `vg-build-slots`（active / passive 各一个）。
- 未解锁（等级 ≤ 0，或数据缺失 → Edge 11）：槽加 `is-locked` 类 + 图标灰化（CSS `grayscale`）+ **不显示等级数字**，不出现 `undefined`。
- 槽位标题用中文名（`BuildState` 的 `def.label`），**面板可见文本里不得出现 `returning_blades` 这类英文 id**（lead R7：`data-slot-id` 作为**属性**保留，仅供测试按 id 选槽；断言查 `innerText`，不查 `innerHTML`）。

### 1.7 标题界面时长说明与横屏提示（prd §7）

- `scripts/OverlayMenus.js` 在 `ready()` 里 `loadJson('config/director.json')`，取 `boss.startSeconds`（260）→ `formatClock` → `4:20`。
- 在标题面板内建 `<div id="vg-title-info">`，含两行（常驻，Terminal State 4 自动满足）：
  - `#vg-title-duration`：`单局时长：战役 4:20 + Boss 战追加（典型一局 5–6 分钟）`
  - `#vg-title-orientation`：`适配提示：横屏推荐（竖屏会进入降级模式：视野更大、敌人更少）`
- **不写死 260**：文案里的 `4:20` 由配置算出（Edge 14）；代码里不得出现常量 260。

---

## 2. 文件清单

| 文件 | 改动 |
|---|---|
| `scripts/PickupRadiusRing.js`（新） | 拾取范围描边圆环（ground depth 1，只读 `build_state.pickupRadius`） |
| `scripts/DamageDirectionIndicator.js`（新） | 受击方位箭头（0.7s、刷新不叠加、零向量只闪烁），节点 id `damage_indicator` |
| `scripts/resultText.js`（新） | 纯函数：`formatClock` / `victoryComment` / `qualityLabel` / 构筑槽位数据组装 |
| `scripts/Player.js` | 伤害结算后调用方位指示；`takeDamage()` 增加**可选**参数 `sourcePoint`（纯附加，击退与数值不动） |
| `scripts/Enemy.js` / `scripts/BossEnemy.js` / `scripts/enemyBehaviors.js` / `scripts/EnemyProjectile.js` / `scripts/EnemyHazard.js` | 伤害调用点**附带**自己知道的来源坐标 `sourcePoint`（不传则回退取反向量） |
| `scripts/BossEnemy.js` | `boss_phase_changed` 事件；`_demoPending` 新招前摇示范；`telegraph` / `demoAttack` / `demoShown` 运行时字段 |
| `scripts/GameManager.js` | 三条通知的触发；`endRun` 统计扩展；`run.qualityTier` 同步；`_resetRun()` 调 `overlay.resetNoticeCounters()`；`enterPortraitDegraded` 提示 |
| `scripts/OverlayMenus.js` | 通知层（`showNotice` / `resetNoticeCounters` / `update` / runtimeState）；结算行与构筑槽重写；标题信息块 |
| `scenes/main.scene.json` | 新增两个节点；`Overlay.config.menus` 新增三条通知菜单（`pausesGame: false`） |
| `.vibegame/spec/systems/readability-feedback.md`（新） | 可复用规范：通知条机制、结算面板 DOM 选择器约定、圆环/箭头的层级与时长约定 |

不改动：`modules/*`（只继承使用）、`config/*.json`（本任务不改任何配置数值）。

> **lead 裁决 P2-2**：两个纯脚本节点**不建** `entities/*.node.json` 模板，直接在 `scenes/main.scene.json` 内联（引擎对内联 `script` 字段同样收集并从 `scripts/` 加载，`vibegame check` 通过，节点已确认在场景里、`propagateUpdate` 会驱动它们）。
> **lead 裁决 P2-1**：两个节点的呈现层数值（时长、偏移、半径、颜色、刻度密度）下沉到节点 `config`，脚本保留同名默认值兜底（纯重构，数值不变、零判定影响）。

---

## 3. Entities

| Entity | Visual | Collider | Animation | Script or Module |
|---|---|---|---|---|
| 拾取范围圆环 | Graphics 描边圆（depth 1，暖沙 `0xd8b57e`） | 无（**不参与任何判定**） | (none) | `PickupRadiusRing` |
| 伤害方位指示 | Graphics 三角箭头（depth 31，暖红 `0xd8603c`） | 无 | (none) | `DamageDirectionIndicator` |
| Boss 登场告知 | DOM `#vg-menu-bossIntro-panel .vg-notice-text` | — | — | `OverlayMenus`（继承 `GameOverlayModule`） |
| 阶段切换告知 | DOM `#vg-menu-phaseNotice-panel .vg-notice-text` | — | — | `OverlayMenus` |
| 竖屏降级告知 | DOM `#vg-menu-portraitNotice-panel .vg-notice-text` | — | — | `OverlayMenus` |
| 结算构筑槽 | DOM `.vg-build-slot` + `ui_icon_*` `<img>` | — | — | `OverlayMenus` |
| 标题信息块 | DOM `#vg-title-info` | — | — | `OverlayMenus` |

**Initial Placement**:
- `pickup_ring` / `damage_indicator`：`GameManager` 子节点，**内联**在 `scenes/main.scene.json`，无初始坐标（每帧跟随玩家）。
  - `pickup_ring.config`：`{minRadius: 40, color: 14202238, tickCount: 16, tickLength: 7}`
  - `damage_indicator.config`：`{lifetime: 0.7, fade: 0.25, offset: 34, length: 20, halfWidth: 7, color: 14180412}`
- 三条通知菜单：`Overlay.config.menus` 新增项，`pausesGame: false`，无按钮，默认 `display:none`（由 `showNotice` 控制）。

---

## 4. Scripts

| File | Functionality |
|---|---|
| `scripts/PickupRadiusRing.js` | 每帧读 `build_state.pickupRadius` + 玩家坐标，绘制地面层描边圆环；半径无效/≤40 时不画；无碰撞体、无事件 |
| `scripts/DamageDirectionIndicator.js` | 对外 `showDirection(sourcePoint, dirX, dirY)`：优先用来源坐标算指向来源的单位向量（无来源坐标才回退取反向量），0.7s 计时、末段淡出、重复受击刷新；零向量只做无方向闪烁；每帧跟随玩家位置；`runtimeState()` 暴露 `visible/dirX/dirY/angle/remaining/hitCount/flashOnly` |
| `scripts/Player.js` | `takeDamage()` 在伤害结算后调用 `damage_indicator.showDirection(...)`；新增可选参数 `sourcePoint`（纯附加）；其余逻辑不变 |
| `scripts/BossEnemy.js` | `_updatePhase()` 逐段补层后 `emit('boss_phase_changed')`；`_updatePhaseIdle()` 优先释放 `_demoPending` 指定的新招示范；`runtimeState()` 新增 `telegraph` / `demoAttack` / `demoShown`；狂暴算法与攻击参数不动 |
| `scripts/GameManager.js` | 监听 `boss_spawned` / `boss_phase_changed` → `overlay.showNotice()`；`enterPortraitDegraded()` 遮罩关闭后发竖屏提示；`update()` 同步 `run.qualityTier` / `run.qualityEffectiveTier`；`endRun()` 追加 `bossElapsedSeconds` / 画质 / 评语统计 |
| `scripts/OverlayMenus.js` | 通知层（`showNotice` / `update` / `runtimeState.notices`）；结算行与构筑槽渲染（含 `data-stat` / `data-slot-id` 标记）；标题信息块；读取 `config/director.json` 算 `4:20` |
| `scripts/resultText.js` | 纯函数：`formatClock(秒)`、`victoryComment(stats)`、`qualityLabel(tier, effective)`、`buildSlotRows(skills, passives)`；不碰节点状态 |

---

## 5. Runtime State Contract

> **节点 id / 字段名已定稿**（lead R：player 的 Phase A 已按本节对齐，实现与测试都以此为准）。
> 节点 id：`pickup_ring`、`damage_indicator`（`sceneTree.nodes.get('<id>')`）。

| Script | Field | Type | Meaning |
|---|---|---|---|
| PickupRadiusRing（节点 `pickup_ring`） | `radius` | number | 当前绘制的半径（世界 px）；未绘制为 0 |
| PickupRadiusRing | `visible` | bool | 圆环是否在绘制 |
| PickupRadiusRing | `x` / `y` | number | 圆心世界坐标 |
| DamageDirectionIndicator（节点 `damage_indicator`） | `visible` | bool | 指示器当前是否可见 |
| DamageDirectionIndicator | `dirX` / `dirY` | number | 指向**伤害来源**的单位向量分量；无方向时 `0` / `0` |
| DamageDirectionIndicator | `angle` | number \| null | 指向来源的弧度（0 = +x，逆时针为正）；无方向时 `null` |
| DamageDirectionIndicator | `remaining` | number | 剩余显示秒数（≤ 0.7） |
| DamageDirectionIndicator | `hitCount` | number | 本局受击指示触发次数（刷新不叠加；无敌帧内**不增长**） |
| DamageDirectionIndicator | `flashOnly` | bool | 本次是否只有无方向闪烁（零向量 / 无来源点） |
| OverlayMenus | `notices.bossIntro.visible` | bool | Boss 登场告知是否在屏 |
| OverlayMenus | `notices.bossIntro.text` | string | 告知全文（须含"没有时间限制""随阶段与时间变强"） |
| OverlayMenus | `notices.bossIntro.showCount` | number | 本局展示次数（= 1；由 `resetNoticeCounters()` 按局清零） |
| OverlayMenus | `notices.phaseNotice.visible` | bool | 阶段切换告知是否在屏 |
| OverlayMenus | `notices.phaseNotice.text` | string | 告知全文（须含 `狂暴 ×N`） |
| OverlayMenus | `notices.phaseNotice.stacks` | number | 告知里的狂暴层数 N |
| OverlayMenus | `notices.phaseNotice.showCount` | number | 本局展示次数（跨段跳跃仍为 1 次/阶段） |
| OverlayMenus | `notices.portraitNotice.visible` | bool | 竖屏降级告知是否在屏 |
| OverlayMenus | `notices.portraitNotice.text` | string | 告知全文（须含"视野已放大""敌人密度已下调"） |
| OverlayMenus | `notices.portraitNotice.showCount` | number | 本局展示次数 |
| OverlayMenus | `resultStats.berserkCount` | number | 狂暴次数（未进 Boss 战为 0，**始终存在**） |
| OverlayMenus | `resultStats.bossElapsedSeconds` | number | Boss 战时长（秒；0 = 未进入 Boss 战） |
| OverlayMenus | `resultStats.elapsedSeconds` | number | 存活时长（秒） |
| OverlayMenus | `resultStats.qualityTier` | string | 本局档位设置（`auto`/`high`/`medium`/`low`） |
| OverlayMenus | `resultStats.qualityEffectiveTier` | string | 本局实际生效档位（`high`/`medium`/`low`） |
| OverlayMenus | `resultStats.comment` | string | 胜利评语（非空；胜利时存在） |
| GameManager | `run.qualityTier` | string | 本局战斗中生效的档位设置 |
| GameManager | `run.qualityEffectiveTier` | string | 本局战斗中实际生效的档位 |
| BossEnemy | `demoAttack` | string | 最近一次新招前摇示范的攻击名（`''`/`'sandWall'`/`'slam'`） |
| BossEnemy | `demoShown` | object | `{sandWall: bool, slam: bool}`：各阶段示范是否已展示 |
| BossEnemy | `telegraph` | object | 当前绘制的地面预警圈 `{type, active, x, y, radius}`（`type` 为 `''`/`'slam'`/`'teleport'`/`'summon'`/`'storm'`） |

**DOM 选择器约定（供测试断言，与 runtime 字段互补）**

| 元素 | 选择器 |
|---|---|
| 结算信息行 | `.vg-stat-box .vg-stat-row[data-stat="<key>"] .vg-stat-value`（key：`result` / `elapsed` / `bossTime` / `kills` / `level` / `berserk` / `quality` / `difficulty` / `starterSkill` / `comment` / `deathCause` / `retreat`） |
| 构筑槽 | `.vg-build-slots[data-kind="active\|passive"] .vg-build-slot[data-slot-id="<id>"]`（含直接子 `<img>`、`data-icon-key`、`.vg-build-level`、`.is-locked`） |
| 通知文本 | `#vg-menu-bossIntro-panel .vg-notice-text` / `#vg-menu-phaseNotice-panel .vg-notice-text` / `#vg-menu-portraitNotice-panel .vg-notice-text` |
| 标题信息 | `#vg-title-info #vg-title-duration` / `#vg-title-info #vg-title-orientation` |

> `data-slot-id` / `data-icon-key` 只作为**属性**存在；断言"不出现英文 id"时必须查 **可见文本**（`innerText`），不要 grep `innerHTML`。
> 图标的 `src` 是 manifest 路径（`assets/ui/icon_<id>.png`）；**manifest key 是 `ui_icon_<id>`**，两者名字不同，测试按 `data-icon-key` 或按文件名匹配。

---

## 6. Verification Plan

新增套件 `tests/test_readable_feedback/`（沿用既有 `test.sh` 契约：`PORT` 环境变量、产物只落 `evidence/`、失败不杀运行时），断言脚本按主题拆分。

| Claim（prd 出处） | 验证方法 | 文件路径 | 证据类型 |
|---|---|---|---|
| 开局有半径 ≈ 90 的拾取圆环（§1.3） | runtime api | `tests/test_readable_feedback/assert_pickup_ring.py` | snapshot trace |
| 圆环跟随玩家移动（§1.2） | runtime api（同上：移动玩家后比对圆心与玩家坐标） | 同上 | snapshot trace |
| 抽到「拾荒直觉」后圆环立即变大（§1.3、Edge 12） | runtime api（`build_state.debugSetPassive('scavenging_intuition', 1)` → 90×1.25 = 112.5） | 同上 | snapshot trace |
| 圆环半径 ≤ 40 或未就绪时不绘制且不报错（Edge 2） | runtime api（`debugSetPassive('scavenging_intuition', 0)` + `pickupRadius = 0` 的构造） | 同上 | snapshot trace |
| 圆环不参与判定（经验珠吸附半径不变，§1.3） | runtime api（快照中圆环节点**无 physics 条目**；`build_state.pickupRadius` 与 `player.pickupRadius` 保持一致） | 同上 | snapshot trace |
| 圆环是"沙地上的范围圈"而非纯色块（§1.2、§1.3） | 截图 + 人工判读 | `<task_dir>/evidence/pickup_ring.png` | screenshot + reviewer judgment |
| 受击出现方位指示，方向与来源一致（§2.3） | runtime api（真实怪从左命中 → `dirX < -0.7`；从右命中 → `dirX > 0.7`；`dir` 指向来源） | `tests/test_readable_feedback/assert_damage_indicator.py` | snapshot trace |
| 指示在 0.8s 内消失（§2.3） | runtime api（显示后 `continue -f 60` → `visible = false`） | 同上 | snapshot trace |
| 重复受击刷新而非叠加（Edge 4） | runtime api（两次受击后 `hitCount = 2` 且同时只有 1 个指示器） | 同上 | snapshot trace |
| 无敌帧内的伤害不触发指示（§2.3、Edge 5） | runtime api（`debugSetInvuln(5)` 后受击 → 返回 false 且 `hitCount` 不变） | 同上 | snapshot trace |
| 零方向伤害只闪烁不显示箭头（Edge 3） | runtime api（`takeDamage(10, 0, 0, ...)` → `flashOnly = true`、`angle` 为空） | 同上 | snapshot trace |
| 箭头形状一眼可读方向（§2.2） | 截图 + 人工判读 | `<task_dir>/evidence/damage_indicator.png` | screenshot + reviewer judgment |
| Boss 登场后能读到"没有时间限制""随阶段与时间变强"（§3.3） | runtime api（DOM 文本 + `notices.bossIntro`） | `tests/test_readable_feedback/assert_notices.py` | snapshot trace |
| Boss 登场告知每局只出现一次（§3.3、Terminal 1） | runtime api（`showCount = 1`） | 同上 | snapshot trace |
| 阶段 2 切换后告知里的狂暴层数与实际一致（§4.3） | runtime api（`boss.debugSetHp(0.6)` → 文本含 `狂暴 ×1`，与 `boss.berserkStacks` 相等） | 同上 | snapshot trace |
| 阶段 3 切换后同理（§4.3） | runtime api（`boss.debugSetHp(0.3)` → `狂暴 ×2`） | 同上 | snapshot trace |
| 跨段跳跃只发一次告知且显示最终层数（Edge 6） | runtime api（一次 `debugSetHp(0.3)` → `showCount` +1、文本 `狂暴 ×2`） | 同上 | snapshot trace |
| 狂暴层数告知不超过上限（Edge 7） | runtime api（`debugSetBossElapsed(600)` 后阶段告知的层数 ≤ `berserk.maxStacks`） | 同上 | snapshot trace |
| 阶段 2 的新攻击带地面预警圈释放过（§4.3、§4.2b） | runtime api（阶段 2 后 `demoAttack = 'sandWall'`，且 `hazards` 中存在 `state = 'telegraph'` 的危险体） | `tests/test_readable_feedback/assert_demo_attack.py` | snapshot trace |
| 阶段 3 的新攻击带地面预警圈释放过（§4.3、§4.2b） | runtime api（阶段 3 后 `demoAttack = 'slam'`，`boss.telegraph.active = true`） | 同上 | snapshot trace |
| 竖屏降级后能读到"视野已放大""敌人密度已下调"（§5.3） | runtime api（`game_manager.enterPortraitDegraded()` → DOM 文本） | `tests/test_readable_feedback/assert_portrait_notice.py` | snapshot trace |
| 竖屏提示出现在遮罩之后（Edge 13） | runtime api（提示可见时 `menu.visible.portrait = false`） | 同上 | snapshot trace |
| 未进 Boss 战阵亡 → 狂暴次数行存在且为 0（§6.3a） | runtime api（DOM `[data-stat="berserk"]`） | `tests/test_readable_feedback/assert_result_panel.py` | snapshot trace |
| 未进 Boss 战 → 不显示 Boss 战时长行（Edge 8） | runtime api（DOM 无 `[data-stat="bossTime"]`） | 同上 | snapshot trace |
| 进过 Boss 战 → 显示 Boss 战时长行（§6.3b） | runtime api（`debugSetPhase('boss')` 后结算 → `[data-stat="bossTime"]` 存在且为 `m:ss`） | 同上 | snapshot trace |
| 构筑为 6 主动 + 6 被动槽，各带图标（§6.3c） | runtime api（DOM 计数 = 6 / 6，槽内有 `<img>`） | 同上 | snapshot trace |
| 未解锁槽为灰色空槽、不显示等级（§6.3c） | runtime api（`.is-locked` 存在且等级文本为空） | 同上 | snapshot trace |
| 结算面板可见文本不出现英文 id（§6.3c） | runtime api（面板 `innerText` 不含 `_` 连接的 id） | 同上 | snapshot trace |
| 槽位数据缺失按未解锁处理（Edge 11） | runtime api（构造缺 id 的 `resultStats` → 槽为 `.is-locked`、无 `undefined`） | 同上 | snapshot trace |
| 胜利局有一句非空评语（§6.3d） | runtime api（`[data-stat="comment"]` 文本非空） | 同上 | snapshot trace |
| 战败死因行以「死于」开头（§6.3d） | runtime api | 同上 | snapshot trace |
| 撤退局出现「主动撤退」且无空死因行（§6.3d、Edge 9） | runtime api | 同上 | snapshot trace |
| 存活时长为 `m:ss`（§6.3e） | runtime api（正则 `^\d+:[0-5]\d$`） | 同上 | snapshot trace |
| 画质为自动档时显示实际档位并注明「自动」（§6.3f） | runtime api（`setQualityTier('auto')` 后结算 → `高（自动）` 形式） | 同上 | snapshot trace |
| 结算显示的是本局实际使用的档位（Edge 15） | runtime api（局中切档后结算读 `run.qualityEffectiveTier`） | 同上 | snapshot trace |
| 标题界面能读到「4:20」与「横屏推荐」（§7.3） | runtime api（DOM `#vg-title-duration` / `#vg-title-orientation`） | `tests/test_readable_feedback/assert_title_info.py` | snapshot trace |
| 时长数字与 `config/director.json` 一致、非硬编码（§7.3、Edge 14） | runtime api（DOM 文本 == 由 `directorCfg.boss.startSeconds` 格式化出的值） | 同上 | snapshot trace |
| 回标题后标题信息仍常驻（Terminal 4） | runtime api（回标题后再次断言 DOM 可见） | 同上 | snapshot trace |

**既有套件影响**：`tests/test_hud_menus/` 断言了结算 `resultLabel === "撤退"`（沿用）与标题 `timerText === "4:20"`（沿用），本任务不改这两项；但**结算面板 DOM 结构变化**（新增 `data-stat` / 构筑槽）需 player 复核既有截图断言。`tests/test_prep_and_fodder/`、`tests/test_monsters/` 的狂暴/阶段断言不受影响（狂暴算法未动）。

---

## 7. Untestable Claims

- **"圆环看起来像沙地上的范围圈，而不是纯色矩形/圆"**（§1.2）：形状语义是视觉判断。Fallback：截图 + reviewer / VLM 判读（半径、描边、层级等数值可断言）。
- **"箭头一眼能读出方向"**（§2.2）：可读性是视觉判断。Fallback：截图 + reviewer 判读（角度数值可断言）。
- **"玩家在第一次被新招命中前已经见过它的前摇预警"**（§4.3）：可断言"预警圈存在且发生在伤害结算之前"，但"玩家已经看见"属于认知判断。Fallback：状态时序断言 + reviewer 实机试玩。
- **"评语贴合本局风格"**（§6.3d）：可断言"非空且与 build 相关"，"像不像风格评语"是审美判断。Fallback：截图 + reviewer 判读。
- **"提示让玩家知道自己处在不同的规则下"**（§5.2）：可断言两条事实出现在文本里，理解度靠人。Fallback：reviewer 实机读一遍。
- **标题界面"时长说明与横屏推荐"是否真的帮玩家做出开局决策**（§7.2）：可断言文本存在，决策价值需人评。Fallback：reviewer 实机。

---

## 8. Task Constraints 落实方式

| 约束 | 落实 |
|---|---|
| `Assets: Use real` | 12 个 `ui_icon_*` 已在 `assets/manifest.json` 登记且文件存在；圆环与箭头用 Phaser Graphics 表达，**零新增资产、零资产引用改动** |
| Contract `dom-overlay-with-phaser-pause`（`game_overlay.md` 5–163） | **结算面板**：沿用既有 `result` 菜单（`pausesGame: true`，世界真冻结）。**三条告知**：复用同一模块的 DOM 菜单机制，但 `pausesGame: false`（**不冻结世界**，lead R1），定位在屏幕左上横幅带，避开战场中央与 HUD 战斗信息区 |
| Contract `ui-conventions.md` | 圆环 = 地面层描边（低不透明度暖沙色，不遮挡怪物/玩家/技能）；方位指示 = 玩家身上的短暂可视标记，不暂停、不阻断输入 |
| Modules `GameOverlayModule` / `UpgradeChoiceModule` / `StatusBarModule` | 只**继承使用**（`OverlayMenus extends GameOverlayModule`），不复制、不修改 `modules/` 下的文件；`StatusBarModule` 不动 |
| 引擎规范 | 纯脚本节点放 `scripts/` + `entities/*.node.json`；可调数值留在配置；跨节点读取用 `sceneTree.nodes.get(id)`；DOM UI 挂 `sceneTree.ui.root`；DOM 图标用 `sceneTree.ui.setImage` |

---

## 9. Risks / Implicit Decisions

> **lead 裁决（2026-12-12）**：R1 / R2 / R3 / R4 / R5 / R6 / R7 / R8 / R9 / R10 / R11 均已裁决，结论写进 §0 / §1 / §5；下面保留结论并标注新的待确认项。

1. **[已裁决 R1] 告知条不冻结世界**：`pausesGame: false`（理由：冻结会拉长 Boss 阶段切换的 1.5s 无敌窗口 = 改判定；GDD 要的是信息到达）。Task Constraints 的"世界必须真的冻结"**只对结算面板成立**，已在 §0 / §1.3 / §8 收窄。PRD 的 Task Constraints 原文由 lead 自己收窄（我按 lead 指示只改了 §6.2(c)）。
2. **[已裁决 R2] Edge 5 读法**：指示器时长 0.7s ≤ `hurtInvuln` 0.8s → 指示器不会比无敌帧活得久；无敌帧内的伤害由 `takeDamage` 早退拦下，`hitCount` 不增长。PRD 无需改。
3. **[已裁决 R3] 新招前摇示范 = 真实释放**：阶段 2 先放一次沙墙、阶段 3 先放一次坠击；**参数一个不改**，**只改首次释放时机**，**只发生一次**，**早于该阶段的任何其它攻击**。
4. **[已确认 R4] 圆环视觉规格**：暖沙 `0xd8b57e`、线宽 2、alpha ≈0.5、16 段刻度、depth 1（保留刻度设计）。
5. **[已确认 R5] 箭头规格**：填充三角 + 尾线、20px、距中心 34px、暖红 `0xd8603c`、depth 31；**每帧跟随玩家位置**（击退时箭头跟着走）。
6. **[已确认 R6] 评语规则**：按已解锁等级最高的主动技能查固定表；**兜底句也是一句风格评语**，不得是占位文本。
7. **[已确认 R7] `data-slot-id` 保留**：可见文本里不出现英文 id（断言查 `innerText`）。PRD §6.2(c) 已按 lead 指示改成"**可见文本**中不得出现内部 id；`data-slot-id` 属性可以保留"。
8. **[已确认 R8] `run.qualityTier` 每帧同步**：只在 combat 状态同步，保证结算显示本局实际使用的档位。
9. **[已裁决 R9] 通知计数按局清零**：`OverlayMenus.resetNoticeCounters()` 由 `GameManager._resetRun()` 调用，`showCount` 的绝对值 = 本局次数。
10. **[已确认 R10] 事件冒泡**：`emit()` 向 parent 冒泡（`engine/Node.js`），GameManager 是所有战斗节点的祖先 → `boss_spawned` / `boss_phase_changed` 都到得了 GameManager。
11. **[已确认 R11] 零新增资产**：所有视觉均用既有 manifest 资产或 Phaser Graphics 表达；若实现中发现 manifest 登记与文件不符，属 `[ASSETS GAP]`，须回报 lead 而非用 TODO 掩盖。
12. **[新，需 lead 知悉] PRD §2.2 的括号与代码现实不符**：PRD 说 `dirX/dirY` 是"来源 → 玩家"，但代码里两种约定并存（接触伤害与闪现传 `敌人 - 玩家`＝**指向来源**；Boss 挥击 / 沙暴 / 斩击 / 自爆 / 横扫传 `玩家 - 来源`＝**来源 → 玩家**）。只按 PRD 取反会让"接触伤害"这一最常见来源的箭头**指反**。因此实现给 `Player.takeDamage()` 增加**可选**参数 `sourcePoint = {x, y}`（各调用点把自己知道的位置传进来），指示方向以 sourcePoint 为准，缺省才回退到"取反后的向量"。**这是纯附加：击退仍用原来的 `dirX/dirY`，伤害数值、判定、手感一律不动**（PRD §2.3 的验收点"方向与来源一致"由它满足）。PRD 文本不改（lead 已确认只改 §6.2(c)）。
13. **[新，需 player 知悉] 图标 key 与文件名不同**：manifest 的 key 是 `ui_icon_<id>`，文件是 `assets/ui/icon_<id>.png`，所以 `<img src>` 的最后一段是 `icon_<id>.png` 而不是 `ui_icon_<id>`。实现同时给出 `data-icon-key="ui_icon_<id>"` 属性；测试按 `data-icon-key` 或按文件名匹配（`feedbackkit.ICON_KEYS` 需相应调整）。
