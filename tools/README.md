# tools

## `minimax_image_shim.py` — MiniMax 图像 API 兼容层

把 **MiniMax 原生图像 API** 翻译成 **OpenAI Images API 方言**，让 VibeGame 的
`Openai` provider 和 OpenGame 的 `openai-compat` provider 都能直接用 MiniMax 出图。

### 为什么需要 shim

两边说的不是同一种方言，而 MiniMax 没有 OpenAI 形状的 `/images/generations`
（`api.minimaxi.com` / `api.minimax.io` / `api.minimax.cn` 三个域名实测均 404）。

| | OpenAI Images（调用方） | MiniMax 原生（上游） |
|---|---|---|
| 端点 | `POST {base}/images/generations` | `POST {base}/v1/image_generation` |
| 请求 | `{model, prompt, n, size, quality}` | `{model, prompt, aspect_ratio \| width/height, n, response_format, subject_reference}` |
| 响应 | `{data: [{url \| b64_json}]}` | `{data: {image_urls: [...]}, base_resp: {status_code, status_msg}}` |

### 端点

| 端点 | 说明 |
|---|---|
| `POST /v1/images/generations` | 文生图。OpenAI 请求体，转成 MiniMax 调用 |
| `POST /v1/images/edits` | 图生图（multipart）。参考图转成 MiniMax 的 `subject_reference` |
| `GET /health` | 健康检查 |

### 关键映射

- **模型名**：调用方传的 `gpt-image-*` 只是通行证，真正调的是 `image-01`
  （用 `MINIMAX_IMAGE_MODEL` 覆盖；传 `image-01` / `image-01-live` 则原样透传）。
- **尺寸**：`1024x1024` 之类转成 MiniMax 的 `width`/`height`（必须 512–2048 且是 8 的倍数，
  越界就等比缩放）。MiniMax 侧 `aspect_ratio` 优先级高于 `width/height`，所以两者只发其一。
- **i2i 参考图**：MiniMax 的 `subject_reference[].image_file` **只认 data URL**
  （`data:image/png;base64,...`），塞裸 base64 会返回 `status_code 1033 system error`。
- **输出格式**：MiniMax 出的是 JPEG，shim 会下载后转成真正的 PNG 再以 `b64_json` 返回，
  避免出现「`.png` 后缀 + JPEG 内容」的脏文件（`SHIM_RETURN=url` 可关闭）。
- **代理**：默认绕开 `HTTP_PROXY`/`HTTPS_PROXY`。本机代理会打断到
  `api.minimaxi.com` 的 TLS 握手（`SSL UNEXPECTED_EOF_WHILE_READING`），直连是通的。
  需要走代理时设 `SHIM_TRUST_ENV_PROXY=1`。
- **API key**：shim 优先用请求头 `Authorization: Bearer <key>` 透传，
  没有才用自己进程的 `MINIMAX_API_KEY`。所以 key 只存在 `.env` 里一处。

### 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `MINIMAX_API_KEY` | 空 | MiniMax API key（可选，优先用请求头透传） |
| `MINIMAX_BASE_URL` | `https://api.minimaxi.com` | 上游地址 |
| `MINIMAX_IMAGE_MODEL` | `image-01` | 上游模型名 |
| `SHIM_HOST` | `127.0.0.1` | 监听地址 |
| `SHIM_PORT` | `8791` | 监听端口 |
| `SHIM_RETURN` | `png` | `png` 转真 PNG；`url` 直接回 URL |
| `SHIM_TRUST_ENV_PROXY` | 空 | 设为 `1` 才走系统代理 |

### 用法

```sh
./tools/start_image_shim.sh          # 在 tmux session vibegame-game 里常驻
./tools/start_image_shim.sh stop     # 停掉

python3 tools/minimax_image_shim.py --selftest   # 自检：真出一张图
```

### 配置

游戏项目 `.env`（已被 `.gitignore` 忽略）：

```ini
IMAGE_PROVIDER=Openai
IMAGE_BASE_URL=http://127.0.0.1:8791/v1
IMAGE_API_KEY=<minimax key>
IMAGE_MODEL=gpt-image-2
```

OpenGame `.env`：

```ini
OPENGAME_IMAGE_PROVIDER=openai-compat
OPENGAME_IMAGE_API_KEY=<minimax key>
OPENGAME_IMAGE_BASE_URL=http://127.0.0.1:8791/v1
OPENGAME_IMAGE_MODEL=gpt-image-2
```

### 选 `gpt-image-2` 而不是 `gpt-image-1` 的原因

VibeGame 的 artist 规范里，`gpt-image-1/1.5` 是原生透明背景，`gpt-image-2` 则走
「生成 → `rmbg --agent` 抠图」。MiniMax 出的图没有 alpha 通道，所以 `gpt-image-2`
才是对得上的路径，artist agent 会自动补上 `vibegame art rmbg --agent` 那一步。

### 已知限制

- MiniMax 的 `image-01` 最大边长 2048，`gpt-image-2` 标称的 `2560x1440` / `3840x2160`
  会被 shim 等比缩到 2048 以内。
- MiniMax 没有 OpenAI 的 `quality` 参数，`--quality` 会被 shim 忽略。
- 每次出图约 15–20 秒；`rmbg --agent` 另需 3–5 分钟（VLM 迭代收敛）。

## `archive_agent_transcripts.py` — 子 agent 对话记录归档

把**当前项目**下超过 N 天的子 agent 对话记录从活跃位置搬进归档区。
归档不删文件，只移动，并留 manifest，随时可整批还原。

### 覆盖范围

| 来源 | 路径 |
|---|---|
| Claude 主 transcript | `~/.claude/projects/<项目 slug>/<session>.jsonl` |
| Claude 子 agent transcript | `~/.claude/projects/<项目 slug>/<session>/subagents/*.jsonl` |
| Claude session 摘要 | `~/.claude/projects/<项目 slug>/<session>/session-memory/*.md` |
| Codex rollout | `~/.codex/sessions/**/rollout-*.jsonl`（`cwd` == 项目根才算） |

判定粒度是**单个文件**：mtime 超过阈值就搬走，同一会话里新旧的记录会分开存放。
`~/.claude/projects/<slug>/memory/` 是笔记不是对话，不动。

### 归档位置

```
.vibegame/logs/archive/agent-transcripts/<YYYY-MM>/
  home/shoko/.claude/projects/<slug>/...
  home/shoko/.codex/sessions/2026/11/03/...
  manifest.jsonl      # 一行一条：原路径 / 归档路径 / 大小 / mtime
  README.md
```

路径**镜像源绝对路径**。这不是洁癖：Dashboard 用 `'.codex/sessions/' in path`
判断一个文件是不是 Codex rollout，归档路径里丢掉这一段，Codex 的历史会被
按 Claude 格式解析，聊天记录渲染成空。

### 安全约束

- **正在被进程写入的文件不搬**（扫 `/proc/*/fd`）。
- **仍挂在团队里的 session 留软链接**：原路径依然可读，
  `claude --resume <id>`、`vibegame lead log`、Dashboard 都不受影响；
  运行中的 agent 继续写同一个 inode，归档目录跟着长。
- 归档后同步 `dashboard.db` 的 `transcript_path`，历史会话仍能读。
  少数 session 的主 transcript 早年就被 Claude Code 删掉了，这类改指归档的
  `session-memory/summary.md`。

### 用法

```sh
python3 tools/archive_agent_transcripts.py --days 3 --dry-run   # 先看清单
python3 tools/archive_agent_transcripts.py --days 3             # 执行
python3 tools/archive_agent_transcripts.py \
    --restore .vibegame/logs/archive/agent-transcripts/2026-12/manifest.jsonl
```

`--restore` 会把文件搬回原路径、删掉软链接，并把 Dashboard 的路径一起还原。
