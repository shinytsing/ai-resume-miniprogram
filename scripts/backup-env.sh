#!/usr/bin/env bash
# 将当前 backend/.env 备份到仓库外（防丢失、防外泄）
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="${ROOT}/backend/.env"
DEST_DIR="${HOME}/.config/ai-resume-miniprogram"
DEST="${DEST_DIR}/.env"

if [[ ! -f "$SRC" ]]; then
  echo "未找到: $SRC"
  exit 1
fi

mkdir -p "$DEST_DIR"
cp "$SRC" "$DEST"
chmod 600 "$DEST"
echo "已备份到: $DEST"
