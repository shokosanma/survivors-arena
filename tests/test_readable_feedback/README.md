# tests/test_readable_feedback

任务 010《可读反馈》的回归套件。断言按 `prd.md` 的七个章节拆开，一个文件对应一个主题。

## 运行

```bash
export PORT=8765
export NO_PROXY="127.0.0.1,localhost,0.0.0.0"
tests/test_readable_feedback/test.sh
```

* `PORT` 必填，指向运行中的 runtime（`vibegame run . -b --headless`）。
* 所有产物只落在 `tests/test_readable_feedback/evidence/`：状态快照 `*.json`、截图 `*.png`。
* 断言失败时脚本以非零码退出，**不关闭 runtime**（可在失败帧上直接 `vibegame play --port $PORT snapshot` 复查）。
* 断言脚本也可以单独运行：`python3 tests/test_readable_feedback/assert_notices.py tests/test_readable_feedback/evidence`。

## 文件与覆盖范围

| 文件 | prd.md | 覆盖的验收要点 |
|---|---|---|
| `feedbackkit.py` | — | 共享 fixture：Runtime 驱动（`tests/lib/vgrt.py`）、契约读取器、DOM 读取器、场景 fixture（title→combat / 空场 / Boss / 竖屏）、逻辑 tick |
| `assert_pickup_ring.py` | §1 | 开局半径 ≈90；跟随玩家；「拾荒直觉」后半径变大；半径 ≤40 不绘制；不参与判定（无 physics body / 无 collider，经验珠吸附半径不变） |
| `assert_damage_indicator.py` | §2 | 受击出现指示且朝向来源；≤0.8s 消失；重复受击刷新不叠加；无敌帧内不触发；零向量只闪烁；真实怪从左/从右命中朝向不同 |
| `assert_notices.py` | §3 + §4a | Boss 登场告知含「没有时间限制」「随阶段与时间变强」；可见 ≥3s；每局一次；阶段 2/3 告知的狂暴层数 == `boss.berserkStacks`；跨段跳跃只发一次且显示最终层数；层数不超上限 |
| `assert_demo_attack.py` | §4b | 阶段 2 示范 `sandWall`、阶段 3 示范 `slam`；示范带地面预警；预警早于伤害；示范是该阶段第一次攻击 |
| `assert_portrait_notice.py` | §5 | 竖屏降级后能读到「视野已放大」「敌人密度已下调」；提示不被遮罩盖住（遮罩已关闭） |
| `assert_result_panel.py` | §6 | 狂暴次数 0 也显示；Boss 战时长行（有/无）；6+6 图标槽；未解锁为 `is-locked` 空槽且无等级；可见文本无英文 id；胜利评语非空；战败死因以「死于」开头；撤退「主动撤退」；存活时长 `m:ss`；画质自动档显示实际档位并注明「自动」；槽位数据缺失按未解锁处理 |
| `assert_title_info.py` | §7 | 标题能读到「4:20」与「横屏推荐」；时长数字 == `config/director.json → boss.startSeconds` 格式化结果；回标题后仍然常驻 |

## 依赖的 Runtime State Contract（plan.md §5）

节点 id：`pickup_ring`、`damage_indicator`；通知与结算数据在 `overlay`（`OverlayMenus`）节点上。

| 字段 | 用途 |
|---|---|
| `pickup_ring.radius` / `.visible` / `.x` / `.y` | 圆环半径、是否绘制、圆心 |
| `damage_indicator.visible` / `.dirX` / `.dirY` / `.angle` / `.remaining` / `.hitCount` / `.flashOnly` | 方位指示的完整状态 |
| `overlay.notices.bossIntro.visible/.text/.showCount` | Boss 登场告知 |
| `overlay.notices.phaseNotice.visible/.text/.stacks/.showCount` | 阶段切换告知 |
| `overlay.notices.portraitNotice.visible/.text/.showCount` | 竖屏降级告知 |
| `overlay.resultStats.berserkCount/.bossElapsedSeconds/.elapsedSeconds/.qualityTier/.qualityEffectiveTier/.comment` | 结算数据 |
| `boss.demoAttack` / `.demoShown` / `.telegraph` | 新招前摇示范 |
| `boss.berserkStacks` | 狂暴层数（与告知里的数字比对） |
| `wave_director.hazards[].state` | 地面危险体的 `telegraph` / `active` |

DOM 选择器（plan.md §5）：结算行 `.vg-stat-row[data-stat="<key>"] .vg-stat-value`、构筑槽 `.vg-build-slots[data-kind="active|passive"] .vg-build-slot[data-slot-id="<id>"]`、通知 `#vg-menu-<id>-outer .vg-notice-text`、标题 `#vg-title-info #vg-title-duration` / `#vg-title-orientation`。

## 需要截图 / 无法用状态断言的条目

| claim | 状态能证明的部分 | 还需要什么 |
|---|---|---|
| §1.2 圆环是「沙地上的范围圈」而不是纯色块 | 半径、描边存在、层级 | 截图 `evidence/ring_start.png` / `ring_scavenging.png`，人工或 VLM 判读 |
| §2.2 箭头一眼能读出方向 | `dirX/dirY`、`angle`、单一实例、时长 | 截图 `evidence/damage_indicator.png`，人工判读 |
| §4.3 玩家在第一次被新招命中前已经见过前摇 | 预警早于伤害、示范是该阶段第一次攻击 | reviewer 实机试玩一次（认知判断） |
| §6.3d 评语「贴合本局风格」 | 评语非空 | 截图 `evidence/result_victory.png`，人工判读 |
| §6.3c 未解锁槽是「灰色空槽」 | `is-locked` 类、无等级数字 | 截图 `evidence/result_build_slots.png`，人工判读灰色 |
| §5.2 / §7.2 文案是否真的帮玩家理解 | 两条事实出现在文本里 | reviewer 实机读一遍 |

## 设计注意

* **不依赖偶然时机**：没有 `sleep`，帧用 `continue -f N` 或逻辑 tick（`sceneTree.propagateUpdate`）推进；同一串输入总是得到同一状态。
* **方向约定**：prd.md §2.2 的向量是「来源 → 玩家」，指示器要取反指向来源；真实伤害路径靠 `Player.takeDamage(..., sourcePoint)` 传来源坐标（`scripts/Player.js`），所以怪从左打 → `dirX < 0`，从右打 → `dirX > 0`。
* **时间类断言**：PRD 只给了上限，所以断言写成「`remaining <= 0.8`」+「推进若干帧后 `visible == false`」，不写死毫秒。
* **无敌帧**：`debugSetInvuln(0)` 可以在两次直接伤害之间清掉无敌窗口；`debugSetInvuln(999)` 用来让玩家在观察期间活着。
