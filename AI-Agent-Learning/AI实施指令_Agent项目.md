# AI 实施指令：独立项目「Agent项目」— 本地知识库 RAG 问答

> 本文件交给 AI 编程助手执行。开始前请完整阅读，再检查环境，最后按第 12 节顺序实施。
>
> 重要：核心代码全部写在 `D:\AI\AI-Agent-Learning\Agent项目\` 下，与父项目隔离。
> 允许共用：Python 虚拟环境、`.env` 配置、模型调用层（`llm_client`）。
> 不允许共用：父项目的 RAG 脚本、订单代码、索引文件。
> 实现方式、参数、流程必须与用户 Day 20 - Day 29 学过的内容一致，见第 2 节。

---

## 1. 项目概况

### 1.1 背景

用户正在从零学习搭建 AI Agent，已经完成 Lv.1（调通大模型）和 Lv.2（RAG 原理）的学习，做过一套实验脚本。现在需要 AI 独立完成一个可运行、可验收的工程版本，作为对照学习材料。

### 1.2 项目定位

一个本地知识库问答系统：

- 输入：中文 `.txt` / `.md` 文档；
- 能力：切块、建立本地索引、按问题检索 top-3、调用大模型生成带来源的回答；
- 原则：知识库没有依据时必须拒答，禁止编造；
- 技术路线：jieba 分词 + TF-IDF 稀疏向量 + 余弦相似度（原因见 2.2）。

### 1.3 与父项目的关系

| 共用 | 不共用 |
|---|---|
| Python 环境 `D:\AI\AI-Agent-Learning\.venv` | 父项目的 RAG 脚本（`Lesson/Day24` - `Day29`） |
| `.env` 中的 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL` | 父项目的 `ecommerce_agent/knowledge_base.json` |
| 模型调用层（可复制 `llm_client.py`，见 3.2） | 父项目的订单代码 `order_tools.py`、`main.py` |
| 语料来源（只读复制 `学习备忘录/2.txt`） | 父项目的目录结构 |

### 1.4 成功标准

- 在 `Agent项目/` 内完整跑通"建索引 -> 检索 -> 带来源回答 -> 拒答"；
- 核心 RAG 代码全部位于新目录，父项目文件零修改；
- 9 条验收用例全部通过；
- README 中有"学习对照表"，能看出每部分对应哪一课；
- 换机器后，装依赖、配 `.env`、按 README 三条命令即可运行。

---

## 2. 教学一致性要求（硬性）

这一节是本次任务的核心约束。实现必须复现用户学过的思路，**不得替换成其他方案**。

### 2.1 对照表

| 学习进度 | 学过的内容 | 本项目必须落地为 |
|---|---|---|
| Day 20-21 | HTTP 请求、`.env`、请求头、状态码 | `config.py` 读配置；`llm_client` 用 `requests.post`，60 秒超时 |
| Day 22 | 第一次调用大模型 | `llm_client.call_llm` 可独立跑通 |
| Day 23 | 封装 `call_llm`、多轮 messages、失败处理 | 签名 `call_llm(messages, temperature=0.7, max_tokens=500)`；成功返回 `str`，失败返回 `None`；401/429/>=500 分支；捕获超时、断连、结构异常 |
| Day 24 | RAG 四步、system/user 分工、f-string 拼 prompt | `answer` 中 system 放规则、user 放资料和问题 |
| Day 25 | chunk 切分，300 字 + 50 重叠 | `build_index` 默认 `chunk_size=300`、`overlap=50` |
| Day 26 | embedding 概念、向量化 | 服务商无 embedding 接口，改用 jieba + TF-IDF 稀疏向量；README 必须写明这个替代及局限 |
| Day 27 | 向量存储、JSON 结构、稀疏向量 | 索引文件字段为 `dim`、`idf`、`chunks[].vector` |
| Day 28 | 余弦相似度、停用词、词表外词、top-3 | `search` 的预处理和打分规则完全按 5.2 执行 |
| Day 29 | 完整链路、阈值拒答、来源标注、temperature | `answer` 先判阈值再调模型；`temperature=0.2`；答案带 `[来源: 资料N]` |

### 2.2 为什么不用 embedding

该服务商只提供聊天接口，`/embeddings` 返回 404（已实测）。因此必须使用本地可计算的 TF-IDF 方案。README 中要用一段话说明：

- 这是"字面检索"，不是"语义检索"；
- 它能匹配关键词，但不懂"保存"和"存"是近义词；
- 若将来有 embedding 接口，只替换 `search` 内部实现，对外签名不变。

### 2.3 固定参数（不得改动）

| 参数 | 值 |
|---|---|
| `chunk_size` | 300 |
| `overlap` | 50 |
| `k` | 3 |
| `min_score` | 0.05 |
| `temperature` | 0.2 |
| `max_tokens` | 500 |
| 请求超时 | 60 秒 |
| 停用词 | `什么 怎么 为什么 如何 哪些 哪里 多少 时候 可以 需要 一下` |

如果 AI 认为某个参数需要调整，**先说明理由并征得用户同意**，不得擅自更改。

### 2.4 过程要求

实施顺序必须与学习顺序一致：先调通模型 -> 再建索引 -> 再做检索 -> 最后做问答和 CLI。每个阶段先自测再进入下一阶段。

最终回复中必须按 Day 逐条说明：

```text
Day 23 -> llm_client.py：call_llm 签名与失败分支
Day 25 -> rag.py build_index：300/50 切块
Day 27 -> index/knowledge_base.json：dim/idf/chunks
Day 28 -> rag.py search：停用词、跳过词表外词、余弦排序
Day 29 -> rag.py answer：阈值、prompt、来源、temperature=0.2
```

不得引入教学之外的框架或算法（LangChain、LlamaIndex、BM25、向量数据库、embedding 模型），也不得改动检索原理。

---

## 3. 目录结构与环境

### 3.1 目录结构

```text
D:\AI\AI-Agent-Learning\Agent项目\
├── README.md                  # 安装、配置、运行、验收、学习对照表
├── requirements.txt           # requests、python-dotenv、jieba
├── .gitignore                 # 忽略 .env、__pycache__、index/*.json
├── config.py                  # 读取父目录 .env，校验三项配置
├── llm_client.py              # 模型调用层（复制父项目并修正 .env 路径）
├── rag.py                     # 建索引、检索、问答
├── cli.py                     # 命令行入口
├── data\
│   └── docs\
│       └── notes_day23.txt    # 学习备忘录\2.txt 的原样复制
├── index\                     # build 后生成 knowledge_base.json
└── tests\
    └── acceptance.py          # 验收脚本，输出 PASS/FAIL
```

### 3.2 模型调用层怎么共用

二选一，默认方案 A：

**方案 A（推荐）**：把 `ecommerce_agent/llm_client.py` 复制到 `Agent项目/llm_client.py`，只改一处：

```python
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)
```

函数签名、状态码分支、异常处理保持原样，不得删减。这样既共用 API 配置，又不依赖父目录的相对位置。

**方案 B**：通过 `sys.path` 引入父项目模块。必须在 README 说明"本项目依赖父目录结构"，并确保运行时工作目录为项目根目录。

无论哪种方案，都不得修改父项目的 `llm_client.py`。

### 3.3 运行环境

| 项 | 值 |
|---|---|
| 操作系统 | Windows 10/11，PowerShell 5 |
| Python | `D:\AI\AI-Agent-Learning\.venv\Scripts\python.exe`（3.15.x） |
| 已安装依赖 | `requests`、`python-dotenv`、`jieba` |
| 配置文件 | `D:\AI\AI-Agent-Learning\.env`（只读） |

要求：

- 所有路径用 `pathlib.Path` 基于 `__file__` 计算，不依赖工作目录；
- 所有文本读写显式 `encoding="utf-8"`；
- 不得硬编码 API Key、Base URL、模型名；
- 不得在日志、异常、README 中打印密钥。

---

## 4. 数据与索引

### 4.1 语料

- 来源：`D:\AI\AI-Agent-Learning\学习备忘录\2.txt`；
- 复制为：`Agent项目\data\docs\notes_day23.txt`；
- 只读使用，不得修改；
- 本期只索引这一份，不纳入 `1.txt`。

### 4.2 索引格式

路径：`Agent项目\index\knowledge_base.json`

```json
{
  "version": 1,
  "dim": 553,
  "chunk_size": 300,
  "overlap": 50,
  "idf": { "模型": 1.821, "幻觉": 3.5257 },
  "chunks": [
    {
      "id": 0,
      "source": "notes_day23.txt",
      "text": "块的原始文本……",
      "vector": { "模型": 3.642, "幻觉": 3.5257 }
    }
  ]
}
```

规则：

- `idf` 必须保存并在查询时复用，不得重算；
- `chunks[].text` 必须保留原文；
- `chunks[].vector` 只存非零项；
- 构建完成后不得存在空向量块。

### 4.3 构建与检索规则

构建：

- 固定长度切块，300/50；
- `jieba.lcut`，转小写，丢弃长度小于 2 的词；
- `idf = log((N + 1) / (df + 1)) + 1`，保留 4 位小数；
- 块向量 = 词频 × IDF。

查询预处理：

1. 去空白，空串返回空结果；
2. `jieba.lcut`，转小写；
3. 丢弃长度小于 2 的词；
4. 过滤 2.3 的停用词；
5. 词表外词跳过，不赋默认权重。

打分：

```text
cos(a, b) = (a·b) / (|a| * |b|)
```

只遍历公共词；任一向量长度为 0 返回 `0.0`。

---

## 5. 功能需求

### F1 `rag.build_index(docs_dir, out_path, chunk_size=300, overlap=50)`

- 读取 `.txt`、`.md`，按文件名排序；
- 独立切块，`id` 从 0 递增；
- 写 JSON（`ensure_ascii=False`、`indent=2`）；
- 返回 `{"files", "chunks", "dim", "bytes", "empty_ids"}`；
- 目录不存在、为空、无可用文件时抛中文异常。

### F2 `rag.search(question, k=3)`

返回 `[{"id", "text", "score"}, ...]`，按分数降序；`k <= 0` 抛 `ValueError`；空问题或全停用词返回 `[]`；索引懒加载并缓存。

### F3 `rag.answer(question, k=3, min_score=0.05)`

1. 检索 top-k；
2. 无结果或最高分低于阈值：**不调用模型**，直接拒答；
3. 拼 prompt，调用 `call_llm(messages, temperature=0.2)`；
4. 返回 `None` 或空串：返回"模型调用失败"；
5. 答案含"资料里没有相关内容"：`refused=True`，删除末尾来源标注；
6. 返回 `{"answer", "refused", "top_score", "sources"}`。

system prompt：

```text
你是学习助手。只能依据【资料】回答，禁止使用资料以外的知识。
如果资料不足以回答，只回答：资料里没有相关内容，不要标注来源。
只标注真正支撑答案的资料编号，不要罗列全部资料。
```

user prompt：

```text
【资料】
[资料1] <第 1 块原文>
[资料2] <第 2 块原文>
[资料3] <第 3 块原文>

【问题】<用户问题>
```

### F4 `cli.py`

```powershell
# 复制语料
& 'D:\AI\AI-Agent-Learning\.venv\Scripts\python.exe' 'D:\AI\AI-Agent-Learning\Agent项目\cli.py' prepare

# 建索引
& 'D:\AI\AI-Agent-Learning\.venv\Scripts\python.exe' 'D:\AI\AI-Agent-Learning\Agent项目\cli.py' build

# 提问
& 'D:\AI\AI-Agent-Learning\.venv\Scripts\python.exe' 'D:\AI\AI-Agent-Learning\Agent项目\cli.py' ask "429 是什么错误"
```

- `prepare`：复制 `学习备忘录/2.txt`，已存在不覆盖；
- `build`：`--docs`、`--out`、`--chunk-size`、`--overlap`；
- `ask`：`--k`、`--min-score`、`--debug`；
- `--debug` 必须打印：分词、查询向量、top-k 的 id 和分数、是否触发阈值、是否调用模型、模型耗时；
- 正常输出：

```text
回答：429 是限流错误。[来源: 资料1]
来源：
  [资料1] 块#9 分数=0.1256
```

- 拒答只打印回答，不打印来源。

### F5 缓存与错误提示

索引首次使用时加载并缓存；`reload_index()` 可刷新；文件缺失或 JSON 损坏时提示"请先运行 build"，不抛原始异常栈。

### F6 工具接口

```python
def search_knowledge(question: str) -> str
```

不抛异常，返回答案 + 来源编号，供未来 Agent 调用。

---

## 6. 非功能要求

- 单次检索（24 块）小于 100ms，不含模型调用；
- import 阶段不发网络请求；
- 公开函数有类型注解和中文 docstring；
- 代码不得包含演示用的 `print` 噪音，除 CLI 输出和 `--debug`；
- 关键分支（拒答、模型失败、空问题）必须有明确返回值，不得静默。

---

## 7. 验收标准

| 编号 | 操作 | 预期 |
|---|---|---|
| A1 | `prepare` + `build` | `files=1`、`chunks=24`、`dim` 在 500-650 之间、`empty_ids=[]` |
| A2 | 问 "429 是什么错误" | 答案含"限流"，`refused=False`，有来源，`top_score > 0.05` |
| A3 | 问 "messages 为什么是列表" | 答案含"没有记忆"或"重发"；来源中含"messages 是列表"的块 |
| A4 | 问 "退款多久到账" | `refused=True` 或答案含"资料里没有相关内容"，不得编造时效 |
| A5 | 问 "今天食堂吃什么" | `refused=True`，`top_score < 0.05`，`--debug` 显示未调用模型 |
| A6 | 问空字符串 | 不崩溃，提示问题不能为空 |
| A7 | 临时改名父目录 `.env` 后运行 | 中文配置缺失提示，不发起网络请求 |
| A8 | `ask --debug "429 是什么错误"` | 输出分词、向量、top-3、阈值判断、模型耗时；`k=3`、`min_score=0.05` |
| A9 | 检查 README | 含 Day 20-29 学习对照表、固定参数表、TF-IDF 替代说明 |

补充断言：

- 来源 `id` 与索引块编号一致；
- 拒答答案中无 `[来源:`；
- 同一问题连续检索两次，top-k 顺序一致；
- 父项目 `Lesson/`、`ecommerce_agent/`、`学习备忘录/`、`.env` 的文件修改时间为运行前，证明未被改动（或由用户用 Git 状态确认）。

---

## 8. 禁止事项

- 不得修改父项目文件（`Lesson/`、`ecommerce_agent/`、`学习备忘录/`、`.env`）；
- 不得引入 LangChain、LlamaIndex、BM25、向量数据库、embedding 模型、torch；
- 不得把整篇文档塞进 prompt；
- 不得硬编码密钥或模型名；
- 不得把空字符串响应当作成功答案；
- 不得擅自更改 2.3 的固定参数；
- 不得用"AI 认为更好"的方案替换学过的 TF-IDF + 余弦链路。

---

## 9. 交付物

1. 完整可运行的 `Agent项目/`（按 3.1 结构）；
2. `index/knowledge_base.json`；
3. `tests/acceptance.py`：覆盖 A1-A8，输出每条 PASS/FAIL 和汇总；
4. `README.md`：安装、`.env` 说明、三条运行命令、验收命令、学习对照表、固定参数表、TF-IDF 局限；
5. 最终回复：真实命令、真实输出、A1-A8 结果、与 Day 20-29 的对应说明、未通过项原因。

---

## 10. 实施步骤

1. 检查 `.venv`、依赖、父目录 `.env`（只检查键是否存在，不打印值）。
2. 创建 3.1 的目录和空文件。
3. 复用 `llm_client.py`（方案 A：复制并修正 `.env` 路径），用一条最小 messages 测试连通性。
4. 实现 `config.py`，验证配置读取。
5. 实现 `prepare`，复制语料。
6. 实现 `build_index`，运行并核对 `chunks=24`、`empty_ids=[]`、`dim` 在 500-650。
7. 实现 `search`，先不调模型，用 "429 是什么错误" 验证正确块在 top-3。
8. 实现 `answer`、阈值拒答、来源标注、空回答处理。
9. 实现 `cli.py`，跑通三条命令。
10. 编写 `tests/acceptance.py`，执行 A1-A8，修复失败项。
11. 写 `README.md`，包含学习对照表和固定参数表。
12. 按 README 从零走一遍，确认可复现。

---

## 11. 已知坑（真实调试结论，直接规避）

1. **工作目录**：不要依赖 `load_dotenv()` 默认行为，用父目录 `.env` 的绝对路径。
2. **jieba 首次加载**：`Building prefix dict ...` 是正常日志。
3. **停用词**：不过滤会让"今天食堂吃什么"拿到约 0.09 的假命中。
4. **词表外词**：跳过；赋 1.0 会拉长查询向量，稀释所有分数（0.2673 被压到 0.2185）。
5. **块大小**：600 字块精度明显低于 300 字块，保持 300/50。
6. **硬切块**：可能切断英文单词（`messages` 变 `ages`），属已知缺陷，不要改切分逻辑。
7. **阈值**：正确命中可能只有 0.12，噪声可能 0.15；0.05 只做粗筛，不要设 0.5。
8. **过度引用**：不明确约束时模型会罗列全部资料、拒答也标来源；按 F3 写 prompt 并做代码兜底。
9. **空回答**：推理模型 `max_tokens` 太小时返回空串且 `finish_reason="length"`，必须判失败。
10. **PowerShell**：每个路径一对单引号；中文目录名用 `pathlib.Path` 处理。
11. **父项目 import**：方案 B 引入父模块时，工作目录必须正确，否则 `.env` 读不到。

---

## 12. 直接复制给 AI 的第一条消息

```text
你在 Windows + PowerShell 5 上工作。

任务：在 D:\AI\AI-Agent-Learning\Agent项目\ 下从零实现一个本地知识库 RAG 问答项目。
请先完整阅读 D:\AI\AI-Agent-Learning\AI实施指令_Agent项目.md，严格按目录结构、接口契约、固定参数和验收标准执行。

已经明确的要求：
1. 核心 RAG 代码全部写在 Agent项目\ 内；父项目的 Lesson\、ecommerce_agent\、学习备忘录\、.env 不得修改。
2. 允许共用：D:\AI\AI-Agent-Learning\.venv、父目录 .env 里的三项模型配置、llm_client 调用层（推荐复制后修正 .env 路径）。
3. 实现必须与用户 Day 20-29 学过的内容一致：requests + call_llm 封装、300/50 切块、jieba + TF-IDF 稀疏向量、余弦相似度、top-3、阈值 0.05 拒答、temperature 0.2、带来源回答。
4. 禁止引入 LangChain、向量数据库、embedding 模型、torch，禁止换用其他检索算法。
5. 不得硬编码或打印密钥。

执行顺序：检查环境 -> 建目录 -> 复用 llm_client 并测通 -> build_index -> search -> answer -> cli -> tests\acceptance.py -> README。
每完成一步先自测；最后执行 A1-A8，把真实命令、真实输出、PASS/FAIL 汇总贴出来，并按 Day 23/25/27/28/29 说明对应实现。

遇到不确定的地方先读指令确认，不要猜，不要擅自改参数。
```
