# 有点意思 · Kinda Interesting

**值得留意，值得想深。** 一个在你自己 Mac 上运行的阅读与研究工作台。

它不只是阅读器。你订阅博客、newsletter 和播客，它每次更新先替你筛选，再从选中的内容里抽出「有意思的点」：一条能带到这篇之外去想的机制、反直觉条件或思维方式。然后它自己把来自不同来源、不同领域的点归到同一个因果结构下，长成一个个值得想的问题。这些问题连起来，就是「网」。你不用打标签，也不用整理笔记：读得越多，网自己长得越密。

资料都在本机。生成内容用你自己的模型账号：ChatGPT 或 Antigravity 订阅，也可以用 DeepSeek 或 OpenAI 兼容 API。

[English](#english) · [安装指南](INSTALL.md) · MIT License · v0.1 预览版

![「今日」页：左侧精选列表和这次网长了什么，右侧一篇文章的速览、为何推荐和有意思在哪](docs/screenshots/01-today.jpg)

## 它做什么

### 一次「更新今日」里发生了什么

点一次「更新今日」，系统按顺序做五件事，全部自动完成：

1. **拉取新内容。** 文章取全文。播客只取节目简介，不下载音频，也不转录。
2. **初筛。** 把新内容过一遍，分出值得细看的和可以略过的。
3. **选推荐。** 从初筛通过的内容里排出少数精选，文章和播客同台竞争，播客有固定名额，同一个来源不会占满列表。每篇写一段「速览」和「为何推荐」：
   - **能学到什么**：一条能用到这篇之外的机制，不复述速览；
   - **推进或挑战的问题**：如果你在设置里写过关心的问题，会说明它推进或挑战了哪一个。
   
   播客的速览和推荐理由只依据节目简介，界面上会写明。
4. **有意思在哪。** 对每篇精选抽出几个点，分成新机制、思维方式、反直觉条件、点子几类，每个点都附原文出处。另一次独立的模型调用再判一遍，只留下真正有意思的，太行业内、只有结论没有机制的点会被去掉。
5. **挂到网上。** 新点先试着归入网里已有的问题，归不进去的留在「池」里。池里的点越积越多，一旦有至少 3 个点、来自至少 3 个来源、跨至少 2 个领域，讲的是同一个因果结构，系统就会让它们长成一个新问题，并起一个短名。每一条归属都要再经过一次独立核验，不成立的不挂。

「今日」页顶部会写明这次网长了什么：长出几个新问题、几个点挂进已有问题、几个点留在池里。想更新就点，没有次数限制，一般一天一两次就够。

### 读透：拆开论证，再接回网上

速览之后想深读，点「读透」。读透按主线拆开作者的论证，每条主线都能跳回原文对应的位置。它还会回答网里相关的问题，给出可以照着判断的解法，把新的点挂进网。AI 的解读和作者原文分开标注。文章、播客和书的读透做法不同：

- **文章**：直接读全文，每条主线标出依据的段落。
- **播客**：先在你的 Mac 上用 whisper.cpp 把整集转成文字（可选安装，音频不上传），并分出说话人，再在转录稿上读透。每条主线写明是谁说的，可以跳到转录里的对应时间。只有你点了读透才会转录，更新今日从不转录。

![读透一集播客：总论点、按说话人标注的主线与原文位置条](docs/screenshots/03-dutou.jpg)

**转录页**把一集播客铺成一张图：上方是整集时间轴，标出每个点和每条主线落在第几分钟，下面是说话人占比，旁注可以按点、网、主线、解法筛选。读透的解读贴在对应的转录段落旁边。（截图里的转录正文已打码。）

![转录：整集时间轴、说话人占比与旁注](docs/screenshots/02-transcript.jpg)

### 书：先看骨架，再按章读透

导入 EPUB 或 PDF 后，先生成全书骨架：中心论点、核心问题、每章在论证里扮演什么角色、作者回应了哪些反对意见。然后挑一章读透。开读前会写明这一章大约要花多少 Token，读完的章节在章节条上标出来。书的读透和文章一样会回答网里的问题，把点挂进网。更新今日不会处理书。截图里是公版书《The Principles of Scientific Management》。

![书：全书骨架与按章读透](docs/screenshots/06-book.jpg)

### 网：自己长出来的问题

网里的每个问题都由一组具体案例撑起来：它们来自不同文章、播客和书，案例不同，因果结构相同。点开一个问题，可以看到：
- 每个成员在这里是例证、限定条件还是反例；
- 结果不同取决于什么条件；
- 哪些来源已经读透、回答过这个问题。

问题之间的联系画成「桥」。池里还没长成问题的点也能显示在外圈，鼠标移上去会连到它的来源。网一开始是空的，更新几次、读透几篇以后，问题会自己长出来。你需要做的只是读，以及删掉你觉得牵强的连接。

![网：问题、来源与桥](docs/screenshots/04-net.jpg)

### 资料库：所有来源都留得住、找得回

订阅进来的文章、播客和你导入的书都在这里，可以按来源、日期和类型筛选、搜索。每篇都标出它在网里的位置：挂在哪些问题上、只在池里，还是还没进网。不在今天精选里的旧内容，从资料库打开。上面转录和读透两张截图的左栏就是资料库：顶部是发布时间分布和全库在网里的位置，下面是搜索结果。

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

4381 被别的程序占用时，启动会直接提示；换端口用 `PORT=8080 ./start.sh`，再打开 http://127.0.0.1:8080。详细步骤、可选工具和卸载方法见 [安装指南](INSTALL.md)。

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

Subscribe to blogs, newsletters and podcasts. Each **Update** screens the new items, picks a few (articles from full text, podcasts from show notes only), writes a brief and one transferable takeaway for each, and extracts the "interesting points": mechanisms, counter-intuitive conditions and ways of thinking that travel beyond the piece. A separate model call checks every point. The system then files each point under an existing question or keeps it in a pool. When at least three points from three sources and two domains share one causal structure, they grow into a new question by themselves. These questions form the **net**. You never tag anything.

**Read through** goes deeper on demand. For articles it reconstructs the argument from the full text. For podcasts it first transcribes the episode locally with whisper.cpp and attributes each line of argument to a speaker. For books it builds a whole-book skeleton first, then reads one chapter at a time. Every read-through answers related questions in the net and adds its points to it.

- **Local first.** Your library, reading history and API keys stay in `private-data/` on your Mac. The server listens on 127.0.0.1 only. There is no account and no telemetry.
- **Your own model.** It runs on the Codex bundled with the ChatGPT app or on Antigravity, using your own subscription, or on DeepSeek or any OpenAI-compatible API. A first Update on a fresh install with the sample sources used about 60k tokens. A daily token cap (default 150k) stops runs past the limit.
- **Evidence stays separate.** Publisher text, machine transcripts and AI interpretation are labelled differently. Model output is schema-checked, and cited passages must exist in the source.
- **Stack.** Python standard-library HTTP server with 4 dependencies, React 19 + Vite, SQLite with full-text search (plus JSON copies used for recovery), and optional whisper.cpp for podcast transcription.

The UI is Chinese-only for now. Requirements: macOS, Python 3.12+, Node.js 22.13+. Install with `git clone https://github.com/xxx742/kinda-interesting.git && cd kinda-interesting && ./install.sh && ./start.sh`, then open http://127.0.0.1:4381. See [INSTALL.md](INSTALL.md) (Chinese).

v0.1 is an early preview with one maintainer. License: [MIT](LICENSE).
