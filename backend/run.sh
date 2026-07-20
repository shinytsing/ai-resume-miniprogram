#!/bin/bash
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

echo "Starting API server at http://127.0.0.1:8787"
python main.py
