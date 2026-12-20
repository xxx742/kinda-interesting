# 有点意思 · 安装与使用指南（Mac）

本应用在 Mac 本机运行。资料和 API Key 保存在本机。更新订阅会访问来源站点，使用模型生成时会将所需材料发送至所选供应商。

## 1. 系统要求

- **macOS**（Apple Silicon 或 Intel Mac）
- **Python 3.12 或更高版本**（推荐 3.13）
- **Node.js 22.13 或更高版本（推荐 24 LTS）**

如果电脑上还没有安装 Python 或 Node.js，可以用 [Homebrew](https://brew.sh) 一键安装：

```sh
brew install python@3.13 node
```

## 2. 三条命令启动

打开终端，下载代码后依次运行：

```sh
git clone https://github.com/xxx742/kinda-interesting.git
cd kinda-interesting
./install.sh   # 创建虚拟环境、安装依赖、构建前端并初始化空数据目录
./doctor.sh    # 检查环境与可选工具（只读，不修改任何文件）
./start.sh     # 启动本地服务（默认端口 4381；被占用时会提示，可用 PORT=8080 ./start.sh 换端口）
```

启动后在浏览器打开 **http://127.0.0.1:4381**，第一次会出现四步向导：

1. **订阅来源**：已预选三档中文播客（只取节目简介，不自动下载音频）和两个英文示例文章源（Noahpinion、Not Boring），都可以取消。也可以添加自己的来源：按名字搜播客、粘贴博客或网站的 RSS/Atom 链接（文章来源每次最多导入最近 14 天内的 10 篇），或导入其他播客 App 导出的 OPML。公众号没有官方 RSS，可以用第三方工具生成 RSS 地址后粘贴进来。
2. **模型**：本机已登录的 ChatGPT App（Codex）或 Antigravity 会被自动检测，用你自己的订阅额度；也可以填 DeepSeek API Key 或 OpenAI 兼容 API。可以跳过，但没有模型就不会生成速览和精选，只能看来源列表和原文。
3. **关注**：写 1–3 个你最近想弄清楚的问题，再用一句话说说你关注什么，用于挑选精选。写了问题，「为何推荐」里会多一栏「推进或挑战的问题」。可以跳过，以后在「设置 → 关注」里补。
4. **开始**：回到「今日」，点右上角「更新今日」。第一次更新要几分钟，用向导里的示例来源大约 6 万 Token（来源越多用得越多）。之后想更新就点，没有次数限制；每日 Token 上限默认 15 万，可在「设置 → 模型 → Key 与用量」里改。

向导里的选择以后都可以在「设置」里改。

## 3. 可选工具（按需安装）

基础安装即可阅读、筛选与分析文章、播客文字简介和 EPUB 书籍。公众号用第三方工具生成的 RSS 地址即可订阅，不需要额外部署。如需要以下能力，可再安装对应工具：

| 工具 | 增加的能力 | 安装参考 |
|---|---|---|
| `whisper.cpp` + `ffmpeg` | 播客音频本地转录为文字（需要时可手动转录） | 将 `whisper-cli` 和 `ffmpeg` 加入 PATH，并把指定模型放入 `podcast-processing/.tools/models/ggml-large-v3-turbo-q5_0.bin` |
| `Poppler`（含 `pdftotext` 等） | 导入 PDF 书籍（提取目录、文字与原页图像） | `brew install poppler` |

若节目或来源有固定简称，可以在启动时设置 `PERSONAL_INSIGHT_SOURCE_SHORT_NAMES`（JSON 对象，键为来源名或节目名，值为简称）。

## 4. 数据保存在哪里

所有订阅、阅读记录、导入的书籍/播客和本地保存的 API Key 都存放在项目目录下的 **`private-data/`** 文件夹中：
- `private-data/local-auth/`：本地 API Key（权限为仅当前用户可读）
- `private-data/workspace/`：设置、事件记录与收藏状态
- `private-data/imports/`：导入的播客、文章与书籍

## 5. 如何更新

在项目目录运行：

```sh
git pull
./install.sh
```

`install.sh` 可重复执行，不会覆盖你已有的 `private-data/` 数据。

## 6. 如何卸载

- **仅清理运行环境（保留个人数据）**：删除项目目录下的 `.venv/`、`web/node_modules/` 和 `web/dist/`。
- **彻底删除**：如需保留个人记录，请先备份 `private-data/`，然后直接删除整个项目文件夹即可。
