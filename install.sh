#!/bin/sh
set -eu

cd "$(dirname "$0")"

if [ "${1:-}" = "--check" ]; then
  exec ./doctor.sh
fi

LOG=private-data/logs/install.log
if ! (mkdir -p "$(dirname "$LOG")" && : > "$LOG"); then
  echo "无法创建安装日志，请检查此目录的写入权限。" >&2
  exit 1
fi

install_step() {
  printf '%s\n' "$1"
  shift
  if ! "$@" >> "$LOG" 2>&1; then
    tail -n 30 "$LOG" >&2
    printf '安装失败。完整日志：%s\n' "$LOG" >&2
    exit 1
  fi
}

prepare_python() {
  for candidate in python3.13 python3.12 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then
      if [ ! -x .venv/bin/python ]; then
        "$candidate" -m venv .venv || return 1
      fi
      return 0
    fi
  done
  echo "未找到 Python 3.12 或更高版本。可通过 Homebrew 安装：brew install python@3.13"
  return 1
}

install_web_dependencies() {
  if ! command -v node >/dev/null 2>&1 ||
     ! node -e 'const [major, minor] = process.versions.node.split(".").map(Number); process.exit(major > 22 || (major === 22 && minor >= 13) ? 0 : 1)'; then
    echo "需要 Node.js 22.13 或更高版本。可通过 Homebrew 安装：brew install node"
    return 1
  fi
  if [ -f web/package-lock.json ]; then
    npm ci --prefix web
  else
    npm install --prefix web
  fi
}

prepare_data() {
  mkdir -p \
    private-data/workspace/events \
    private-data/imports/podcast \
    private-data/imports/wechat \
    private-data/imports/books \
    private-data/insight-results \
    private-data/local-auth || return 1
  chmod 700 private-data/local-auth
}

export PIP_DISABLE_PIP_VERSION_CHECK=1
install_step "正在准备 Python 环境…" prepare_python
install_step "正在安装 Python 依赖…" .venv/bin/python -m pip install -r requirements.txt
install_step "正在安装前端依赖…" install_web_dependencies
install_step "正在构建前端…" npm run build --prefix web
install_step "正在准备本机数据目录…" prepare_data
echo "安装完成。运行 ./start.sh 即可启动。"
