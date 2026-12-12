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

## Done When

- [ ] 项目已从 bounce-parkour 原型转向为幸存者类游戏：连续战场中玩家自动攻击、敌人成群逼近、经验珠拾取、升级三选一生效
- [ ] 6 个主动技能与 6 个被动词条全部可用，各自有 Lv1-5 等级进化行为差异
- [ ] 8 种怪物原型 + 1 个 Boss 各自具备独立 AI 行为（非换皮），随时间轴难度递增
- [ ] 手机浏览器可玩：横屏下虚拟摇杆驱动移动、闪避键可用，全程无需键盘；竖屏有明确的旋转提示
- [ ] 运行时无 JS 报错，桌面端与移动端视口均能正确渲染，HUD 不错位
- [ ] `.vibegame/GDD.md` 完整落地并经用户确认，美术参考图经用户确认
- [ ] GDD《玩家可见》两张表与《结算界面必须展示的信息》表全部写死项落地：拾取范围可见、受击有方位指示、Boss 登场与阶段切换有规则告知、竖屏降级有提示、结算面板字段齐全且用图标槽显示构筑

> 本轮目标覆盖上一轮的「弹跳平台 demo」目标（上一轮 Done When 已全部勾选完成）。上一轮产物作为基线来源被本次 stage1 替换，不再作为交付目标。

## Notes

- GDD 忠实度校验：`vibegame vlm` 在本项目当前不可靠——对完整 GDD 与对**故意截断**的 GDD 均返回 `None`，无区分度，故不采信。已由 Lead 逐条人工核对用户原话与 GDD 正文，结论：无遗漏、无削弱、无矛盾（用户原话的两项硬要求——「技能与怪物重新设计」「手机浏览器可玩」在 GDD 中均有专章落实）。
- `vibegame vlm` 工具本身可调用（无 429 时的短文本调用正常），仅长文本比对场景返回无效值。

## 本轮（任务 010）范围说明

用户在本轮未提出新需求，本轮由 lead 依据 GDD《玩家可见》章节自行识别出的**实现缺口**驱动：
任务 009 落地了 GDD v1.3 的三条裁决与三条用户新需求后，lead 逐条核对 GDD 写死的"玩家必须能读到什么"，
发现 8 条尚未落地的项，全部为**只增不改的可读性补全**（不改变任何判定、数值、狂暴算法、难度缩放）。

- 任务 009 已于本轮开始前完成并验收（全量回归 10/10 通过），任务目录 `.vibegame/tasks/009-009-prep-tuning-fodder/`。
- 任务 010 的产品输入：`.vibegame/tasks/010-010-readable-feedback/prd.md`（lead 编写，7 个 Feature Spec + 15 条 Edge Cases）。
- 派工顺序：architect（plan.md + context.json）→ player Phase A（只写测试）→ Route A 实现 → auditor（静态审查）→ player Phase B（运行时验证）→ lead 验收。
