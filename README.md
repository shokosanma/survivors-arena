# 深渊狩猎 · Survivors Arena

一款运行在浏览器里的像素风幸存者类（Survivors-like）游戏，桌面和手机都能玩。你不用按攻击键，六件「余烬器物」会自动释放技能，你只负责走位和闪避，在黄昏荒漠的遗迹里撑过 4:20，然后击败最终 Boss「深渊监工」。

**在线试玩：** [shokosanma.github.io/survivors-arena](https://shokosanma.github.io/survivors-arena/)

> 本项目基于 VibeGame 引擎（Phaser 3），由一组分工明确的 AI agent（策划、美术、架构、程序、审查、试玩）协作开发。

## 特性

- **走位即施法**：只有「移动」和「闪避」两个操作，技能全部自动释放。每个技能都对站位提出不同要求，选技能就是选打法。
- **6 个主动技能 + 6 个被动词条**：每个技能有 Lv1–Lv5 五级，每级都是行为变化而不只是加数值；部分技能之间存在协同效果。
- **8 种怪物原型 + 4 种低威胁杂兵 + 1 个三阶段 Boss**：每种怪都有可读的前摇和明确的走位解法，不存在只能硬扛的怪。
- **公平契约**：所有伤害来源都必须「看得见、躲得开、知道是谁打的」，例如投石手的落点预警圈在手机屏幕上直径不小于 56 px。
- **移动端优先**：虚拟摇杆 + 闪避按钮、刘海屏安全区适配、横屏主玩法与竖屏降级模式、四档画质自动切换，离线也能加载字体等资源。
- **纯静态部署**：无需构建步骤，任意静态文件服务器即可运行，已部署在 GitHub Pages。

## 玩法

### 操作

| 动作 | 键盘 | 触屏 |
|---|---|---|
| 移动 | `WASD` / 方向键 | 左半屏虚拟摇杆（触摸点即原点） |
| 闪避（短暂无敌，有冷却） | `Space` / `Shift` | 右下角闪避按钮 |
| 升级三选一 | `1` / `2` / `3` 或点击卡片 | 点击卡片 |
| 暂停 | `Esc` | 右上角暂停按钮 |

没有攻击键，技能按各自冷却自动释放。

### 一局的流程

1. **标题页**选择难度档位、初始技能、画质档位。
2. **战役阶段（0:00–4:20）**：怪潮按时间轴逐步加压，大约每 30 秒出现一种新怪或新编队。击杀掉落经验珠，经验满后升级三选一。
3. **Boss 战**：4:20 深渊监工登场。Boss 战没有硬性时间上限，但 Boss 的「狂暴」层数会随阶段和时间累加，提高攻击频率和伤害。
4. **结算**：击败 Boss 判胜，玩家生命归零判负；也可以从暂停菜单「撤退并结算」。结算页展示本局难度、初始技能和 build。

### 开局选项

| 选项 | 可选值 | 说明 |
|---|---|---|
| 难度档位 | 行沙（简单）/ 拾荒（普通，默认）/ 监工（困难） | 只影响怪物和经验，不改变玩家自身数值 |
| 初始技能 | 随机（默认）/ 回旋刃 / 链式闪电 / 灼热领域 / 追猎蜂群 / 冰封新星 / 血镰 | 从 Lv1 开始，不额外占用升级次数 |
| 画质档位 | auto / high / medium / low | 只影响表现层，不改变任何判定 |

选择保存在浏览器 `localStorage` 中（键名 `survivors:difficulty`、`survivors:starterSkill`、`survivors:quality`）。

### 技能

| 主动技能 | 对站位的要求 |
|---|---|
| 回旋刃 | 贴身环绕，怪要靠近才打得满 |
| 链式闪电 | 往人堆里走，目标越多越划算 |
| 灼热领域 | Lv2 起火域跟随玩家，拖着火走 |
| 追猎蜂群 | 兜底输出，不挑站位 |
| 冰封新星 | 以自身为中心爆发，鼓励冲进怪群 |
| 血镰 | 自动朝向最近的敌人，需要贴近目标 |

被动词条：迅捷步伐（移速）、血脉（最大生命与微量回复）、拾荒直觉（拾取范围）、迅捷施法（冷却）、致命弱点（暴击）、锐化（伤害）。

### 敌人

| 怪物 | 特点 | 走位解法 |
|---|---|---|
| 冲刺兽 | 蓄力后直线突进，撞墙后眩晕 | 横向躲开沙尘线，趁眩晕追杀 |
| 环游者 | 绕玩家转圈，再沿切线横斩 | 往圆心切或拉开半径 |
| 投石手 | 远处抛石弹，落点预警圈先于石弹出现 | 站到圈外，圈外必安全 |
| 爆囊 | 靠近后自爆 | 远程击杀或用击退推开 |
| 分裂体 | 死亡时分裂成两只幼体 | 用范围伤害一次清场 |
| 隐匿者 | 隐身接近后闪现贴身 | 用范围技能覆盖它的必经之路 |
| 召魂者 | 躲在后方召唤冲刺兽幼体 | 优先击杀 |
| 盾卫 | 正面 120° 免疫伤害 | 绕到侧面或背后 |
| 深渊监工（Boss） | 三段血条、三个阶段，会狂暴 | 读前摇、躲预警 |

另有沙壳、空陶瓮、碎陶片、沙尘四种低威胁杂兵，没有特殊能力。

## 快速开始

### 在线试玩

直接打开 [GitHub Pages 上的版本](https://shokosanma.github.io/survivors-arena/)。手机上请横持设备；竖持时可以选择「仍要竖屏游玩」进入降级模式。

### 本地运行（发布包）

美术和音频资源目录 `assets/` 在开发分支里被 `.gitignore` 忽略，只提交了 `assets/manifest.json`。想直接在本地玩，请使用包含完整资源的 `release` 分支：

```bash
git clone -b release https://github.com/shokosanma/survivors-arena.git
cd survivors-arena
python3 -m http.server 8000
```

然后在浏览器打开 `http://127.0.0.1:8000/`。

### 本地开发

开发需要安装 VibeGame 命令行工具，并自行准备 `assets/` 下的美术资源（可用 `tools/` 中的资产工具链重新生成）。

```bash
git clone https://github.com/shokosanma/survivors-arena.git
cd survivors-arena
vibegame run .
```

生成发布包（写入本地 `release` 分支，不会自动推送）：

```bash
vibegame release --dry-run   # 只检查发布内容
vibegame release
```

## 目录结构

```
.
├── index.html              # 游戏入口
├── project.json            # 项目配置：分辨率 960×540、启动场景、输入映射、发布额外目录
├── scenes/                 # 场景（main.scene.json）
├── entities/               # 可复用的节点模板（玩家、怪物、Boss、技能特效、掉落物）
├── scripts/                # 游戏逻辑：波次导演、技能系统、升级、HUD、触屏控制、画质管理等
├── modules/                # 可复用的玩法模块（升级卡、小地图、状态栏、覆盖层菜单等）
├── config/                 # 数值配置：技能、被动、怪物、波次、难度、画质、输入映射
├── engine/                 # VibeGame 运行时与本地化的第三方依赖（Phaser、像素字体）
├── assets/manifest.json    # 资源清单（资源文件本身不在开发分支中）
├── tests/                  # 端到端回归测试，驱动运行中的游戏实例做断言与截图
├── tools/                  # 美术资产生成工具链、MiniMax 出图兼容层、对话记录归档工具
├── .vibegame/              # 设计文档、引擎规范、任务记录、agent 团队配置与 hooks
├── .claude/ / .codex/      # Claude Code 与 Codex 两侧的 agent 角色定义和技能
└── AGENTS.md / CLAUDE.md   # agent 协作约定与术语表
```

数值几乎全部放在 `config/*.json` 里，调平衡通常不需要改代码。

## 测试

`tests/` 下每个 `test_<主题>/` 目录是一组端到端回归测试，通过运行时的 REST 接口推进帧、注入输入、读取快照并截图，所有产物写入该目录下的 `evidence/`（已被忽略）。

```bash
vibegame run .                                  # 先启动运行时
PORT=<运行时端口> tests/test_player_move/test.sh # 再逐个运行测试
```

现有测试覆盖：玩家移动、战斗循环、技能、怪物、治疗珠掉落、开局准备与杂兵、HUD 与菜单、画质设置、竖屏降级、可读性反馈、死亡重开、移动端验证、美术与音频打磨。没有统一的汇总脚本，按需单独运行。

## 设计文档

- [`.vibegame/GDD.md`](.vibegame/GDD.md)：游戏设计文档（核心体验、技能与怪物数值、Boss 设计、移动端方案、公平契约）
- [`.vibegame/play.md`](.vibegame/play.md)：玩法速查，供试玩与测试参考
- [`.vibegame/assets.md`](.vibegame/assets.md)：已注册的美术与音频资源清单
- [`.vibegame/spec/`](.vibegame/spec/)：引擎指南、系统规范、设计理论
- [`.vibegame/tasks/`](.vibegame/tasks/)：各开发任务的需求、技术方案和执行记录

## 开发工具

`tools/` 目录的详细说明见 [`tools/README.md`](tools/README.md)，主要包括：

- **`minimax_image_shim.py`**：把 MiniMax 原生图像接口转换成 OpenAI Images 接口格式，让 VibeGame 的美术 agent 可以用 MiniMax 出图。用 `./tools/start_image_shim.sh` 在 tmux 中常驻启动。
- **美术资产工具链**：`build_art_assets.py`、`build_game_assets.py`、`extract_sprites.py`、`make_seamless_ground.py`、`make_bgm.py` 等，用于生成、切图、补色和注册资源。
- **`archive_agent_transcripts.py`**：把超过指定天数的 agent 对话记录移入归档区，保留清单，可整批还原。

## 致谢

- [Phaser 3](https://phaser.io/)：游戏渲染与物理
- [Press Start 2P](https://fonts.google.com/specimen/Press+Start+2P)：像素字体（SIL Open Font License）
- [@sinonjs/fake-timers](https://github.com/sinonjs/fake-timers)：测试用的可控时钟
- 玩法参考：Vampire Survivors、Brotato、Hades、20 Minutes Till Dawn
