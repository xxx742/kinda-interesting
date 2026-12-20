#!/bin/sh
set -eu

cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
  echo "未找到 .venv/bin/python，请先运行 ./install.sh"
  exit 1
fi

if [ ! -f "web/dist/index.html" ]; then
  echo "未找到前端构建产物 web/dist/index.html，请先运行 ./install.sh"
  exit 1
fi

export PYTHONDONTWRITEBYTECODE=1
export PERSONAL_INSIGHT_MAIN=1
export PERSONAL_INSIGHT_DEEP_V2=1
export PERSONAL_INSIGHT_FOCUS_BRIEF=1
export PERSONAL_INSIGHT_YOUDIANYISI=1
export PERSONAL_INSIGHT_PICK_QUICK=1
export PERSONAL_INSIGHT_SCREEN_PARALLEL="${PERSONAL_INSIGHT_SCREEN_PARALLEL:-3}"

exec .venv/bin/python app/server.py --port "${PORT:-4381}"
