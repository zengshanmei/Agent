"""FastAPI 服务端：聊天 SSE、实时订单、事件流、运营后台接口、静态页面。"""

import asyncio
import json
import logging
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
import simulator
from agent import run_agent_stream
from config import SIMULATE_INTERVAL

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("after_sales.server")

PROJECT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = PROJECT_DIR / "frontend"

MAX_HISTORY_MESSAGES = 8
_sessions: dict[str, list[dict]] = {}
_session_lock = threading.Lock()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    info = db.init_db()
    logger.info("数据库就绪：%s，订单数 %s", info["db"], info["orders"])
    if SIMULATE_INTERVAL > 0:
        simulator.start_simulator(SIMULATE_INTERVAL)
    else:
        logger.info("SIMULATE_INTERVAL<=0，未启动订单模拟器")
    yield
    simulator.stop_simulator()


app = FastAPI(title="安心购 · 售后智能体", version="1.0.0", lifespan=lifespan)


# ---------------------------------------------------------------- 请求模型
class ChatRequest(BaseModel):
    session_id: str = ""
    message: str = Field(default="", max_length=2000)


class OrderCreateRequest(BaseModel):
    user_name: str = ""
    amount: float = 0
    status: str = "paid"
    note: str = ""


class OrderStatusRequest(BaseModel):
    status: str
    note: str = ""


class RefundDecisionRequest(BaseModel):
    status: str


# ---------------------------------------------------------------- 会话管理
def _get_history(session_id: str) -> list[dict]:
    with _session_lock:
        return list(_sessions.get(session_id, []))


def _save_turn(session_id: str, question: str, answer: str) -> None:
    with _session_lock:
        history = _sessions.setdefault(session_id, [])
        history.extend(
            [
                {"role": "user", "content": question},
                {"role": "assistant", "content": answer},
            ]
        )
        del history[:-MAX_HISTORY_MESSAGES]


# ---------------------------------------------------------------- SSE 工具
def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


# ---------------------------------------------------------------- 页面
@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/admin", include_in_schema=False)
def admin() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "admin.html")


# ---------------------------------------------------------------- 聊天
@app.post("/api/chat")
def chat(req: ChatRequest):
    """SSE 流式聊天：session -> status/tool_start/tool_end/answer -> done。"""
    session_id = req.session_id.strip() or uuid.uuid4().hex
    question = req.message.strip()
    history = _get_history(session_id)

    def generate():
        yield _sse("session", {"session_id": session_id, "type": "session"})
        answer = ""
        try:
            for event in run_agent_stream(question, history):
                if event.get("type") == "answer":
                    answer = event.get("content") or ""
                yield _sse(event.get("type", "message"), event)
        except Exception:
            logger.exception("聊天处理失败")
            yield _sse("error", {"type": "error", "message": "服务处理异常，请稍后重试。"})
            return

        if answer:
            _save_turn(session_id, question, answer)
        yield _sse("done", {"type": "done", "session_id": session_id})

    return StreamingResponse(generate(), media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------- 订单
@app.get("/api/orders")
def orders(status: str = "", keyword: str = "", limit: int = 100) -> dict:
    items = db.list_orders(status=status or None, keyword=keyword, limit=limit)
    return {"ok": True, "count": len(items), "orders": items}


@app.get("/api/orders/{order_id}")
def order_detail(order_id: str):
    order = db.get_order(order_id)
    if order is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": f"订单 {order_id} 不存在"})
    return {"ok": True, "order": order}


@app.get("/api/refunds")
def refunds(status: str = "", limit: int = 100) -> dict:
    items = db.list_refunds(status=status or None, limit=limit)
    return {"ok": True, "count": len(items), "refunds": items}


@app.get("/api/events")
def events(after_id: int = 0, limit: int = 50) -> dict:
    items = db.list_events(after_id, limit)
    return {"ok": True, "events": items}


# ---------------------------------------------------------------- 实时事件流
@app.get("/api/events/stream")
async def events_stream(request: Request, last_id: int = Query(default=0, ge=0)):
    """SSE 增量推送：每秒查询一次 events 表，15 秒无事件发心跳。"""

    async def generate():
        cursor = last_id
        idle = 0
        yield _sse("ready", {"type": "ready", "last_id": cursor})

        while True:
            if await request.is_disconnected():
                break
            try:
                items = await asyncio.to_thread(db.list_events, cursor, 50)
            except Exception:
                logger.exception("读取事件失败")
                items = []
            if items:
                for item in items:
                    cursor = max(cursor, int(item["id"]))
                    yield _sse(item["type"], item)
                idle = 0
            else:
                idle += 1
                if idle >= 15:
                    yield ": heartbeat\n\n"
                    idle = 0

            await asyncio.sleep(1)

    return StreamingResponse(generate(), media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------- 运营后台
@app.post("/api/admin/orders")
def create_order(req: OrderCreateRequest):
    result = db.create_order(
        user_name=req.user_name,
        amount=req.amount,
        status=req.status,
        note=req.note or "运营手动创建",
    )
    return JSONResponse(status_code=200 if result.get("ok") else 400, content=result)


@app.patch("/api/admin/orders/{order_id}")
def update_order(order_id: str, req: OrderStatusRequest):
    result = db.update_order_status(order_id, req.status, source="admin", note=req.note)
    return JSONResponse(status_code=200 if result.get("ok") else 400, content=result)


@app.post("/api/admin/orders/{order_id}/advance")
def advance_order(order_id: str):
    """把订单推进到下一状态，便于演示。"""
    order = db.get_order(order_id)
    if order is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": f"订单 {order_id} 不存在"})

    next_status = simulator.NEXT_STATUS.get(order["status"])
    if next_status is None:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": f"订单 {order_id} 当前状态不支持继续推进"},
        )
    return db.update_order_status(order_id, next_status, source="admin")


@app.post("/api/admin/simulate")
def simulate_once():
    """手动触发一次模拟，立即产生订单变化。"""
    events = simulator.tick(source="admin-simulate")
    return {"ok": True, "events": events, "count": len(events)}


@app.post("/api/admin/refunds/{refund_id}/decide")
def decide_refund(refund_id: int, req: RefundDecisionRequest):
    result = db.decide_refund(refund_id, req.status)
    return JSONResponse(status_code=200 if result.get("ok") else 400, content=result)


# ---------------------------------------------------------------- 监控
@app.get("/api/stats")
def stats() -> dict:
    data = db.stats()
    data["simulator_running"] = simulator.is_running()
    data["latest_event_id"] = db.latest_event_id()
    return {"ok": True, "stats": data}


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "service": "after-sales-agent-pro",
        "simulator_running": simulator.is_running(),
        "db": str(db.DB_PATH),
    }


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


if __name__ == "__main__":
    import uvicorn

    from config import HOST, PORT

    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
