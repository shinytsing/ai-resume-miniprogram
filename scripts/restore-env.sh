#!/usr/bin/env bash
# 从本机安全备份恢复 backend/.env（密钥不进 git）
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP="${HOME}/.config/ai-resume-miniprogram/.env"
TARGET="${ROOT}/backend/.env"

if [[ ! -f "$BACKUP" ]]; then
  echo "未找到备份: $BACKUP"
  echo "请先: cp backend/.env.example backend/.env 并填入密钥"
  exit 1
fi

cp "$BACKUP" "$TARGET"
chmod 600 "$TARGET"
echo "已恢复: $TARGET"
echo "提示: DeepSeek / 微信密钥仅存于本机，请勿提交 git"
