#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"

PORT="${GUI_PORT:-8777}"
VENV_PY=.venv/bin/python

if [ ! -x "$VENV_PY" ]; then
  echo "错误: 未找到 $VENV_PY,请在仓库根目录运行" >&2
  exit 1
fi

if lsof -i ":$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "错误: 端口 $PORT 已被占用,换一个: GUI_PORT=8778 sh gui.sh" >&2
  exit 1
fi

"$VENV_PY" -m uvicorn server:app --host 127.0.0.1 --port "$PORT" --app-dir gui &
UVICORN_PID=$!
trap 'kill $UVICORN_PID 2>/dev/null' EXIT
sleep 1.5
open "http://localhost:$PORT" 2>/dev/null || true
echo "GUI 运行中: http://localhost:$PORT (Ctrl+C 停止)"
wait $UVICORN_PID
