# Readability Feedback（可读性反馈层）

> **Owner**: Architect
> 项目级约定：游戏里"玩家必须能读到"的信息是怎么呈现、怎么被测试断言的。
> 适用范围：拾取范围圆环、受击方位指示、事件告知条、结算面板。

---

## 1. 分层原则

| 层 | 载体 | 深度 / 层级 | 规则 |
|---|---|---|---|
| 地面层 | Phaser Graphics 描边 | depth 1（低于危险预警 2 / 敌人 25 / 技能 27–29 / 玩家 30） | 只描边不填充；不得遮挡怪物、玩家或技能特效 |
| 角色随身层 | Phaser Graphics 形状 | depth 31（在玩家本体 30 之上） | 短时可见、不暂停游戏、不阻断输入 |
| 事件告知层 | DOM（`GameOverlayModule` 的菜单机制） | 覆盖层 z-index 20 | 一次性、可读时长 ≥3s；同一时刻只显示一条 |
| 数据面板层 | DOM（结算面板 / 标题面板） | 同一覆盖层 | 静态数据，可被 `querySelector` 断言 |

**规则**：任何"范围圈 / 指示器"都**不得**创建物理体或注册碰撞；它们只读取既有数值。

---

## 2. 拾取范围圆环

- 半径来源：`build_state.pickupRadius`（与经验珠吸附判定**同一个数**），**不得**另存一份常量。
- 半径非有限或 ≤ 40 px 时**不绘制**（不是画半径 0 的点），且不得抛错。
- 跟随玩家：每帧读玩家物理坐标作为圆心（受击击退时圆环跟着走）。
- 视觉：暖沙色描边圆（`0xd8b57e` 附近）+ 少量刻度线；**不得是实心色块或纯色圆**。

## 3. 受击方位指示

- 触发点：`Player.takeDamage()` 在**伤害真正结算之后**（通过无敌 / 死亡 / 伤害为 0 的早退之后）调用指示器。
- 方向：指示**永远指向来源**。
  - 首选：`takeDamage` 的可选第 5 参 `sourcePoint`（伤害来源的世界坐标）。各伤害调用点把自己知道的位置传进来，指示方向 = `sourcePoint - 玩家坐标` 的单位向量。
  - 回退：没有 `sourcePoint` 时，`dirX/dirY` 按 "来源 → 玩家" 约定取反。
  - 注意：代码里两种约定并存（接触伤害传 "敌人 - 玩家"＝指向来源；Boss 挥击 / 沙暴 / 横扫传 "玩家 - 来源"＝来源 → 玩家），所以**不要**只靠向量取反，来源点缺失时才有失配风险。
- 零向量（无方向的环境伤害）：**不显示方向指示**，只做一次无方向闪烁。
- 时长 ≤ 0.8s；连续受击**刷新**计时，不叠加实例。
- 时长应 ≤ 受击无敌帧时长（`player.json → hurtInvuln`），保证指示器不会在无敌期间残留。
- 形状必须能一眼读出方向，**不得是纯色矩形**。

## 4. 事件告知条（DOM overlay）

- 机制：复用 `GameOverlayModule` 的 `config.menus`，新增**无按钮的通知型菜单**（`pausesGame: false`），由游戏逻辑 `showNotice(id, text, duration)` 触发。
- 展示与隐藏走**通知专用路径**（不调用 `showMenu`），避免连带隐藏暂停 / 结算面板；反过来，`showMenu()` 隐藏其它菜单时**必须**把通知一起隐藏，否则 `_syncPauseState()` 的"全部可见菜单都 pausesGame"判定会失效，导致暂停菜单开着但世界继续跑。
- 文本载体固定为面板内的 `<div class="vg-notice-text">`，测试只查这一个元素的 `textContent`。
- 一次性事件每局只展示一次（"当前是几层" ≠ "刚刚涨到了几层"：常驻计数与事件告知是两件事）。
- 通知不改变世界状态（不暂停、不改判定、不改数值）。

## 5. 结算面板 DOM 约定

| 元素 | 选择器 | 备注 |
|---|---|---|
| 信息行 | `.vg-stat-box .vg-stat-row[data-stat="<key>"] .vg-stat-value` | `key` 用稳定的英文短名（`result` / `elapsed` / `bossTime` / `berserk` / `quality` / `comment` / `deathCause` / `retreat` …） |
| 构筑槽 | `.vg-build-slots[data-kind="active\|passive"] .vg-build-slot[data-slot-id="<id>"]` | 槽内含 `img` + `.vg-build-level`；未解锁加 `.is-locked` |
| 图标 | `ui_icon_<id>`（manifest 已登记的 image 条目） | 用 `sceneTree.ui.setImage`；缺图必须回退，不得出现空框 |

- **可见文本里不得出现内部 id**（`returning_blades` 之类）。`data-slot-id` 只是属性；断言"不出现英文 id"时查 `innerText`，不要 grep `innerHTML`。
- 槽位数量恒定（6 主动 + 6 被动），不随解锁数量变化；数据缺失按"未解锁"处理，不显示 `undefined`。
- 时长类数值统一 `m:ss`；"次数"类数值**恒显示**（未发生也显示 0），"时长"类数值只在真的发生时显示（0 时不显示 `0:00`）。

## 6. 标题 / 暂停面板

- 面板内的说明性信息用稳定 id（`#vg-title-info` 下的子 id）暴露，便于断言。
- **配置派生的数字不得写死**：时长、档位等一律从 `config/*.json` 读出再格式化。

## 7. 运行时可观测字段

呈现层组件必须提供 `runtimeState()`，把"玩家能不能读到"翻译成可断言的字段：

| 组件 | 字段 |
|---|---|
| 范围圈 | `radius` / `visible` / `x` / `y` |
| 方位指示 | `visible` / `dirX` / `dirY`（指向来源的单位向量，无方向时 0/0）/ `angle`（指向来源的弧度，无方向时 `null`）/ `remaining` / `hitCount` / `flashOnly` |
| 告知条 | 每个通知的 `visible` / `text` / `showCount`（阶段告知另带 `stacks`） |
| Boss 前摇示范 | `demoAttack` / `demoShown` / `telegraph`（当前绘制的地面预警圈） |

这些字段与 DOM 选择器**互补**：状态字段证明"逻辑发生了"，DOM 证明"玩家读到了"。
