# 售后Agent-Pro · 产品级电商售后智能体

一个可直接运行的电商售后智能体：**用户端对话界面 + 实时变化的订单后台 + 运营控制台**。

- 用户端：中文聊天界面，SSE 流式展示工具执行进度与最终回答，右侧订单列表实时更新。
- 后台：订单数据每 20 秒自动变化（新订单 / 支付 → 发货 → 完成 / 退款审核），无需手工维护。
- Agent：每次查询都直接读 SQLite，不使用缓存，回答始终反映最新订单状态。
- 运营端：改订单状态、手动建单、审核退款、一键触发模拟、查看实时事件流。

> 本目录为独立新工程，未修改 `售后Agent/`、`ecommerce_agent/`、`Agent项目/` 及根目录 `.env`。

---

## 1. 快速开始

```powershell
cd d:\AI\AI-Agent-Learning\售后Agent-Pro

# 安装依赖（本项目依赖已安装在上级 .venv 中）
D:\AI\AI-Agent-Learning\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 启动服务
D:\AI\AI-Agent-Learning\.venv\Scripts\python.exe server.py
```

打开：

| 地址 | 说明 |
| --- | --- |
| http://127.0.0.1:8000/ | 用户聊天界面 |
| http://127.0.0.1:8000/admin | 运营控制台 |
| http://127.0.0.1:8000/docs | FastAPI 自动接口文档 |

模型配置复用根目录 `.env` 的 `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`，缺失时启动会给出中文提示。

端口和模拟间隔可通过环境变量调整：

```powershell
$env:APP_PORT = "9000"
$env:SIMULATE_INTERVAL = "10"   # 每 10 秒推进一次订单
python server.py
```

---

## 2. 它如何做到“后台数据实时变化”

订单不是写死在提示词或 JSON 里的，整条链路如下：

```
┌──────────────────┐   每 20 秒    ┌──────────────┐
│ 订单模拟器        │ ───────────▶ │ SQLite        │
│ simulator.py     │  建单/推进/审核│ orders        │
└──────────────────┘               │ refunds       │
                                   │ events        │
        ▲                          └──────┬───────┘
        │ 运营手动操作                      │
┌───────┴─────────┐                       │ 每次查询直读
│ 运营控制台       │                       ▼
│ /admin          │               ┌──────────────┐
└─────────────────┘               │ Agent 工具层  │
                                  │ 无缓存        │
        ┌─────────────────────────┴──────┬───────┘
        │ SSE 推送 events                 │ 对话 SSE
        ▼                                ▼
┌──────────────────┐              ┌──────────────┐
│ 用户端订单侧栏    │              │ 用户端聊天    │
└──────────────────┘              └──────────────┘
```

1. **模拟器**（`simulator.py`）在后台线程中每 20 秒执行一次：
   - 25% 概率创建一笔新订单（订单号从 2001 递增）；
   - 把一笔订单推进到下一状态：`已创建 → 已支付 → 已发货 → 已完成`；
   - 自动审核提交超过 90 秒的退款申请（通过或拒绝）。
2. 所有变更写入 `events` 表，并保留最近 500 条。
3. 浏览器通过 `GET /api/events/stream` 长连接接收 SSE，增量更新订单列表、弹出提示。
4. Agent 的 `search_order` / `get_refund_status` 每次都新建数据库连接读取，所以上一轮说“已发货”，下一轮可能就回答“已完成”。

### 想接真实订单系统怎么办

当前项目自带的是“可实时变化的模拟后台”，因为它没有真实电商系统的账号和接口。接真实系统时不需要改 Agent 和前端，只需替换数据写入来源：

- 方式 A（推荐）：在真实订单系统里配置 Webhook，订单创建/状态变更时调用本项目内部函数 `db.create_order()` / `db.update_order_status()`，事件会自动进入 SSE。
- 方式 B：写一个同步任务，定时调用真实订单 API，把差异写入 `db` 的 `orders` 表；只更新有变化的记录即可。
- 方式 C：把 `db.py` 的 `list_orders/get_order/...` 换成真实数据库或 API 客户端，保持函数签名不变。

`orders` 表字段：`order_id / user_name / amount / status / note / created_at / updated_at`，状态枚举：`created / paid / shipped / completed / cancelled`。

---

## 3. 目录结构

```
售后Agent-Pro/
├── server.py              # FastAPI：聊天 SSE、订单、事件流、运营接口、静态页面
├── agent.py               # Agent 循环，逐条产出 status/tool/answer 事件
├── tools.py               # 四个工具 + JSON Schema + 中文错误
├── db.py                  # SQLite 数据层（订单/退款/日志/事件）
├── simulator.py           # 后台订单模拟器（20 秒一拍）
├── policy.py              # jieba + TF-IDF 政策检索
├── llm_client.py          # OpenAI 兼容模型调用
├── config.py              # .env 与运行参数
├── data/
│   ├── policy_docs/after_sales.md
│   └── after_sales_pro.db # 运行时自动创建
├── frontend/
│   ├── index.html         # 用户聊天界面
│   ├── admin.html         # 运营控制台
│   ├── styles.css
│   ├── app.js             # 聊天 SSE + 订单 SSE + 消息渲染
│   └── admin.js           # 订单管理、退款审核、事件流
├── tests/acceptance.py    # 21 项端到端验收
├── requirements.txt
└── README.md
```

---

## 4. 核心接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/chat` | SSE 流式对话，事件：`session/status/tool_start/tool_end/answer/done/error` |
| GET | `/api/orders` | 订单列表，支持 `status`、`keyword` |
| GET | `/api/orders/{id}` | 订单详情（实时读库） |
| GET | `/api/refunds` | 退款申请列表 |
| GET | `/api/events/stream?last_id=` | SSE 实时事件流，支持断线续传 |
| GET | `/api/events?after_id=` | 历史事件查询 |
| POST | `/api/admin/orders` | 创建订单 |
| PATCH | `/api/admin/orders/{id}` | 修改订单状态 |
| POST | `/api/admin/orders/{id}/advance` | 推进到下一状态 |
| POST | `/api/admin/simulate` | 立即触发一次模拟 |
| POST | `/api/admin/refunds/{id}/decide` | 通过 / 拒绝退款 |
| GET | `/api/stats` | 看板统计与模拟器状态 |
| GET | `/api/health` | 健康检查 |

订单与退款错误统一返回中文 `{"ok": false, "error": "..."}`，不会把异常抛给前端。

---

## 5. 验收结果（真实执行）

运行：

```powershell
D:\AI\AI-Agent-Learning\.venv\Scripts\python.exe tests\acceptance.py
```

结果：**21/21 通过**，覆盖：

- 数据库初始化、订单查询、模拟器推进并写事件；
- 工具读取实时状态、订单不存在/重复退款/不可退款状态的中文拦截；
- 退款提交 → 查询 → 运营审核全流程；
- 政策检索命中到账时效；
- 服务启动、用户端与运营端页面、订单接口；
- SSE 推送订单变化与退款审核结果；
- 运营改状态后用户端立即读到；
- 真实模型对话：调用 `search_order`，并基于最新状态“已完成”作答。

浏览器人工验证也已通过：

- 聊天页欢迎区、4 个快捷问题、订单侧栏、实时连接状态正常；
- 发送“查询订单状态”后出现工具轨迹、订单卡片与中文回答；
- 不刷新页面，25 秒内订单状态自动从“已发货”变为“已完成”，并弹出右下角通知；
- 运营控制台统计卡片、订单表格、状态下拉、退款审核、模拟按钮与实时事件流均正常。

---

## 6. 设计说明与边界

- **会话记忆**：按 `session_id` 保存最近 8 条消息，仅用于多轮上下文；订单事实仍以工具实时查询为准。
- **并发**：SQLite 开启 WAL 与 5 秒忙等待，模拟器线程与 Web 请求可同时读写。
- **多进程部署**：事件流通过数据库轮询实现，多个 uvicorn worker 也能工作；会话记忆为进程内存储，多 worker 时建议换成 Redis。
- **模拟器**：生产环境可设置 `SIMULATE_INTERVAL=0` 关闭模拟线程，改为接入真实订单系统的 Webhook；当前默认开启便于演示。
- **安全**：运营接口未做登录鉴权，仅适合本机/内网演示；上线前需加身份认证与权限控制。
- **答案边界**：系统提示词禁止编造订单与政策，工具失败时要求转述中文错误；退款审批由运营后台完成，Agent 不承诺额外赔付。
