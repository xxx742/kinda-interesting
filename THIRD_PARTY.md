# 第三方依赖与许可证

项目自有源码采用 [MIT](LICENSE)。下列第三方组件各自保留原许可证及版权。源码包由用户在本机安装依赖并构建前端。

| 用途 | 组件及许可证 |
| --- | --- |
| 浏览器界面 | React 19.3.1、React DOM 19.3.1、scheduler 0.28.0（MIT） |
| 浏览器 PDF 阅读 | PDF.js 6.5.438（Apache-2.0），包括 worker、查看器样式及图标。worker 含 qcms 桥接代码（MIT） |
| Python 必装 | certifi（MPL-2.0）、defusedxml（PSFL）、jsonschema（MIT）、Pillow（MIT-CMU，安装包另含所用组件的许可声明） |
| Python 传递依赖 | attrs、referencing、rpds-py、jsonschema-specifications（MIT） |
| 构建和测试 | Vite、Rollup、esbuild、PostCSS 和 pytest（MIT）。其他锁定的构建依赖及许可证见 [package-lock.json](web/package-lock.json) |

前端的版权声明与原始许可文本见 [随包声明](web/public/licenses/ATTRIBUTIONS.txt)及同目录文件。Vite 会将该目录复制到构建输出的 `licenses/`，分发构建产物时请一并保留。

微信订阅使用用户自行部署的 we-mp-rss，可选抓取工具使用 Requests（Apache-2.0）。本地转录、说话人分离或 PDF 导入可按需另装 whisper.cpp、OpenAI Whisper、MLX Whisper、sherpa-onnx、NumPy、ffmpeg、Poppler 或相关模型文件。各工具、模型和系统组件的许可随用户安装的具体版本提供。Poppler 使用 GPL，ffmpeg 的具体构建可能适用 LGPL 或 GPL。这些外部工具和模型均由用户另行取得。

文档、示例和界面中的 Codex、ChatGPT、Antigravity、Gemini、DeepSeek、Apple Podcasts、小宇宙、微信等名称用于标识用户自行取得的工具、服务或内容来源。各名称及商标归相应权利人所有。项目独立维护，使用相关服务须遵循各提供方条款。
