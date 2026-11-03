#!/usr/bin/env bash
# 启动 MiniMax 图像 shim（OpenAI Images 方言 <-> MiniMax 原生方言）。
#
#   ./tools/start_image_shim.sh          # 在 tmux 里常驻
#   ./tools/start_image_shim.sh stop     # 停掉
#
# API key 不写在这里：shim 优先用请求头的 Authorization 透传，
# 所以 .env 里的 IMAGE_API_KEY / OPENGAME_IMAGE_API_KEY 就是唯一的 key 存放处。
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SESSION="${VIBEGAME_TMUX_SESSION:-vibegame-game}"
WINDOW="shim"
TMUX="${TMUX_BIN:-$HOME/.local/bin/tmux}"
HOST="${SHIM_HOST:-127.0.0.1}"
PORT="${SHIM_PORT:-8791}"

if ! command -v "$TMUX" >/dev/null 2>&1; then
  TMUX="tmux"
fi

case "${1:-start}" in
  stop)
    "$TMUX" kill-window -t "$SESSION:$WINDOW" 2>/dev/null || echo "no $SESSION:$WINDOW window"
    ;;
  start)
    "$TMUX" kill-window -t "$SESSION:$WINDOW" 2>/dev/null || true
    # session 不存在就先建一个，免得 new-window 失败
    "$TMUX" has-session -t "$SESSION" 2>/dev/null || "$TMUX" new-session -d -s "$SESSION"
    "$TMUX" new-window -t "$SESSION" -n "$WINDOW" \
      "cd '$PROJECT_DIR' && exec python3 tools/minimax_image_shim.py"
    sleep 2
    curl -s --noproxy '*' "http://$HOST:$PORT/health" && echo
    ;;
  *)
    echo "usage: $0 [start|stop]" >&2
    exit 1
    ;;
esac
