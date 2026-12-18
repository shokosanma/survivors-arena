# Current Goal

## User Input

<!-- Written by the goal-capture hook: every prompt invoking vibegame-build is appended here verbatim.
     Never edit or summarize it. When the user overrides an earlier request, say so in Done When. -->

看一下目前项目，我希望开发一款2D网页游戏，整体来说就是一个仿吸血鬼猎人的游戏，但技能和怪物重新设计

按推荐来，另外我需要手机浏览器上可以玩

## Task Breakdown

| Task | Description | Dependencies |
|------|-------------|--------------|
| baseline-shell | 转向基线：迁移骨架系统层并删除房间制内容；2400×1800 连续竞技场（tilemap + 七功能区 + 相机阻尼跟随）；玩家移动/闪避/受击；键盘 + 虚拟摇杆双输入；HUD 外壳；标题/暂停/结算/竖屏遮罩；画质档位 + 旋屏 + 全屏 + 竖屏降级模式 |  |
| combat-loop | 战斗循环：波次导演时间轴刷怪（含生成点公平契约与同屏上限）；敌人框架 + 冲刺兽完整 AI；经验珠（上限 120 / 25s 自动飞向）+ 升级三选一；技能框架 + 回旋刃 Lv1 + 6 被动词条；Boss 登场 + 狂暴 + 胜负/撤退/完整结算 | baseline-shell |
| skills | 5 个剩余主动技能（链式闪电 / 灼热领域 / 追猎蜂群 / 冰封新星 / 血镰）的 Lv1–Lv5 行为质变 + 6 主动技能协同矩阵 | combat-loop |
| monsters | 7 种剩余怪物 + Boss 深渊监工的完整 AI 与三阶段攻击（可与 skills 并行，文件集不相交） | combat-loop |
| polish-verify | 真机（移动端）验证、安全区与手感打磨、性能压测与画质档位落地、真实美术替换（prototype→polish）、全流程回归 | skills, monsters |
| 009-prep-tuning-fodder | 落地 GDD v1.3：升级预算与保底卡池、3 个技能 Lv2 行为质变、Boss 狂暴双轨与 HP 2500、Boss 随从与同屏预算、难度档位三选、初始技能六选一、4 种低威胁杂兵、技能图标接入三选一卡面 | |
| 010-readable-feedback | 补齐 GDD《玩家可见》写死但未落地的 8 条：拾取范围可视化、受击方位指示、Boss 登场规则告知、阶段切换狂暴层数告知、竖屏降级提示、结算面板补全、标题时长与横屏提示 | 009-prep-tuning-fodder |
| mobile-verification | 移动端真机验证：把 GDD《移动端方案（硬性要求）》《屏幕方向与全屏》《画质档位设置》里已写死、但运行时没有证据的条款逐条变成可复跑的断言，并产出真机验收清单 | skills, monsters |
| 012-slinger-fairness | 投石手躲避公平：预警时长、落点判定半径（按「屏幕 px 下限」表述）、落点信号组合三项裁决写进 GDD，并同步 `config/enemies.json` | |

## Done When

- [x] 项目已从 bounce-parkour 原型转向为幸存者类游戏：连续战场中玩家自动攻击、敌人成群逼近、经验珠拾取、升级三选一生效
- [x] 6 个主动技能与 6 个被动词条全部可用，各自有 Lv1-5 等级进化行为差异
- [x] 8 种怪物原型 + 1 个 Boss 各自具备独立 AI 行为（非换皮），随时间轴难度递增
- [x] 手机浏览器可玩：横屏下虚拟摇杆驱动移动、闪避键可用，全程无需键盘；竖屏有明确的旋转提示
- [x] 运行时无 JS 报错，桌面端与移动端视口均能正确渲染，HUD 不错位
- [ ] `.vibegame/GDD.md` 完整落地并经用户确认，美术参考图经用户确认
- [x] GDD《玩家可见》两张表与《结算界面必须展示的信息》表全部写死项落地：拾取范围可见、受击有方位指示、Boss 登场与阶段切换有规则告知、竖屏降级有提示、结算面板字段齐全且用图标槽显示构筑

> 本轮目标覆盖上一轮的「弹跳平台 demo」目标（上一轮 Done When 已全部勾选完成）。上一轮产物作为基线来源被本次 stage1 替换，不再作为交付目标。

## Notes

- GDD 忠实度校验：`vibegame vlm` 在本项目当前不可靠——对完整 GDD 与对**故意截断**的 GDD 均返回 `None`，无区分度，故不采信。已由 Lead 逐条人工核对用户原话与 GDD 正文，结论：无遗漏、无削弱、无矛盾（用户原话的两项硬要求——「技能与怪物重新设计」「手机浏览器可玩」在 GDD 中均有专章落实）。
- `vibegame vlm` 工具本身可调用（无 429 时的短文本调用正常），仅长文本比对场景返回无效值。

## 本轮（任务 011）范围说明

用户在本轮点了「真机移动端验证」。本轮把 GDD《移动端方案（硬性要求）》《屏幕方向与全屏》《画质档位设置》里
**已经写死、但运行时没有证据**的条款逐条变成可复跑的断言，并产出真机验收清单交给用户拿手机实跑。

- 任务 010 已于本轮开始前完成并验收（全量回归 11/11 通过），任务目录 `.vibegame/tasks/010-010-readable-feedback/`。
- 任务 011 的产品输入：`.vibegame/tasks/011-mobile-verification/prd.md`（lead 编写，7 个 Feature Spec + 18 条 Edge Cases + 4 条 Terminal States）。
- lead 评审：`.vibegame/tasks/011-mobile-verification/lead-review.md`（风险裁决 R1–R9 + 新增缺陷 D7/D8）。
- 真机交接件：`.vibegame/tasks/011-mobile-verification/device-checklist.md`（A–H 分组清单，用户逐条勾选回报）。

### 本轮 lead 实测发现（手机尺寸下的真机级证据）

用 iPhone UA + 844×390 视口在真实浏览器里跑了一遍，抓到两条既有套件**结构上测不到**的问题：

- **D7 触摸目标在手机尺度下全部缩水**：DOM UI 被 `transform: scale(canvasWidth/960)` 缩放，CSS 里的 64px/46px/44px 是逻辑 px，
  会跟着缩小；但 GDD 的 56px/44px 是屏幕 px。手机实测：闪避键 46px、覆盖层按钮 33px 高、HUD 暂停键 32px，**全部低于下限**。
  既有 `assert_mobile.py` 之所以一直是绿的：`set_viewport()` 只改 `innerWidth/innerHeight`，Phaser canvas 尺寸不变，缩放系数从没被测过。
- **D8 运行时依赖外网**：Phaser 来自 jsdelivr、像素字体来自 Google Fonts——手机网络到不了就是整页白屏。
  lead 已把两者 vendor 到本地（`engine/vendor/phaser.min.js`、`engine/vendor/fonts/`），实测拦截全部非本机请求后仍能加载进战斗、零外部请求、零报错。

### 用户真机反馈（2026-12-13 14:00，任务 011 进行中）

用户拿手机试玩后报了 4 条，lead 已在 iPhone UA 下逐条复现：

| 用户反馈 | 根因 | 归属 |
|---|---|---|
| 难度/初始技能/画质**选不了** | 子面板按钮用 `document.createElement('button')` 另建、**没绑 click**；`_handleAction` 的 `difficulty:` / `quality:` / `starterSkill:` 分支是死代码。自动化永远绿是因为测试从没点过真实 DOM 按钮 | 011（PRD §8） |
| 横屏切竖屏后**点击无响应** | 触摸目标按逻辑 px 写、被 `S = min(containerW/960, containerH/540)` 缩放：竖屏 S≈0.406 → 闪避键 26px / 遮罩按钮 19px / 暂停键 18px；且竖屏**没有出现遮罩**，画布只剩 390×219 窄带 | 011（PRD §9 + §10） |
| **血条看不清** | HP/XP 条是贴图裁剪（`StatusBarModule._applyCrop`），直接压在沙地上，没有深色底板/描边 | 011（PRD §11） |
| 投石手**石弹难躲** | `warningSeconds: 0.6` + `rockImpactRadius: 28`（逻辑 px），手机上落点直径比可点按钮还小 | **012**（玩法数值 → 走 GDD 变更） |

前 3 条并入任务 011 的 architect 实现（缺陷编号 D9–D12），第 4 条单开任务 012 由 designer 先改 GDD。
另有一条**教训**写进 GDD：凡涉及空间/时间的数值都要标注是「屏幕 px」还是「逻辑 px」。

### 派工顺序

architect（plan.md + context.json，修订 1 次）→ player Phase A（只写测试）→ Route A 实现 → auditor（静态审查）→ player Phase B（运行时验证）→ lead 验收。

### 2026-12-14 12:27–13:10：游戏「完全打不开」的真正根因与修复（lead 直修）

**根因不是网络，也不是守护进程本身**。是一条未实现的方法把启动流程打断：

```
modules/StatusBarModule.js:73   this._applyTint(this.leftRate)   ← StatusBarModule 没有这个方法
```

异常在 `StatusBarModule.ready()` 中途抛出 → 血条槽位/描边/图标/初始填充率全部没执行 →
`engine/boot.js` 的 `host.onReady` 走不完 → `window.__vibegame_ready` 永不置位 →
RuntimeBridge 从不连接 → `vibegame run` 的守护进程在 `except` 后走 `finally: _stop_server_process(proc)`
→ **服务器被连带杀掉**。所以用户看到的是「网页打开了但没法玩，而且服务也打不开」。

**已修**：
1. `modules/StatusBarModule.js`：实现 `_applyTint()`，并把调用点从 `ready()` 移到 `setLeftRate()`；
   同时删掉 `cfg.track` 深色底板分支（PRD §11 明令禁止）。
2. 亮色血条：`hp_bar.png` 原贴图亮度 **0.22**（比沙地 0.65 还暗），`setTint()` 是相乘救不亮 →
   改用 **`setTintFill()`**。实测填充像素 `(92,255,77)` 亮度 **0.814**，沙地 0.664，差值 **+0.150**。
   三档色：亮绿 `#7dff4d` / 亮黄 `#ffe14d`（HP ≥30% 仍是亮黄，PRD 要求）/ 亮红 `#ff5a3c`；XP 亮青 `#7ef2ff`。
   两者均加 2px 深色描边，只定边界、不做底板。

**验证**（真实 DOM 点击，非 `_handleAction` 走捷径）：
难度/初始技能/画质三块面板**全部可点可改文案**；开始狩猎进入战斗；横屏→竖屏弹出「请横持设备」遮罩，
`仍要竖屏游玩` 真实点击成功（`--ui-scale` 0.40625），转回横屏恢复 0.72222。全程零 pageerror。

证据：`tasks/011-mobile-verification/evidence/lead-smoke/`（6 张截图 + 2 份结果 JSON）。

### 2026-12-14 13:20–13:50：任务 012 裁决完成 + 任务 011 静态审查通过

**任务 012（投石手躲避公平性）—— designer 已交卷**
产出：`.vibegame/tasks/012-012-slinger-fairness/log.md`（21KB）+ GDD 正文新增 4 节
（《数值口径约定》/《落点公平契约》/《Boss 设计的公平性检查》/《Designer（任务 012）》）。

核心裁决（**三档难度逐项相同** —— 难度只缩放伤害与密度，不缩放提示）：
- 落点预警总时长 **1.8s**（预警期 1.0s + 飞行期 0.8s），旧值 0.6s；
- 落点圈**屏幕直径下限 56 屏幕 px**（旧值竖屏只有 ≈23 屏幕 px，比菜单按钮还小一个量级）；
- 桌面判定半径 **32 逻辑 px**；绘制圈半径 = 判定半径 + 玩家碰撞半径 16 → **圈外绝对安全**；
- **落点在预警圈出现那一刻一次性锁定，绝不追踪玩家** → 预警期就是可躲窗口；
- 出手间隔 2.5s → **2.0s**（预警变长会稀释压力，用出手更密补回来，落点密度不减）；
- 同屏最多 **1 个**投石手预警圈；Boss 石弹列**共用同一套 rock 参数**（圈可见 1.7s、三发同时出手、判定半径 32）；
- 闪避可解核算：闪避位移 240 逻辑 px ≫ 最苛刻平台需脱离距离 ≈86 逻辑 px，且落地前 0.30s 无敌帧可覆盖 → **能靠闪避躲开**；
- 顺带发现并要求一并修的隐患：`scripts/EnemyProjectile.js` 读 `player.contactRadius`，
  而 `Player` 上**根本没有这个属性** → 实际取 0（判的是中心进圈，代码本意却是身体进圈）。

**任务 011 —— architect 静态审查通过**
- P0 修复（`_applyTint` / `setTintFill` / 删深色底板）判定成立可保留，且实测填充像素
  `(125,255,77)` 证明 `setTintFill` 是替换色不是相乘；裁剪框仍满条 → 裁剪与着色同帧生效。
- plan.md §3 的字段缺口**全部补齐**（本轮只改了 `scripts/GameManager.js` 的 `runtimeState()` 透传，零玩法影响）。
- 命中区扩展层 class 名写死为 **`vg-hit-area`**（真实 DOM 元素，不可见，点击冒泡进按钮）。
- 实测屏幕 px：闪避键命中区 **56.0**、暂停键 **44.0**、覆盖层按钮高 **44.0** —— 绘制尺寸 64/44/46 **一字未改**。
- `vibegame check .` → PASSED（6 条 warning 全是 `modules/` 继承的既有提示，非回归）。

**用户早前要求的「无技能普通怪」已完整落地并实机验证在刷**
`config/enemies.json` 4 种：`dust_wisp` 8HP / `shard` 14HP / `empty_jar` 20HP / `sand_husk` 26HP，
全部 `behavior: "approach"`（零特殊能力）、零新美术（复用 `enemy_splitter` / `enemy_bladder` + tint + visualScale）；
从第 1 波就在刷怪池里，`fodderWeights` = 0.4/0.3/0.2/0.1。运行时实测 `lastSpawns` 里确有 `dust_wisp` / `shard`。

**环境侧根因（与产品代码无关，但会让「服务打不开」和「测试莫名挂死」同时发生）**
崩溃时代遗留的两套 runtime（8766 / 8767）的守护进程还活着、页面已崩，Chromium 的 GPU 进程**空转吃满 CPU**
（99% + 80%），4 核机负载飙到 **31** → `continue` 命令从 0.5s 变成 42s，测试套件因此连环超时。
清理这批僵尸进程后负载回落到 13 并继续下降。**教训：守护进程随页面异常退出时，
浏览器不会跟着退出，会变成吃满 CPU 的孤儿。**
