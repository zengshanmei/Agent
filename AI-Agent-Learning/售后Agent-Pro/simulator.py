"""后台订单模拟器：像真实业务系统一样持续产生订单与状态变化。

每 tick 做两件事：
1. 按概率创建一笔新订单，或把一笔订单推进到下一状态；
2. 自动审核超过 90 秒的待审核退款，制造真实的退款进度变化。

任何变化都会写入 events 表，前端通过 SSE 立即收到。
"""

import logging
import random
import threading
import time
from datetime import datetime, timedelta

import db

logger = logging.getLogger("after_sales.simulator")

NEXT_STATUS = {"created": "paid", "paid": "shipped", "shipped": "completed"}
CUSTOMER_NAMES = ["张伟", "李娜", "王强", "刘洋", "陈静", "赵磊", "孙悦", "周杰", "吴敏", "郑爽"]
AMOUNTS = [59, 89, 129, 169, 199, 259, 299, 399, 499, 599]
REFUND_REASONS = ["拍错了", "商品与描述不符", "不想要了", "尺寸不合适", "质量问题"]
AUTO_REFUND_SECONDS = 90

_stop_event = threading.Event()
_thread: threading.Thread | None = None
_lock = threading.Lock()


def _auto_decide_refunds() -> int:
    """自动审核超过 90 秒的待审核申请，返回处理条数。"""
    handled = 0
    now = datetime.now()
    for refund in db.list_refunds("pending", limit=20):
        try:
            created = datetime.strptime(refund["created_at"], "%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError):
            continue
        if now - created < timedelta(seconds=AUTO_REFUND_SECONDS):
            continue
        if random.random() < 0.5:
            continue
        target = "approved" if random.random() < 0.75 else "rejected"
        result = db.decide_refund(refund["id"], target, source="auto")
        if result.get("ok"):
            handled += 1
    return handled


def tick(source: str = "simulator") -> list[dict]:
    """推进一次模拟：可能创建订单、推进状态、审核退款。返回本次新增事件。"""
    with _lock:
        before = db.latest_event_id()
        changed = False

        # 25% 概率产生新订单。
        if random.random() < 0.25:
            amount = round(random.choice(AMOUNTS) * random.uniform(0.85, 1.15), 2)
            result = db.create_order(
                user_name=random.choice(CUSTOMER_NAMES),
                amount=amount,
                status="paid",
                note="模拟订单",
            )
            changed = changed or bool(result.get("ok"))

        # 推进一笔订单到下一状态（已取消/已完成不再推进）。
        orders = db.list_orders(limit=200)
        actionable = [item for item in orders if item["status"] in NEXT_STATUS]
        if actionable:
            target = random.choice(actionable)
            result = db.update_order_status(
                target["order_id"], NEXT_STATUS[target["status"]], source=source
            )
            changed = changed or bool(result.get("changed"))

        handled = _auto_decide_refunds()
        if not changed and handled == 0:
            logger.debug("模拟器本轮无变化")

        return db.list_events(before, limit=50)


def start_simulator(interval: int = 20) -> None:
    """启动后台模拟线程（幂等）。"""
    global _thread
    with _lock:
        if _thread is not None and _thread.is_alive():
            return
        _stop_event.clear()

        def loop() -> None:
            logger.info("订单模拟器已启动，间隔 %s 秒", interval)
            while not _stop_event.wait(interval):
                try:
                    tick()
                except Exception:
                    logger.exception("模拟器执行失败")
            logger.info("订单模拟器已停止")

        _thread = threading.Thread(target=loop, name="order-simulator", daemon=True)
        _thread.start()


def stop_simulator() -> None:
    """停止后台模拟线程。"""
    global _thread
    _stop_event.set()
    with _lock:
        if _thread is not None:
            _thread.join(timeout=3)
            _thread = None


def is_running() -> bool:
    return _thread is not None and _thread.is_alive()
