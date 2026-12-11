# Asset Inventory

<!-- Maintained by the artist agent and by the task 005 lead. -->

风格基调：**暖沙 + 青蓝暮影 + 像素**。逻辑分辨率恒定 960×540，所有精灵按该比例设计，不拉伸。

## Sprites

| manifest key | 文件 | 尺寸 | pivot | 说明 |
|---|---|---|---|---|
| `player` | `assets/sprites/player_sheet.png` | 120×215（4 列 × 5 行 × 30×43） | [0.5, 0.5] | 玩家（拾光者）atlas，20 帧：idle×4 / move×4 / dash×4 / hurt×4 / dead×4 |
| `enemy_charger` | `assets/sprites/enemy_charger.png` | 44×44 | [0.5, 0.5] | 冲刺兽 |
| `enemy_circler` | `assets/sprites/enemy_circler.png` | 44×44 | [0.5, 0.5] | 环游者 |
| `enemy_slinger` | `assets/sprites/enemy_slinger.png` | 44×44 | [0.5, 0.5] | 投石手 |
| `enemy_bladder` | `assets/sprites/enemy_bladder.png` | 44×44 | [0.5, 0.5] | 爆囊 |
| `enemy_splitter` | `assets/sprites/enemy_splitter.png` | 44×44 | [0.5, 0.5] | 分裂体 |
| `enemy_sneak` | `assets/sprites/enemy_sneak.png` | 44×44 | [0.5, 0.5] | 隐匿者（运行时常态 alpha 0.62） |
| `enemy_summoner` | `assets/sprites/enemy_summoner.png` | 44×44 | [0.5, 0.5] | 召魂者 |
| `enemy_shieldbearer` | `assets/sprites/enemy_shieldbearer.png` | 44×44 | [0.5, 0.5] | 盾卫 |
| `boss` | `assets/sprites/boss_overseer.png` | 192×64（3 × 64×64） | [0.5, 0.5] | 深渊监工 atlas：`phase_1` / `phase_2` / `phase_3` |
| `prop_pillar_broken` | `assets/sprites/prop_pillar_broken.png` | 36×57 | [0.5, 0.5] | 残柱 |
| `prop_rubble_pile` | `assets/sprites/prop_rubble_pile.png` | 58×46 | [0.5, 0.5] | 坍塌塔基 |
| `prop_ruin_wall` | `assets/sprites/prop_ruin_wall.png` | 59×50 | [0.5, 0.5] | 风蚀岩壁 |
| `fx_chain_lightning` | `assets/sprites/fx_chain_lightning.png` | 61×47 | [0.5, 0.5] | 链电连线 |
| `fx_chain_lightning_b` | `assets/sprites/fx_chain_lightning_b.png` | 69×45 | [0.5, 0.5] | 链电连线（第二段） |
| `fx_fire_ring` | `assets/sprites/fx_fire_ring.png` | 56×26 | [0.5, 0.5] | 火环 / 灼热领域 |

### 尚待替换的占位条目（manifest 中的 `placeholder_image`）

`dust_puff` / `blade_placeholder` / `rock_placeholder` / `stinger_placeholder` /
`scythe_placeholder` / `frost_placeholder` / `sand_arc_placeholder` —— 均为 `placeholder_image` 类型，
**无文件路径**，是技能与通用特效的临时占位。等对应精灵（沙尘、回旋刃、石弹、追猎蜂、血镰、
冰封新星、沙弧）产出真实像素后，逐个替换为 `image` / `atlas` 条目并删除占位专用的 `shape` / `color`。

> 旧的占位精灵（`player_lightpicker.png`、`enemy_beast_*.png`、`enemy_sac_brown.png`、
> `enemy_golem_sand.png`、`enemy_statue_guard.png`）保留在 `assets/sprites/` 里作为回滚存档，
> 其中 5 张被 `tools/build_art_assets.py` 的 `job_enemy_legacy` 复用为旧怪物的归一化来源。

## Tilesets

| manifest key | 文件 | 尺寸 | tileSize | 说明 |
|---|---|---|---|---|
| `arena_semantic` | `assets/sprites/tileset_arena.png` | 200×160 | 40 | 5 列 × 4 行，行主序，index 0..17 与 `manifest.arena_semantic.tiles` 严格对应 |

语义 index 顺序：
`0 sand` / `1 sand_alt` / `2 plaza` / `3 hollow` / `4 pillar_face` / `5 pillar_top` /
`6 altar_face` / `7 altar_top` / `8 tower_face` / `9 tower_top` / `10 rubble_face` /
`11 rubble_top` / `12 wall_face` / `13 wall_top` / `14 well_face` / `15 well_top` /
`16 bound_face` / `17 bound_top`。

> `sand` / `sand_alt` / `plaza` 三张地面砖以 **alpha 0.35** 叠在无缝地面上（它们是色调而不是表面）；
> `hollow` 与全部结构砖保持不透明，保证「可走格」不会被误读成实心障碍（PRD Edge 3）。

## Ground

| manifest key | 文件 | 尺寸 | 说明 |
|---|---|---|---|
| `ground_desert` | `assets/ground/desert_ground.png` | 392×260 | 无缝沙地（镜像折叠构造，接缝误差 0.100 / 内部 4.998 = 0.02×） |
| `ground_desert_mosaic` | `assets/ground/desert_ground_mosaic.png` | 784×520 | 竞技场实际铺用的底纹：4 份镜像变体拼成的马赛克，把可见重复周期推到 784×520（大于 960×540 的视口） |

原图存档：`assets/ground/desert_ground_raw.png`；平铺自检图：`assets/ground/_seam_check.png`。

## UI

| manifest key | 文件 | 尺寸 | 说明 |
|---|---|---|---|
| `hp_slot` | `assets/ui/hp_slot.png` | 220×14 | 血条槽位底框 |
| `hp_bar` | `assets/ui/hp_bar.png` | 216×10 | 血条填充 |
| `xp_slot` | `assets/ui/xp_slot.png` | 220×8 | 经验条槽位底框 |
| `xp_bar` | `assets/ui/xp_bar.png` | 216×6 | 经验条填充 |
| `ui_slot_active` | `assets/ui/ui_slot_active.png` | 28×28 | 主动技能槽 |
| `ui_slot_passive` | `assets/ui/ui_slot_passive.png` | 28×28 | 被动词条槽 |
| `joystick_base` | `assets/ui/joystick_base.png` | 120×120 | 虚拟摇杆底座 |
| `dash_button` | `assets/ui/dash_button.png` | 64×64 | 闪避键（触摸区 ≥56px） |
| `rotate_hint` | `assets/ui/rotate_hint.png` | 64×64 | 竖屏遮罩的「旋转设备」图标（**脚本绘制**：手机 + 环形箭头） |
| `rotate_button` | `assets/ui/rotate_button.png` | 48×48 | 标题 / 暂停菜单的旋转按钮图标（**脚本绘制**） |
| `fullscreen_button` | `assets/ui/fullscreen_button.png` | 48×48 | 标题 / 暂停菜单的全屏按钮图标（**脚本绘制**：四角括号） |
| `berserk_badge` | `assets/ui/berserk_badge.png` | 32×32 | Boss 狂暴徽章 |
| `quality_icon` | `assets/ui/quality_icon.png` | 32×32 | 画质面板标题图标 |

## Audio

### 背景音乐（MP3 文件）

| 用途 | manifest 外路径 | 时长 | 体积 | 说明 |
|---|---|---|---|---|
| 标题 / 主菜单 | `assets/audio/bgm_title.mp3` | 99.0s | 1.32 MB | 96 BPM 合成器波（Synthwave），Am–F–C–G |
| 战斗 | `assets/audio/bgm_combat.mp3` | 93.1s | 1.24 MB | 140 BPM Eurodance，四踩底鼓 + 侧链泵感 + 16 分琶音 |
| Boss 战 | `assets/audio/bgm_boss.mp3` | 89.1s | 1.19 MB | 158 BPM 硬核 Trance，脉冲波主旋律 + 失真贝斯 |
| 结算 | `assets/audio/bgm_result.mp3` | 91.3s | 1.25 MB | 88 BPM 慢速电子，柔和三角波和弦 |

- 全部由 `tools/make_bgm.py` 程序化合成（加法合成 + 超采样抗混叠 + 侧链 + 延迟/混响），不依赖任何外部 API；
  母带 WAV 存档在 `assets/artifacts/audio/`。
- 走 `config/settings.json` → `audio.bgm` 注册，**不进 `assets/manifest.json`**：那份清单只喂 Phaser 的图片加载器
  （`engine/PhaserHost.js` 的兜底分支会把任何未知类型当图片 `load.image`，MP3 会被解码失败）。
- 发布打包靠 `project.json` → `releaseExtraRoots: ["assets/audio/"]`：release 只拷贝 `manifest.json` 里登记过的
  资源 + `releaseExtraRoots` 列出的目录，不登记的话发布版会**丢掉整个 BGM 目录**。
  母带 WAV 在 `assets/artifacts/` 下，不在登记范围内，因此不会进发布包。
- 播放由 `scripts/AudioManager.js` 负责：`fetch` + `decodeAudioData`，首次拉取后缓存，切曲 0.9 秒交叉淡入淡出。
- 切换点：标题 → 战斗 → Boss（`wave_director` 广播 `boss_spawned`）→ 结算 → 回标题。

### 音效（实时合成）

**没有音效文件。** 007 的音效层全部用 Web Audio 实时合成（`scripts/AudioManager.js`，14 个短音），
因此 manifest 里没有任何音效条目，移动端下载体积与 006 相同。音色偏合成器风，等采样素材齐备后可以逐个替换。

> 背景音乐是唯一新增的音频文件：合计约 5.0 MB（4 首 × 112 kbps 立体声）。

## 参考存档

`assets/reference.png` 带图像模型水印，**只作风格参考，不进游戏**（不在 manifest 中）。

## 生成管线

| 脚本 | 作用 |
|---|---|
| `tools/build_art_assets.py` | `player` / `enemy` / `enemy_legacy` / `boss` / `tileset` / `tiles_extract` / `ui` 七个 job |
| `tools/artpipe.py` | 去背景、影子重着色、像素风缩放、连通块切图等底层算子 |
| `tools/make_seamless_ground.py` | 地面无缝化 + 马赛克变体（`--check` 只测量不写盘） |
| `tools/make_ui_icons.py` | 确定性绘制三个**功能图标**（旋转提示 / 旋转按钮 / 全屏按钮）——图像模型画不出能被读懂的界面符号 |
| `tools/make_bgm.py` | 程序化合成 4 首 90 年代电子音 BGM，输出 MP3（`--stems` 同时存母带 WAV） |
| `tools/atlas_bboxes.py` | 从规则 sprite sheet 提取每帧 bbox，直接产出 manifest 的 `sprites` 段 |

源图与提示词在 `assets/artifacts/raw/task005/`，切下来的瓦片块在 `assets/artifacts/work/tiles/`。

## 发布与部署

游戏本体**不需要后端**，发布形态是纯静态站：把 `vibegame release` 生成的 release 分支直接丢给任意静态托管
（Cloudflare Pages / Netlify / GitHub Pages / Nginx）即可，不需要前端构建步骤。

### 发布包的运行时目录

`vibegame release` 默认只拷 `index.html`、`project.json`、`config/`、`scenes/`、`scripts/`、`engine/`，
再加上 manifest 登记的资源。本项目另有两个运行时目录必须显式登记在 `project.json.releaseExtraRoots`：

| 目录 | 为什么必须带上 |
|---|---|
| `entities/` | 13 个 `.node.json` 实体模板，运行时才 `instantiate`；漏了会在战斗开始时炸 |
| `modules/` | 11 个可复用组件（`GameOverlayModule` / `UpgradeChoiceModule` / `MagnetOrbModule` 等），按 `*Module` 命名由 boot 按名加载 |
| `assets/audio/` | 4 首 BGM 的 MP3。**不能**登记进 `assets/manifest.json`——`engine/PhaserHost.js` 会把 manifest 里的未知类型当图片 `load.image`，MP3 解码会失败 |

### 路径约定

- `scripts/` 与 `modules/` 内部一律用相对路径（`../engine/Node.js`、`../modules/UpgradeChoiceModule.js`）。
  绝对路径（`/engine/Node.js`）只在使用方把站点挂在域名根目录时成立；挂到子路径会全部 404 → 白屏。
- `index.html` 在没有被服务器注入 `window.__APP_CONFIG__.appBasePath` 时，从页面 URL 自动推导前缀，
  因此同一份包在域名根目录与子路径下都能跑。服务器若要注入，在 boot 之前写 `window.__APP_CONFIG__` 即可。
- 必须用 HTTP 静态托管，不能用 `file://` 直接打开（ES modules 与 `fetch` JSON 受 CORS 限制）。
- Phaser 3.80.1 走 jsdelivr CDN，运行时需要外网；需要完全离线时把 `phaser.min.js` vendor 到本地再改 `index.html` 的 `<script src>`。
