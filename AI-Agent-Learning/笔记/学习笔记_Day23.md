# AI Agent 学习笔记（Day 1-23）

> 面试回顾专用。按"能讲清楚"的标准组织：概念 → 代码 → 踩坑 → 架构。

---

## 一、项目全貌

### 三个目标项目

| 项目 | 技术核心 | 状态 |
|------|----------|------|
| 个人知识库问答 | RAG + 向量检索 | Day 25 起 |
| 电商售后 Agent | Function Calling + 多工具 + SQLite | Day 32 起 |
| 第三个智能体 | 待定（Day 43 讨论） | — |

### 当前进度

- **Day 1-18**：Python 工程化（模块化、输入校验、路径管理、虚拟环境）
- **Day 19-23**：HTTP/API + 大模型调用 + 密钥管理 + 函数封装 + 多轮对话

### 项目目录结构

```
AI-Agent-Learning/
├── .env                        ← 密钥（.gitignore 排除，绝不提交）
│   LLM_API_KEY=sk-...
│   LLM_BASE_URL=https://api.deepseek.com
│   LLM_MODEL=deepseek-chat
├── .gitignore
│   .env
│   .venv/
│   __pycache__/
├── ecommerce_agent/            ← 电商 Agent 核心模块
│   ├── __init__.py             ← 空文件，让目录被识别为"包"
│   ├── llm_client.py           ← call_llm() 封装 + 配置自检
│   ├── order_tools.py          ← search_order() + load_orders()
│   └── orders.json             ← 订单数据（3 笔样例）
├── Lesson/                     ← 每日练习代码
│   ├── Day19.py                ← GET 请求 + 状态码
│   ├── Day20.py                ← POST + json= vs data=
│   ├── Day21.py                ← .env + os.getenv()
│   ├── Day22.py                ← 第一次调大模型
│   └── Day23(duolunduihua).py  ← 多轮对话 + sys.path 修正
└── .venv/                      ← 虚拟环境（项目内隔离）
```

---

## 二、HTTP 核心（面试必讲）

### 请求 vs 响应（完整链路 8 步）

```
① 程序准备三样东西：url + headers + payload
         ↓
② requests.post() 打包，通过网络发给服务器
         ↓
③ 服务器收请求：验身份 → 按 Content-Type 解析 → 调模型
         ↓
④ 服务器组装回信：状态码 + 响应头 + 响应体  ← ★ 响应体在此创建
         ↓
⑤ 回信通过网络传回，requests 包装成 Response 对象
         ↓
⑥ 读 response.status_code，判成功/失败
         ↓
⑦ 调 response.json()，把文本转字典  ← ★ 响应体在此被解析
         ↓
⑧ data["choices"][0]["message"]["content"]  ← ★ 响应体在此被使用
```

### 接口地址（url）

| 部分 | 示例 | 谁规定的 |
|------|------|---------|
| 协议 | `https://` | HTTP 协议（通用） |
| 服务器 | `api.deepseek.com` | 服务商 |
| 功能路径 | `/chat/completions` | 服务商接口规范 |

- 请求大模型的标准格式：`{BASE_URL}/chat/completions`
- **BASE_URL 末尾不能加斜杠**，否则拼出 `//chat/completions`

### 请求头（headers）

| 头名 | 值 | 为什么必须有 |
|------|----|-------------|
| `Authorization` | `Bearer sk-xxx` | 服务器验身份、查余额 |
| `Content-Type` | `application/json` | 告诉服务器"按 JSON 拆请求体" |

**`json=payload` 参数会自动设置 Content-Type**，手写一遍是为了看清它的存在。

### 请求体（payload）—— 大模型的三条核心

```python
{
    "model": "deepseek-chat",
    "messages": [ ... ],           # 列表套字典，对话历史
    "temperature": 0.7              # 可选，0=稳，2=发散
}
```

**messages 是列表的原因**：大模型**没有记忆**。每次请求都是失忆状态，必须把完整历史重发过去。列表才能装多条、按顺序、随时 append。

**role 三种值**：

| role | 含义 | 作用 |
|------|------|------|
| `system` | 系统设定 | 给模型定身份（"你是电商客服"） |
| `user` | 用户 | 你的问题 |
| `assistant` | 模型 | 它之前的回答 |

### 状态码（先看这个数字）

| 码 | 含义 | 归属 |
|----|------|------|
| 200 | 成功 | — |
| 400 | 请求格式错 | 你这边 |
| 401 | 密钥无效 | 你这边（检查 .env） |
| 402 | 余额不足 | 去充值 |
| 429 | 请求太频繁 | 等几秒 |
| 500/503 | 服务器挂了 | 不是你的问题 |

### 异常 vs 状态码（核心区分）

```
异常 = 信没送到（网络层失败）
  ├── Timeout
  ├── ConnectionError / DNS 失败
  ├── InvalidSchema / 证书错误
  └── RequestException（所有请求类异常的基类）

状态码 = 信送到了，但对方拒绝了（业务层）
  └── 401 / 429 / 500 等
```

**处理方式**：

```python
try:
    response = requests.post(url, ...)
    
    # 状态码分支（先看状态码，再解析响应体）
    if response.status_code == 200:
        data = response.json()          # 只有 200 才安全解析
        answer = data["choices"][0]["message"]["content"]
    elif response.status_code == 401:
        print("密钥无效：", response.text[:300])
        return None
    else:
        print("请求失败：", response.status_code)
        return None

except requests.exceptions.Timeout:    # 子类在前
    print("超时")
    return None
except requests.exceptions.ConnectionError:
    print("断网")
    return None
except requests.exceptions.RequestException as e:  # 父类在后
    print("请求异常：", e)
    return None
except (KeyError, IndexError) as e:
    print("响应结构异常：", e)           # 服务器返回 200 但结构不对
    return None
```

**关键规则**：
1. **异常子类在前、父类在后**——父类会把所有异常都接住
2. **状态码前置判断**——非 200 时响应体不是合法 JSON，直接 .json() 会抛 JSONDecodeError，而它不属于 RequestException，接不住
3. **except 打印异常详情**——不要只说"网络错误"，要打具体的 `e`

### json= vs data=（为什么一定要用 json=）

| 写法 | Content-Type | 请求体 |
|------|-------------|--------|
| `json=dict` | `application/json` | `{"key":"value"}` |
| `data=dict` | `application/x-www-form-urlencoded` | `key=value&key=value` |

大模型 API 只接受 JSON 格式。用 `data=` 会导致：
- 服务器按表单格式解析，读不到 messages 字段
- 返回 400 "could not parse the JSON body"

**一句话**：发 JSON 就用 `json=`，三个字母决定成败。

### response.text vs response.json()

```python
response.text    # 原始字符串（'{"choices":[...'）—— 能切片、能打印，但不能用 ["键"] 取值
response.json()  # 解析成 Python 字典（{'choices': [...]}）—— 能层层挖数据，等价于 json.loads(response.text)
```

**为什么必须用 .json()**：网络传的是纯文本，字典是 Python 特有的数据结构，`.json()` 是那道转换门。

### 响应体四层取值

```python
data["choices"][0]["message"]["content"]
# ① 取候选回答列表
# ② 取第一个候选（为什么是列表？允许一次生成多个）
# ③ 取消息字典
# ④ 取正文文本
```

用方括号 `["键"]` 而不是 `.get()` —— 因为 200 时这些字段一定存在，契约明确。

---

## 三、大模型客户端封装（call_llm）

### 完整代码结构

```python
import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("LLM_API_KEY")
BASE_URL = os.getenv("LLM_BASE_URL")
MODEL = os.getenv("LLM_MODEL")

# ★ fail fast：配置缺失立刻报错
if not API_KEY or not BASE_URL or not MODEL:
    raise RuntimeError(
        "配置缺失：请检查 .env，必须包含 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL 三项"
    )


def call_llm(messages, temperature=0.7, max_tokens=500):
    """
    调用大模型。
    参数 messages: 对话历史列表，每条 {"role": ..., "content": ...}
    返回: 成功返回回答字符串，失败返回 None
    """
    url = f"{BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=60)

        if response.status_code == 200:
            data = response.json()
            return data["choices"][0]["message"]["content"]
        else:
            print("API 失败：", response.status_code, response.text[:300])
            return None

    except requests.exceptions.Timeout:
        print("超时")
        return None
    except requests.exceptions.ConnectionError:
        print("断网")
        return None
    except requests.exceptions.RequestException as e:
        print("请求异常：", e)
        return None
    except (KeyError, IndexError) as e:
        print("响应结构异常：", e)
        return None
```

### 函数设计三要素

| 要素 | 决定 | 原因 |
|------|------|------|
| 参数 | `messages` 列表（必填）+ temperature/max_tokens（可选） | 用 messages 而非 question 是为了支持多轮对话历史 |
| 返回值 | 成功返回字符串，失败返回 None | 全项目统一风格（search_order 找不到也返回 None） |
| 失败处理 | 打印原因 + 返回 None，不抛异常 | 不让调用方崩，调用方只需 `if result is None:` |

### 模块级配置 vs 函数内配置

```python
# 函数外：模块被 import 时执行一次
API_KEY = os.getenv("LLM_API_KEY")
# 函数内：每次调用都重新读（重复浪费）
```

### 多轮对话实现

```python
messages.append({"role": "assistant", "content": answer1})   # 存模型回答
messages.append({"role": "user", "content": "再问一个问题"})  # 追加新问题
answer2 = call_llm(messages)
```

**验证模型"有记忆"的实验**：第二轮问"我叫什么名字"，如果 messages 没累积历史，模型答不出。

---

## 四、密钥安全（面试必提）

### 为什么不能硬编码

- 公开仓库的有效密钥平均几分钟内被爬虫抓走盗刷
- 截图分享、发给同事、日志记录都会泄露

### 正确做法

```
.env（存密钥）          ← .gitignore 排除
  LLM_API_KEY=sk-...
  LLM_BASE_URL=https://...
  LLM_MODEL=deepseek-chat

.gitignore（声明排除）
  .env
  .venv/
  __pycache__/

代码里读
  load_dotenv()
  API_KEY = os.getenv("LLM_API_KEY")
```

### load_dotenv() 行为

- 从当前目录开始往上逐层找 `.env`
- 解析 `键=值`（等号两边无空格、值无引号）
- 塞进 os.environ（当前 Python 进程内存，进程结束即清空）
- **找不到时静默失败**，不报错 → 所以需要后面的自检

### os.getenv() vs os.environ[]

| 写法 | 找不到时 |
|------|---------|
| `os.getenv("KEY")` | 返回 None（安全） |
| `os.environ["KEY"]` | 抛 KeyError（崩溃） |

### 日志安全习惯

- **只打印密钥前 6 位**：`api_key[:6] + "******"`
- **服务器也会掩码**：401 报错只显示后 4 位（`sk-****1082 is invalid`）
- 所有请求头、错误详情截断到 300 字符：`response.text[:300]`

---

## 五、虚拟环境与包管理

### 核心事实

- venv = 每个项目独立的 site-packages 目录
- 同一台机器可以有多个 Python + 多个 venv，互不干扰
- 激活只是临时改 PATH，作用域仅当前终端进程

### 三条铁律

1. **装包**：`python -m pip install xxx` （-m 保证用当前 python 的 pip）
2. **运行**：绝对路径 `'...\.venv\Scripts\python.exe' xxx.py` 或 VS Code 运行按钮
3. **导出依赖**：`python -m pip freeze > requirements.txt`

### sys.path 与模块查找

**Python import 按 sys.path 顺序找模块**，默认只包含"当前脚本所在目录"，**不包含项目根目录**。

跨目录 import 修法：

```python
# 在脚本最顶部加这三行
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # 把项目根目录加进去
```

`Path(__file__).parent.parent`：文件 → 文件所在目录 → 上一级（项目根）

---

## 六、Day 12 工程化基础（电商 Agent 的第一个模块）

### 订单查询完整流程

```
用户输入 → main.py 收输入 + strip + 判空 → load_orders() 读 JSON 文件 → search_order() 查字典列表 → 打印结果
```

### order_tools.py 两个函数

```python
import json
from pathlib import Path


def load_orders():
    # ★ Path(__file__).parent —— 不硬编码路径
    # __file__ 是当前 .py 文件的路径，.parent 是它所在的目录
    orders_path = Path(__file__).parent / "orders.json"

    try:
        with open(orders_path, "r", encoding="utf-8") as file:
            return json.load(file)           # 成功返回订单列表
    except FileNotFoundError:
        print("订单文件不存在：", orders_path)  # ★ 打印实际路径方便排查
        return None
    except json.JSONDecodeError:
        print("JSON 格式错误")
        return None


def search_order(orders, target_id):
    target_id = target_id.strip()            # ★ 先清理，只调用一次

    if not target_id:                        # 空字符串 → False
        # search_order 只查不提示（职责分离！提示留给 main.py）
        return None

    for order in orders:
        if order["order_id"] == target_id:
            return order                    # 找到立即返回

    return None                             # 没找到也返回 None
```

### 核心设计模式

**1. 提前返回（early return）**

```python
def search_order(orders, target_id):
    target_id = target_id.strip()
    if not target_id:
        return None            # 无效输入立即返回，不进入循环
    
    for order in orders:
        if order["order_id"] == target_id:
            return order       # 找到立即返回
    
    return None                 # 函数末尾兜底
```

**为什么好**：减少嵌套层数，主逻辑保持顶格。产品级代码的标准写法——函数开头先排除所有无效情况，剩下的代码只处理"正常情况"。

**2. 职责分离**

```
search_order()  → 纯工具，只返回数据，不 print
main.py         → 用户交互，负责收输入、判空、打印结果
```

**为什么好**：工具可以在任何地方复用（Agent 调用时不能有 print，因为大模型期望拿到结构化结果）。

**3. 统一返回值**

成功返回**数据**（订单字典），失败返回 `None`。调用方统一用：

```python
result = search_order(orders, target_id)
if result is None:
    print("订单不存在")
else:
    print(result["amount"])
```

### main.py 完整代码

```python
from order_tools import load_orders, search_order

orders = load_orders()

if orders is None:
    print("无法加载订单数据，程序退出")
else:
    print("=== 订单查询系统（输入 q 退出）===")

    while True:
        target_id = input("请输入订单编号：").strip()  # ★ main.py 自己 strip

        if target_id.lower() == "q":                # ★ 退出判断（放在空判断之前）
            print("程序已退出")
            break

        if not target_id:
            print("订单编号不能为空")
        else:
            result = search_order(orders, target_id)
            if result is not None:
                print("订单编号：", result["order_id"])
                print("订单金额：", result["amount"])
                print("订单状态：", result["status"])
            else:
                print("订单不存在")
```

**while + q 退出模式**：`q` 要在空判断**之前**检查——用户输入"q "（q 后面有空格）时，strip 后变成"q"，如果先判空会变成空字符串。

### Path(__file__).parent 路径管理

```python
orders_path = Path(__file__).parent / "orders.json"
# 等价于：os.path.dirname(os.path.abspath(__file__)) + "/orders.json"
```

**为什么比硬编码好**：
- 硬编码：`r"D:\AI\AI-Agent-Learning\orders.json"` → 移动项目文件夹/换电脑就失效
- Path(__file__).parent：永远定位"当前 .py 文件所在目录"，项目整体挪到哪都能跑

### json 模块四个方法

```python
json.load(file)       # 从文件读 JSON → Python 对象（list/dict）
json.dump(obj, file)  # Python 对象 → 写进 JSON 文件
json.loads(str)       # 字符串 → Python 对象（response.json() 等价于 json.loads(response.text)）
json.dumps(obj)       # Python 对象 → JSON 字符串（requests 的 json= 参数内部自动调它）
```

**load vs loads**：load 直接读文件，loads 读字符串（s = string）。

### 模块导入规则

```python
import order_tools                     # 整个模块，用 order_tools.search_order()
from order_tools import search_order   # 只导一个函数，直接用 search_order()
from dotenv import load_dotenv         # 第三方包 dotenv 的函数
from ecommerce_agent.llm_client import call_llm  # 子目录下的模块
```

**__init__.py 的作用**：让目录被 Python 识别为"包"（package），否则 `from ecommerce_agent.xxx` 找不到。空文件就行。

### try/except 原生异常

```python
try:
    with open(orders_path) as file:
        orders = json.load(file)
except FileNotFoundError:              # 特定异常在前
    print("文件不存在")
    return None
except json.JSONDecodeError:           # 另一个特定异常
    print("格式错误")
    return None
except Exception as e:                 # 兜底（最后放）
    print("其他错误：", e)
    return None
```

**规则**：特定异常在前，通用异常在后。父类会接住所有子类。

### 三种提前返回模式对比

| 场景 | 代码模式 | 为什么 |
|------|----------|--------|
| search_order 空输入 | `return None` | 工具函数，让调用方决定怎么处理 |
| load_orders 读文件失败 | `return None` | 同上，让 main.py 决定 |
| llm_client 配置缺失 | `raise RuntimeError(...)` | 模块级，启动就该停 |

**何时 return None，何时 raise**：
- **模块内部的工具函数** → `return None`，让调用方决定
- **模块级 / 入口级配置检查** → `raise`，fail fast

---

## 七、Python 语法复习（踩过坑的）（续）

### 布尔真值规则

| 值 | `not 值` |
|----|----------|
| `""` 空字符串 | `True`（假） |
| `"   "` 三个空格 | `False`（真！非空） |
| `None` | `True`（假） |
| `0` | `True`（假） |

**空格是字符！** 非空字符串都是真值，必须先 strip 再判断。

### .get() vs []

```python
dict.get("key")      # 键不存在 → 返回 None（安全）
dict["key"]          # 键不存在 → 抛 KeyError（崩溃）
```

**规则**：契约明确的字段用 `[]`，不确定存在的用 `.get()`。

### 默认参数

```python
def call_llm(messages, temperature=0.7, max_tokens=500):
```

- 无 `=值` → 必填，调用必须传
- 有 `=值` → 可选，不传用默认
- 必填必须写在可选前面（语法规定）

### f-string

```python
f"{BASE_URL}/chat/completions"
# f"..." 固定语法，{变量名} 会被替换成变量的值
```

等价于 C 语言 `sprintf`，但不用管缓冲区。

### raise RuntimeError（主动抛异常）

```python
if 配置缺失:
    raise RuntimeError("配置缺失，请检查 .env")
```

**为什么不用 print + exit**：fail fast 原则，配置错误立刻停，不让程序带着错误跑到不该崩的地方。

### sys.path 插入

```python
sys.path.insert(0, str(Path(__file__).parent.parent))
# .insert(0, ...) 插到最前面，Python 优先在这里找
```

---

## 八、踩过的坑（面试讲教训）

| 坑 | 原因 | 后果 | 修复 |
|----|------|------|------|
| URL 带反引号 `` ` `` | 从聊天复制时带上 Markdown 格式标记 | InvalidSchema 异常，被 except 接住后误导为"网络错误" | 粘贴后扫一眼首尾 |
| 缩进错误 | 手动缩进而不是让 IDE 自动对齐 | IndentationError 或逻辑分支混乱 | 统一 4 空格一层 |
| 空格输入漏判 | 三个空格 `not "   "` → False | 提示"订单不存在"而非"不能为空" | 判断前先 `.strip()` |
| sys.path 找不到模块 | 默认只加脚本目录不加项目根 | ModuleNotFoundError | `sys.path.insert(0, ...)` |
| 401 被 except 接住后误导 | .env 没读到 → Authorization: Bearer None → 401 | 以为密钥错了，反复核对半小时 | 配置阶段就 raise RuntimeError |
| json= 写成 data= | 复制粘贴错参数名 | Content-Type 变成表单格式，大模型返回 400 | 记住"发 JSON 用 json=" |
| 返回值隐式 None | except 分支没写 return None | 现在碰巧正确，以后改函数末尾就炸 | 每个失败分支显式写 return None |
| 裸敲 python | Windows Store 存根劫持 | 弹微软商店或命中全局 Python | 永远写绝对路径或用 -m |

---

## 九、面试可以怎么讲

### 架构

> 我的电商 Agent 项目采用了分层模块化设计：
> - **llm_client.py**：封装大模型调用，统一处理认证、超时、异常、多轮对话历史累积
> - **order_tools.py**：订单查询工具，输入校验 + 提前返回 + 职责分离
> - 每个工具都是纯函数，返回结构化结果，大模型拿到结果后再决定下一步

### 密钥管理

> 密钥绝不硬编码。用 `.env` 文件存敏感值，`.gitignore` 排除不提交，代码用 python-dotenv + os.getenv() 读取。模块级配置自检（raise RuntimeError）确保配置缺失时启动即报，fail fast。

### 多轮对话

> 大模型没有记忆，每次调用都要重发完整 messages 历史。历史用列表装，每条是 {"role", "content"} 字典。Agent 执行循环就是：发历史 → 大模型回复 → 把回复 append 进历史 → 下一轮。

### 异常处理

> 分两层：网络层异常用 try/except（Timeout/ConnectionError 在 RequestException 前面），业务层用状态码 if/elif 链。**异常 = 请求没送到，状态码 = 送到了但被拒**，两者井水不犯河水。失败统一返回 None，不让调用方崩。

### 踩过的坑

> 最典型的是 URL 里混进 Markdown 反引号导致 InvalidSchema，被 except 接住后误导为"网络错误"。后来养成了 except 里**必须打印异常详情**（而不是笼统说"网络错"）的习惯。还有 sys.path 默认不加项目根目录的问题，解决方式是用 Path(__file__).parent.parent 手动加。

---

## 十、RAG 理论（Day 24 预习，面试提亮点）

### 大模型三个短板

1. 知识有截止日期（训练数据之后的事不知道）
2. 不知道你的私有数据（笔记、订单、公司政策）
3. 会幻觉（不知道时编一个看起来很真的答案）

### RAG = 开卷考试

```
检索（Retrieval）→ 增强（Augmented）→ 生成（Generation）
在知识库里找资料 → 把资料塞进 prompt → 模型参考资料回答
```

### RAG 四个技术难点（后续 Day 25-29 要解决）

| 难点 | 对应课程 |
|------|---------|
| 文档不能整篇塞，要切成小块（chunk） | Day 25 |
| 怎么按"意思"匹配（不是关键词匹配） | Day 26 Embedding |
| 找到后怎么组装进 prompt（不能超 token 上限） | Day 27-28 |
| 怎么让模型不瞎编（prompt 里要约束） | Day 29 |

---

## 十一、学习习惯（给自己的）

1. **随时打断**：任何概念不懂直接说，不要攒着
2. **失败路径必须验证**：测试不能只测"能跑通"，还要测"故意搞坏看会不会崩"
3. **except 里必须打 e**：`print("错误：", e)` 比 `print("网络问题")` 有用百倍
4. **模块级配置要自检**：配置缺失要在 import 阶段就 raise
5. **先理解再写代码**：每个新概念都要搞懂"是什么、为什么有、去掉会怎样"

---

**后续更新**：学完 Day 25 起 RAG 部分后，这份笔记要补充 Embedding、向量检索、余弦相似度等内容。
