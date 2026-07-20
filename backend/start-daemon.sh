#!/bin/bash
# 后台常驻启动（无热重载，适合给小程序联调）
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt

if [ ! -f ".env" ]; then
  echo "请先复制 .env.example 为 .env 并填入 DEEPSEEK_API_KEY"
  cp -n .env.example .env
  exit 1
fi

LOG="/tmp/resume-backend.log"
PIDFILE="/tmp/resume-backend.pid"
PORT="${PORT:-8787}"

# 停掉旧进程
if [ -f "$PIDFILE" ]; then
  old_pid=$(cat "$PIDFILE")
  kill "$old_pid" 2>/dev/null || true
fi
lsof -ti :"$PORT" | xargs kill -9 2>/dev/null || true
sleep 1

echo "Starting daemon on http://127.0.0.1:$PORT (log: $LOG)"
nohup python -m uvicorn main:app --host 127.0.0.1 --port "$PORT" >> "$LOG" 2>&1 &
echo $! > "$PIDFILE"
sleep 2

if curl -sf "http://127.0.0.1:$PORT/health" >/dev/null; then
  echo "OK: backend running (pid $(cat "$PIDFILE"))"
else
  echo "FAILED: check $LOG"
  tail -20 "$LOG"
  exit 1
fi
