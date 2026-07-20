#!/bin/bash
# 安装 macOS 后台服务，登录后自动启动、崩溃后自动重启
set -e
LABEL="com.ai-resume.backend"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
BACKEND="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$BACKEND/.venv/bin/python"
LOG="/tmp/resume-backend.log"

mkdir -p "$HOME/Library/LaunchAgents"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>${PYTHON}</string>
    <string>-m</string>
    <string>uvicorn</string>
    <string>main:app</string>
    <string>--host</string>
    <string>127.0.0.1</string>
    <string>--port</string>
    <string>8787</string>
  </array>
  <key>WorkingDirectory</key>
  <string>${BACKEND}</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>${LOG}</string>
  <key>StandardErrorPath</key>
  <string>${LOG}</string>
</dict>
</plist>
EOF

# 先停掉手动启动的进程，避免端口冲突
lsof -ti :8787 | xargs kill -9 2>/dev/null || true
launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
sleep 1

launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl enable "gui/$(id -u)/${LABEL}"
launchctl kickstart -k "gui/$(id -u)/${LABEL}"

sleep 2
if curl -sf http://127.0.0.1:8787/health >/dev/null; then
  echo "OK: 后台服务已安装 (127.0.0.1:8787, 自动保活)"
else
  echo "FAILED: 查看 $LOG"
  tail -15 "$LOG"
  exit 1
fi
