#!/bin/sh
set -eu

cd "$(dirname "$0")"

echo "=== 有点意思 · 环境检查（只读）==="

# 1. Python
if [ -x ".venv/bin/python" ]; then
  PY_VER="$(.venv/bin/python --version 2>&1)"
  if .venv/bin/python -c "import certifi, defusedxml, jsonschema, PIL" >/dev/null 2>&1; then
    echo "✓ Python 环境：$PY_VER（.venv 与核心依赖已就绪）"
  else
    echo "– Python 环境：$PY_VER（.venv 存在，但缺少部分核心依赖，请运行 ./install.sh）"
  fi
else
  FOUND_PY=""
  for cand in python3.13 python3.12 python3; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >/dev/null 2>&1; then
      FOUND_PY="$("$cand" --version 2>&1)"
      break
    fi
  done
  if [ -n "$FOUND_PY" ]; then
    echo "– Python 环境：系统已有 $FOUND_PY，但尚未创建 .venv（请运行 ./install.sh）"
  else
    echo "– Python 环境：未找到 Python >= 3.12（请安装 python@3.13 后运行 ./install.sh）"
  fi
fi

# 2. Node 与前端构建产物
if command -v node >/dev/null 2>&1; then
  node_supported() {
    node -e 'const [major, minor] = process.versions.node.split(".").map(Number); process.exit(major > 22 || (major === 22 && minor >= 13) ? 0 : 1)'
  }
  if node_supported; then
    echo "✓ Node.js：$(node -v)"
  else
    echo "– Node.js：$(node -v)（版本低于 22.13，请升级）"
  fi
else
  echo "– Node.js：未安装（需要 Node >= 22.13）"
fi

if [ -f "web/dist/index.html" ]; then
  echo "✓ 前端构建产物：web/dist/index.html 已存在"
else
  echo "– 前端构建产物：尚未构建（请运行 ./install.sh）"
fi

# 3. 数据目录
if [ -d "private-data/workspace" ] && [ -d "private-data/local-auth" ]; then
  echo "✓ 数据目录：private-data/ 骨架已就绪"
elif [ -d "private-data" ]; then
  echo "– 数据目录：private-data/ 存在，但缺少 workspace 或 local-auth 子目录（可运行 ./install.sh 补全）"
else
  echo "– 数据目录：尚未初始化 private-data/（请运行 ./install.sh）"
fi

# 4. 模型可用性（不调用任何模型）
echo ""
echo "--- 模型可用性（不调用模型）---"
ANY_MODEL=0
if [ -n "${DEEPSEEK_API_KEY:-}" ] || [ -s "private-data/local-auth/deepseek.key" ]; then
  echo "✓ DeepSeek API：已检测到 Key"
  ANY_MODEL=1
else
  echo "– DeepSeek API：未配置 Key（可在「设置 → 模型 → Key 与用量」填写）"
fi

if [ -s "private-data/local-auth/api-model.key" ]; then
  echo "✓ API 模型（OpenAI 兼容）：已检测到 Key"
  ANY_MODEL=1
else
  echo "– API 模型（OpenAI 兼容）：未配置（可选）"
fi

if command -v codex >/dev/null 2>&1; then
  echo "✓ Codex CLI：已安装（本机订阅，可选）"
  ANY_MODEL=1
else
  echo "– Codex CLI：未安装（本机订阅，可选）"
fi

if command -v agy >/dev/null 2>&1 || [ -x "${HOME}/.local/bin/agy" ]; then
  echo "✓ Antigravity CLI：已安装（本机订阅，可选）"
  ANY_MODEL=1
else
  echo "– Antigravity CLI：未安装（本机订阅，可选）"
fi

if [ "$ANY_MODEL" -eq 0 ]; then
  echo "  提示：当前尚无可用模型；启动后请前往「设置 → 模型 → Key 与用量」配置 API Key。"
fi

# 5. 可选工具
echo ""
echo "--- 可选工具 ---"
# Local transcription uses whisper.cpp's whisper-cli and one model file (app/podcast_jobs.py); other whisper builds are not used.
if command -v whisper-cli >/dev/null 2>&1 || [ -x app/podcast-processing/.tools/build/whisper/bin/whisper-cli ]; then
  echo "✓ 转录工具 whisper.cpp（whisper-cli）：已安装"
else
  echo "– 转录工具 whisper.cpp（whisper-cli）：未安装（仅播客本地转录需要）"
fi
if [ -f app/podcast-processing/.tools/models/ggml-large-v3-turbo-q5_0.bin ]; then
  echo "✓ 转录模型文件：已放好"
else
  echo "– 转录模型文件：未放置（仅播客本地转录需要，见 INSTALL.md「可选工具」）"
fi

if command -v ffmpeg >/dev/null 2>&1; then
  echo "✓ ffmpeg：已安装"
else
  echo "– ffmpeg：未安装（仅播客本地转录/音频处理需要）"
fi

if command -v pdftotext >/dev/null 2>&1; then
  echo "✓ PDF 工具 (pdftotext / Poppler)：已安装"
else
  echo "– PDF 工具 (pdftotext / Poppler)：未安装（仅导入 PDF 书籍需要，可用 brew install poppler 安装）"
fi

if command -v we-mp-rss >/dev/null 2>&1 || [ -n "${WECHATRSS_TOKEN:-}" ] || [ -s "private-data/wechat/rss-credential.json" ]; then
  echo "✓ 公众号工具 (we-mp-rss)：已检测到"
else
  echo "– 公众号工具 (we-mp-rss)：未检测到（仅订阅微信公众号需要）"
fi
