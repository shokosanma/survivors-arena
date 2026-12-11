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
| `boss_roar` | `assets/sprites/boss_roar.png` | 128×128（2 × 2 × 64×64） | [0.5, 0.5] | 深渊监工 atlas：`roar_0..3`（咆哮 / 举臂 / 冲击波 / 收势） |
| `boss_shatter` | `assets/sprites/boss_shatter.png` | 128×128（2 × 2 × 64×64） | [0.5, 0.5] | 深渊监工 atlas：`shatter_0..3`（阶段转换：裂纹 → 崩壳 → 深渊核心 → 成形） |
| `boss_berserk_overlay` | `assets/sprites/boss_berserk_overlay.png` | 64×64 | [0.5, 0.5] | 狂暴红光层（半透明叠层，从 `phase_1` 剪影派生，可直接盖在任意阶段上） |
| `prop_pillar_broken` | `assets/sprites/prop_pillar_broken.png` | 36×57 | [0.5, 0.5] | 残柱 |
| `prop_rubble_pile` | `assets/sprites/prop_rubble_pile.png` | 58×46 | [0.5, 0.5] | 坍塌塔基 |
| `prop_ruin_wall` | `assets/sprites/prop_ruin_wall.png` | 59×50 | [0.5, 0.5] | 风蚀岩壁 |
| `fx_chain_lightning` | `assets/sprites/fx_chain_lightning.png` | 61×47 | [0.5, 0.5] | 链电连线 |
| `fx_chain_lightning_b` | `assets/sprites/fx_chain_lightning_b.png` | 69×45 | [0.5, 0.5] | 链电连线（第二段） |
| `fx_fire_ring` | `assets/sprites/fx_fire_ring.png` | 56×26 | [0.5, 0.5] | 火环 / 灼热领域 |

### 技能 / 通用特效精灵（替换原 `placeholder_image` 占位）

这 7 个 key **名字保持不变**（代码已按名引用），manifest 条目已从 `placeholder_image` 原地换成 `image` + 真实路径。
pivot 一律按图形自身的旋转 / 接触点定，不套用画布中心：

| manifest key | 文件 | 尺寸 | pivot | 说明 |
|---|---|---|---|---|
| `dust_puff` | `assets/sprites/fx_dust.png` | 16×16 | [0.38, 0.5] | 玩家沙尘尾迹；pivot 落在可见沙团的质量中心（云团本身偏左） |
| `blade_placeholder` | `assets/sprites/fx_blade.png` | 28×28 | [0.42, 0.68] | 回旋刃；pivot 落在钢蓝色刃身（旋转变换中心），金色拖尾在其后方扫过 |
| `rock_placeholder` | `assets/sprites/fx_rock.png` | 16×16 | [0.44, 0.48] | 投石手石弹；pivot 落在石块质量中心 |
| `stinger_placeholder` | `assets/sprites/fx_stinger.png` | 16×16 | [0.34, 0.56] | 追猎蜂；pivot 落在蜂体（腹部与针刺根部），双翼向后上方展开 |
| `scythe_placeholder` | `assets/sprites/fx_scythe.png` | 28×28 | [0.57, 0.58] | 血镰；pivot 落在新月弧的质量中心，即挥砍弧线的旋转中心 |
| `frost_placeholder` | `assets/sprites/fx_frost.png` | 32×32 | [0.5, 0.5] | 冰封新星；冰晶环的圆心（环孔中心），扩散时以此为原点 |
| `sand_arc_placeholder` | `assets/sprites/fx_sand_arc.png` | 32×32 | [0.5, 0.88] | 灼热领域余火 / 沙弧；pivot 落在弧线与地面的接触点，贴地滚动不漂移 |

## 敌人状态标记

三个标记都是**中空环**：中心透明，直接叠在敌人身上不遮挡主体。pivot 均为 [0.5, 0.5]（环心 = 敌人中心）。

| manifest key | 文件 | 尺寸 | pivot | 说明 |
|---|---|---|---|---|
| `mark_burning` | `assets/marks/mark_burning.png` | 20×20 | [0.5, 0.5] | 引燃：橙红火焰 wreath，内圈留空 |
| `mark_frozen` | `assets/marks/mark_frozen.png` | 20×20 | [0.5, 0.5] | 冰封：青白冰晶外壳，环心透明 |
| `mark_slowed` | `assets/marks/mark_slowed.png` | 20×20 | [0.5, 0.5] | 减速：青蓝寒气风环 + 冰晶 |

> 旧的占位精灵（`player_lightpicker.png`、`enemy_beast_*.png`、`enemy_sac_brown.png`、
> `enemy_golem_sand.png`、`enemy_statue_guard.png`）保留在 `assets/sprites/` 里作为回滚存档，
> 其中 5 张被 `tools/build_art_assets.py` 的 `job_enemy_legacy` 复用为旧怪物的归一化来源。
>
> manifest 中已 **不存在** `placeholder_image` 条目（7 个全部换成真实素材）。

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
| `screen_berserk_vignette` | `assets/ui/screen_berserk_vignette.png` | 480×270 | Boss 狂暴时的屏幕边缘红晕（中心透明，四边红色渐晕；铺满 960×540 视口） |

### 技能 / 词条图标（12 枚）

28×28 RGBA，与 `ui_slot_active` / `ui_slot_passive` 同尺寸；主体占 ~22×22，留 3px 边距；pivot 全部 [0.5, 0.5]。

| manifest key | 文件 | 说明 |
|---|---|---|
| `ui_icon_returning_blades` | `assets/ui/icon_returning_blades.png` | 回旋刃：钢蓝刃身 + 暖金刃缘，双刃交叉反向回旋 |
| `ui_icon_chain_lightning` | `assets/ui/icon_chain_lightning.png` | 链式闪电：青白折线电弧 |
| `ui_icon_scorching_field` | `assets/ui/icon_scorching_field.png` | 灼热领域：橙红火焰旋涡 |
| `ui_icon_stinger_swarm` | `assets/ui/icon_stinger_swarm.png` | 追猎蜂群：蜂蜜黄群蜂剪影 |
| `ui_icon_frost_nova` | `assets/ui/icon_frost_nova.png` | 冰封新星：冰蓝晶簇环 |
| `ui_icon_blood_scythe` | `assets/ui/icon_blood_scythe.png` | 血镰：血红镰刃弧 + 骨白柄 |
| `ui_icon_swift_stride` | `assets/ui/icon_swift_stride.png` | 迅捷步伐：骨白疾行靴 + 青色速度线 |
| `ui_icon_bloodline` | `assets/ui/icon_bloodline.png` | 血脉：骨白血滴 |
| `ui_icon_scavenging_intuition` | `assets/ui/icon_scavenging_intuition.png` | 拾荒直觉：骨白三爪钩 + 青蓝宝石 |
| `ui_icon_swift_casting` | `assets/ui/icon_swift_casting.png` | 迅捷施法：骨白符文石板 + 青色符文 |
| `ui_icon_fatal_weakness` | `assets/ui/icon_fatal_weakness.png` | 致命弱点：青色十字准星 |
| `ui_icon_sharpening` | `assets/ui/icon_sharpening.png` | 锐化：骨白磨刀石 + 钢刃 |

> 6 枚主动技能各占一个独立色相（钢蓝金 / 青白 / 橙红 / 蜜黄 / 冰蓝 / 血红）；
> 6 枚被动词条统一骨白主体 + 青蓝描边，靠形状区分，避免与主动技能抢色相。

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
| `tools/gen_gapfill.py` | 缺口补齐的**出图**脚本：一次性排 26 个出图任务（12 图标 / 7 特效 / 3 标记 / Boss 三件 / 屏幕红晕），每件单独生成，提示词落在 `assets/artifacts/raw/gapfill/prompts/` |
| `tools/build_gap_assets.py` | 缺口补齐的**打包**脚本：品红抠图 → 底板剔除 → 像素网格重采样 → 裁切 → 定量 → 定尺落盘（`icons` / `fx` / `marks` / `boss` / `fix4` / `fix2` / `fxfix` 七个 job） |
| `tools/register_gap_assets.py` | 把缺口素材写进 `assets/manifest.json`：7 个占位 key 原地替换，其余追加；atlas 的每帧 bbox 直接从 PNG 量出，杜绝清单与文件脱节 |
| `tools/fix_gap_hues.py` | 色相校正：按 GDD 的色彩语义把火焰推成橙红、群蜂推成蜜黄、沙弧从粉改成橙 |
| `tools/montage_gapfill.py` | 评审拼版：把原图 / 成品按组拼成一张图，便于一次性目检 |

源图与提示词在 `assets/artifacts/raw/task005/`，切下来的瓦片块在 `assets/artifacts/work/tiles/`。
缺口补齐批次的原图在 `assets/artifacts/raw/gapfill/`（提示词在同目录 `prompts/`），中间件在
`assets/artifacts/work/gapfill/`（含 `_review_*.png` 评审拼版）。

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
