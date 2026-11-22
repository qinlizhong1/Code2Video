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

# 清理卡在 shutdown 的僵尸 uvicorn:不再监听但拖着浏览器连接,
# 会占满 Chrome 对 localhost 的 6 条并发连接槽,新页面白页转圈打不开
for pid in $(pgrep -f "uvicorn server:app" 2>/dev/null); do
  if ! lsof -p "$pid" 2>/dev/null | grep -q "LISTEN"; then
    kill -9 "$pid" 2>/dev/null && echo "已清理僵尸服务进程: $pid"
  fi
done

"$VENV_PY" -m uvicorn server:app --host 127.0.0.1 --port "$PORT" --app-dir gui &
UVICORN_PID=$!
trap 'kill $UVICORN_PID 2>/dev/null' EXIT
sleep 1.5
open "http://localhost:$PORT" 2>/dev/null || true
echo "GUI 运行中: http://localhost:$PORT (Ctrl+C 停止)"
wait $UVICORN_PID
