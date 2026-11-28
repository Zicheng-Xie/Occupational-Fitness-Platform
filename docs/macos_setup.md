# macOS / Apple Silicon 环境配置与使用说明

本项目在 Mac 上使用原生 ARM64 Python 3.12，安装位置为 `.runtime/python/`，
项目解释器为 `.venv/bin/python`。开发工具、模型缓存和独立实验环境均放在
`.runtime/` 目录中，系统自带的 Python 保持不变。

## 启动项目

在项目根目录执行以下命令。需要同时运行多个服务时，请分别打开终端：

```bash
bash scripts/start_workspace.sh
bash scripts/start_retrieval_review.sh
bash scripts/start_neo4j.sh
```

- 主程序：<http://127.0.0.1:8000>
- 检索评审页面：<http://127.0.0.1:8781/refinement/index.html>
- 已保存的十路检索结果查看页：<http://127.0.0.1:8781/ten-methods/index.html>
- Neo4j 网页：<http://127.0.0.1:17474>；Bolt 连接地址：`127.0.0.1:17687`

本机历史研究工作流使用 `llama3:8b` 和 `nomic-embed-text:latest`。
2026-11-29 合并到 GitHub main 的临床工作流保留协作者的 `qwen3:14b` 默认配置，
它与研究评审页面选择的模型相互独立；运行 main 的在线主程序前，请根据
`configs/workflow.yaml` 安装相应模型，并保持 Ollama 应用运行。实验评审及图检索、树索引模块还会使用
`qwen3.5:4b-q4_K_M`。Ollama 服务及模型权重需要单独安装，安装 Python 的
`ollama` 包不会自动下载这些模型。

如果暂时不使用模型服务，可以启动基于确定性规则的离线模式：

```bash
bash scripts/start_workspace.sh --offline
```

可以通过 `--config FILE` 指定其他工作流配置，通过 `--port PORT` 指定 HTTP 端口。
新产生的检索评审记录保存在 `.runtime/review-macos`，已有实验目录保持原样。

VS Code 已配置使用 `.venv/bin/python`。如果仍保留旧的解释器选择，请执行
**Python: Select Interpreter（选择解释器）**，选择本项目的这一解释器路径。
通过 **Terminal: Run Task（运行任务）**，可以启动主程序、离线主程序、
检索评审页面和 Neo4j，也可以运行 Python 回归测试和 JavaScript 测试。
“运行和调试”面板还提供在线 API、离线 API 和检索评审的调试配置。
如果对应端口已有服务运行，请先停止该服务，再启动新的调试实例。

## 重新安装依赖或继续下载

```bash
bash scripts/bootstrap_macos.sh --experiments --models
```

安装脚本会在项目目录内安装 uv、Python 和主程序所需的 Python 依赖。
加上 `--experiments` 后，还会分别创建 LightRAG、Microsoft GraphRAG、
Docling / PageIndex / Neo4j SDK 和 FlagEmbedding 的独立环境，并下载
BGE、Docling 模型及 tokenizer 缓存。`--models` 用于下载两个默认 Ollama 模型。

Mac 上实际安装的依赖版本记录在 `requirements/macos/*.lock.txt` 中。
`.in` 文件指定框架版本，锁定文件记录本次 Mac 环境实际安装的具体依赖版本；
原 Windows 环境清单单独保留。
本次迁移安装的 Java 25 和 Neo4j 也位于项目目录内。
Neo4j 的下载来源和校验值记录在 `.runtime/neo4j/install.json`，
Java 的官方校验信息保存在 `.runtime/downloads/zulu-package.json`。
数据库连接凭据仅保存在 `.runtime/neo4j/credential.json`，文件权限设为仅当前用户可访问。

也可以单独继续下载某一类实验模型或缓存：

```bash
.venv/bin/python scripts/download_native_models.py --only bge
.venv/bin/python scripts/download_native_models.py --only docling
.venv/bin/python scripts/download_native_models.py --only tokenizers
```

## 在 Mac 上开始新的实验

历史实验固定了原 Windows 环境的依赖版本、Ollama 版本、模型权重指纹、
源码文件和输出标识。已保存的报告仍可查看，但直接使用当前 Mac 环境续跑时，
一致性检查会拒绝版本或指纹不匹配的请求。
请保留原有固定版本和指纹，并将新实验记录写入独立目录。

例如，可以创建一份新的本机配置，并指定新的输出目录：

```bash
.venv/bin/python scripts/prepare_local_experiment.py \
  configs/experiments/external_graph_retrieval_v3.yaml \
  configs/experiments/external_graph_retrieval_macos_new.yaml \
  --output outputs/experiments/external_graph_retrieval_macos_new
```

该工具会绑定本机实际的 Ollama 版本和模型指纹，同时保留病例输入、提示词和
证据数量及长度限制；如果目标配置文件或输出目录已经存在，会拒绝覆盖。
已固定的上游准备材料和索引仍需通过各自的一致性检查。该工具只生成新配置，
不会重新执行这些阶段，也不会把历史上构建失败的索引标为成功。

实验进程启动器现已按系统选择解释器：macOS 使用 `bin/python`，
Windows 使用 `Scripts/python.exe`。新建的 Mac FlagEmbedding 任务会记录
实际使用的 MPS / CPU 设备和原生 PyTorch 版本，Windows 的 CUDA 安装包与
`cuda:0` 配置不能直接用于这台 Mac。
本机安装的是 Neo4j 2026.10.1；原先固定使用 2026.10.0 的任务，需要创建记录
当前服务端版本的新任务配置，可参考 `.runtime/neo4j/input-macos.json`。

## 验证与迁移记录

```bash
make test
bash scripts/test_web.sh
```

迁移验证记录保存在 `.runtime/` 中，包括 Python 测试 XML、框架导入检查、
合成样例的真实 API 输出、Chroma 检索、BGE 原生评分、PageIndex 索引与导航、
Docling 解析及 Neo4j 检查。这些记录用于验证环境和执行链路，未重新运行完整科研基准。

项目原有的 Llama 固定抽取样例、显式布尔类型的结构化生成，以及默认 API 的完整
流程均已通过。另一个简化的探索性抽取提示曾返回字符串而非布尔值，该次失败记录
保存在 `.runtime/llama-smoke.json`。本次迁移没有评估模型面对任意提示词时的准确率。

封存评审清单最初对 `data/knowledge/processed/source_catalogue.json` 的
CRLF 换行字节计算了哈希，而迁移后该文件被转换成了 LF。
在确认恢复为 CRLF 后的 SHA-256 与原封存值完全一致后，才恢复了该文件的原始字节；
证据文本、规则和封存清单均未修改。以后迁移电脑时，请保留已验证的知识目录文件；
如果主动重建知识库，仍需执行原有的证据审核流程。

本次修改的原有文件，其迁移前副本保存在 `.runtime/migration-backup/20261104/`。
当前下载的项目没有 `.git` 目录，这些副本属于本地文件备份，不是 Git 提交。


## 最新研究统计与只读查看（2026-11-29）

最新七组模型实验的已保存结果快照日期为 2026-11-26。Qwen3.5 9B Q4 的
Top10 筛选后研判已完成 280/280 项；Qwen3.5 9B Q8 的 Top10 任务按要求保留暂停，
尚无有效研判结果。模型权重不随 GitHub 工程上传，需要自行用 Ollama 下载。
安装脚本的 `--models` 仅下载历史两个基础模型，不会下载全部研究模型。

只查看统计和依据时，推荐使用只读服务，避免恢复模型任务：

```bash
.venv/bin/python -m tools.serve_retrieval_judgments --output .runtime/review-macos --read-only
```

打开 <http://127.0.0.1:8781/refinement/judgment_statistics_280/index.html#seven-overview>。
下载工程后，统计 HTML 可直接离线打开；动态 PDF 高亮仍需本地 Python 服务。
新电脑可按 [实验说明](local_model_experiments.md#audit-records-and-reproduction)
恢复公开的 Top5 原始研判记录。该压缩包不包含模型权重、数据库凭据或其他运行缓存。
统计中的参考答案是工程参考标签，尚未完成独立临床审核。
