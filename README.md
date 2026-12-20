# 有点意思 · Kinda Interesting

**值得留意，值得想深。** 一个在你自己 Mac 上运行的阅读与研究工作台。

订阅博客、newsletter 和播客。点「更新今日」，它从新内容里挑出值得读的几篇，告诉你每篇讲了什么、能学到什么。想深读时，「读透」把 AI 对论证的拆解和原文证据并排放。读得越多，不同来源的观点会围绕问题连成一张「网」。

资料都在本机。生成内容用你自己的模型账号：ChatGPT 或 Antigravity 订阅，也可以用 DeepSeek 或 OpenAI 兼容 API。

[English](#english) · [安装指南](INSTALL.md) · MIT License · v0.1 预览版

![「今日」页：左侧精选列表，右侧打开一篇文章的 AI 速览、要点位置和为何推荐](docs/screenshots/01-today.jpg)

## 它做什么

**今日：只看值得看的几篇。** 每次更新会先筛一遍订阅的新内容，再挑出少数精选，每篇写一段速览。想更新就点，没有次数限制，一般一天点一两次就够。

**为何推荐：先知道值不值得读。** 每篇精选会写一句「能学到什么」，说的是能用到这篇之外的一条机制，不重复速览。你在设置里写过自己关心的问题的话，还会写明它推进或挑战了哪个问题。

**转录：一集播客的全貌一眼看清。** 播客在你点「读透」时才在本机转录（whisper.cpp，可选安装）。转录页上方是整集时间轴，标出每个点和每条主线落在第几分钟，下面是说话人占比和旁注筛选；读透的解读贴在对应的转录段落旁边。（截图里的转录正文已打码。）

![转录：整集时间轴、说话人占比与旁注](docs/screenshots/02-transcript.jpg)

**读透：论证和证据放在一起。** 对一篇文章、一集播客（需要转录）或一本书，按主线拆开论证，每一条都能跳回原文对应的段落。AI 的解读和作者原文分开标注。

![读透一集播客](docs/screenshots/03-dutou.jpg)

**书：先看结构，再决定读哪一章。** 导入 EPUB 或 PDF 后，可以先生成全书骨架：中心论点、核心问题、每章在论证里的角色。读透按章进行，每章开读前会写明大约要花多少 Token，读完的章节会在章节条上标出来。截图里是公版书《The Principles of Scientific Management》。

![书：全书骨架与按章读透](docs/screenshots/06-book.jpg)

**网：来源之间连成问题。** 读透和精选里的要点会挂到跨来源的问题上。同一个问题下，可以看到不同来源怎样互相补充，或者给出不同的解释。网一开始是空的，要读上一段时间才会长出来。

![网：问题、来源与桥](docs/screenshots/04-net.jpg)

**资料库：所有来源都留得住、找得回。** 订阅进来的文章、播客和你导入的书都在这里，可以按来源、日期和类型筛选，也能看出每篇在网里的位置：挂在问题上、只在池里，还是还没进网。

![资料库：来源筛选与每篇在网里的位置](docs/screenshots/05-library.jpg)

## 它不做什么

- 它不是聊天机器人，也不是全文订阅聚合器：它替你筛选，不追求让你读得更多。
- 它不做事实核查。AI 的解读、机器转录和作者原文证据地位不同，界面上分开标注。哪个判断成立，由你来决定。
- 它没有云端账号，不上传你的阅读记录，也不收集使用数据。

## 快速开始

需要 macOS、Python 3.12+ 和 Node.js 22.13+。

```sh
git clone https://github.com/xxx742/kinda-interesting.git
cd kinda-interesting
./install.sh   # 建虚拟环境、装依赖、构建前端、初始化空数据目录
./doctor.sh    # 只读检查环境与可选工具
./start.sh     # 启动，默认 http://127.0.0.1:4381
```

第一次打开会出现四步向导：

1. **订阅来源**：已预选三档中文播客和两个英文示例文章源（Noahpinion、Not Boring），都可以取消。也可以按名字搜播客、粘贴博客或网站的 RSS/Atom 链接，或者导入其他播客 App 导出的 OPML。公众号没有官方 RSS，可以用第三方工具生成 RSS 地址后粘贴进来。
2. **模型**：本机已登录的 ChatGPT App（Codex）或 Antigravity 会被自动检测到。也可以填 DeepSeek 或 OpenAI 兼容 API。可以跳过，但没有模型就不会生成速览和精选。
3. **关注**：写 1–3 个你最近想弄清楚的问题，再用一句话说说你关注什么。可以跳过。
4. **开始**：回到「今日」，点右上角「更新今日」。

换端口用 `PORT=8080 ./start.sh`。详细步骤、可选工具和卸载方法见 [安装指南](INSTALL.md)。

## 费用与隐私

**Token 用量（实测）：**

| 情形 | 一次「更新今日」 |
|---|---|
| 刚装好，用向导里的示例来源（播客 + 文章） | 约 6 万（2026-12-19，Gemini 4） |
| 刚装好，只订示例播客 | 约 2–4 万（2026-12-18，Luna 6 / Gemini 4） |
| 订了几十个来源的日常使用 | 约 9–12 万（2026-12-17） |

- 读透一篇另算，按篇幅不同。打开已经生成的内容不会重新调用模型。
- 每日 Token 上限默认 15 万，可以在「设置 → 模型 → Key 与用量」里改。
- Codex 和 Antigravity 用你自己的订阅额度。DeepSeek 和兼容 API 按服务商定价计费。

**数据去向：**

- 订阅、导入、阅读记录和 API Key 只存在本机的 `private-data/` 文件夹里。服务只监听 127.0.0.1。
- 更新订阅时会访问来源站点。按名字搜播客、取节目封面时会访问 Apple Podcasts 目录。
- 生成速览、精选或读透时，应用会把这一步需要的来源文字和上下文发送给你选择的模型供应商。如果所选模型支持图片，相关图片也可能一起发送。

## 技术架构

| 部分 | 实现 |
|---|---|
| 后端 | Python 3.12+ 标准库 HTTP 服务（`ThreadingHTTPServer`），第三方依赖只有 4 个（certifi、defusedxml、jsonschema、Pillow） |
| 前端 | React 19 + Vite 7，PDF.js 显示 PDF 原页 |
| 存储 | SQLite（`private-data/insight.db`，带全文检索）：资料库、搜索、阅读、网和收藏都从这里读。每次写入同时留一份 JSON 文件作备份，数据库缺失或损坏时自动退回 JSON 并重建。导入的原文按修订版本保存，不覆盖 |
| 模型通道 | 本机 CLI（ChatGPT App 自带的 Codex、Antigravity）或 HTTP API（DeepSeek、OpenAI 兼容）。每次调用先按估算预留额度，再记入本地用量账本，超过每日上限就停止 |
| 输出校验 | 模型输出都要符合 JSON Schema。引用的段落编号必须真实存在，不合格的结果直接丢弃，不会显示出来 |
| 可选工具 | whisper.cpp + ffmpeg 做播客本地转录，Poppler 做 PDF 导入 |

测试：`pytest tests` 加 `node --test web/test_*.mjs`。

## 已知限制（v0.1）

- 只在 Mac 桌面浏览器上验收过，界面只有中文。
- 「网」一开始是空的：要更新几次、读透几篇之后，才会出现跨来源的问题。
- 只订播客时，只能依据节目简介写速览、挑精选。读透一集需要本机转录工具。
- AI 写的速览、读透可能说过头，下判断前请看原文。没读到全文的推荐，界面会注明。
- 项目处于早期，只有一名维护者维护；欢迎提 issue，但不保证及时回复。

## 为什么做它

信息不缺，缺的是注意力。普通阅读器让人读得更多，摘要工具让人读得更快，但读完之后留下的东西很少。「有点意思」想换一种做法：只把注意力花在值得的几篇上，把真正读懂的东西连起来，下次遇到相关问题时还能用上。

---

## English

**Kinda Interesting** (有点意思) is a self-hosted reading and research desk for macOS.

Subscribe to blogs, newsletters and podcasts. Press **Update** and it picks the few new pieces worth your time. For each pick it writes a short brief and one transferable takeaway. For a deeper read, **Read through** lays the AI's reconstruction of the argument next to the source passages. Over time, points from different sources attach to shared questions in a **net**, so you can see where sources agree, extend each other, or disagree.

- **Local first.** Your library, reading history and API keys stay in `private-data/` on your Mac. The server listens on 127.0.0.1 only. There is no account and no telemetry.
- **Your own model.** It runs on the Codex bundled with the ChatGPT app or on Antigravity, using your own subscription, or on DeepSeek or any OpenAI-compatible API. A first Update on a fresh install with the sample sources used about 60k tokens. A daily token cap (default 150k) stops runs past the limit.
- **Evidence stays separate.** Publisher text, machine transcripts and AI interpretation are labelled differently. Model output is schema-checked, and cited passages must exist in the source.
- **Stack.** Python standard-library HTTP server with 4 dependencies, React 19 + Vite, SQLite with full-text search (plus JSON copies used for recovery), and optional whisper.cpp for podcast transcription.

The UI is Chinese-only for now. Requirements: macOS, Python 3.12+, Node.js 22.13+. Install with `git clone https://github.com/xxx742/kinda-interesting.git && cd kinda-interesting && ./install.sh && ./start.sh`, then open http://127.0.0.1:4381. See [INSTALL.md](INSTALL.md) (Chinese).

v0.1 is an early preview with one maintainer. License: [MIT](LICENSE).
