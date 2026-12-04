"""SQLite 实时数据层：订单、退款申请、操作日志、实时事件流。

设计要点：
1. 每次读写都新建连接并开启 WAL，保证后台模拟器与 Web 请求并发安全。
2. 订单状态变更、退款申请变更都会写入 events 表，前端通过 SSE 增量读取。
3. Agent 工具每次直接查库，不使用缓存，回答始终基于最新数据。
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DB_PATH = PROJECT_DIR / "data" / "after_sales_pro.db"

STATUS_TEXT = {
    "created": "已创建",
    "paid": "已支付",
    "shipped": "已发货",
    "completed": "已完成",
    "cancelled": "已取消",
    "pending": "待审核",
    "approved": "已通过",
    "rejected": "已拒绝",
}

ORDER_STATUSES = ["created", "paid", "shipped", "completed", "cancelled"]
REFUND_STATUSES = ["pending", "approved", "rejected"]
# 只有已支付、已发货的订单可以申请退款。
REFUNDABLE_STATUS = {"paid", "shipped"}

EVENT_KEEP = 500

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_id   TEXT PRIMARY KEY,
    user_name  TEXT NOT NULL DEFAULT '',
    amount     REAL NOT NULL,
    status     TEXT NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS refund_requests (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   TEXT NOT NULL,
    reason     TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS operation_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    action     TEXT NOT NULL,
    detail     TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    type       TEXT NOT NULL,
    payload    TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_refund_order ON refund_requests(order_id);
CREATE INDEX IF NOT EXISTS idx_events_id ON events(id);
"""

SEED_ORDERS = [
    ("1001", "张伟", 199.0, "paid"),
    ("1002", "李娜", 299.0, "shipped"),
    ("1003", "王强", 399.0, "completed"),
    ("1004", "刘洋", 129.0, "paid"),
    ("1005", "陈静", 599.0, "shipped"),
]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _connect() -> sqlite3.Connection:
    """打开数据库连接：WAL 并发、列名访问、5 秒忙等待。"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def _row_to_order(row: sqlite3.Row) -> dict:
    return {
        "order_id": row["order_id"],
        "user_name": row["user_name"],
        "amount": row["amount"],
        "status": row["status"],
        "status_text": STATUS_TEXT.get(row["status"], row["status"]),
        "note": row["note"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_refund(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "order_id": row["order_id"],
        "reason": row["reason"],
        "status": row["status"],
        "status_text": STATUS_TEXT.get(row["status"], row["status"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _write_log(conn: sqlite3.Connection, action: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO operation_logs(action, detail, created_at) VALUES (?, ?, ?)",
        (action, detail, _now()),
    )


def _add_event(conn: sqlite3.Connection, event_type: str, payload: dict) -> int:
    """写入实时事件；events 只保留最近 EVENT_KEEP 条。"""
    cursor = conn.execute(
        "INSERT INTO events(type, payload, created_at) VALUES (?, ?, ?)",
        (event_type, json.dumps(payload, ensure_ascii=False), _now()),
    )
    event_id = cursor.lastrowid
    conn.execute(
        "DELETE FROM events WHERE id <= ?",
        (event_id - EVENT_KEEP,),
    )
    return event_id


def log_operation(action: str, detail: str) -> None:
    """写入一条操作日志；失败不向调用方抛异常。"""
    try:
        conn = _connect()
        try:
            _write_log(conn, action, detail)
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error:
        pass


def init_db(reset: bool = False) -> dict:
    """建表并写入示例订单；reset=True 时清空重建，保证验收可重复。"""
    if reset and DB_PATH.exists():
        DB_PATH.unlink()

    conn = _connect()
    try:
        conn.executescript(SCHEMA)
        count = conn.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"]
        if count == 0:
            now = _now()
            for order_id, user_name, amount, status in SEED_ORDERS:
                conn.execute(
                    "INSERT INTO orders(order_id, user_name, amount, status, note, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, '', ?, ?)",
                    (order_id, user_name, amount, status, now, now),
                )
            _add_event(conn, "orders_seeded", {"count": len(SEED_ORDERS)})
            _write_log(conn, "init_db", f"seeded={len(SEED_ORDERS)}, reset={reset}")
        conn.commit()
        total = conn.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"]
    except sqlite3.Error as exc:
        raise RuntimeError(f"数据库初始化失败：{exc}") from exc
    finally:
        conn.close()

    return {"db": str(DB_PATH), "orders": total, "seeded": count == 0}


def list_orders(status: str | None = None, keyword: str = "", limit: int = 100) -> list[dict]:
    """订单列表：按更新时间倒序，可按状态过滤、按订单号/客户名模糊搜索。"""
    sql = "SELECT * FROM orders WHERE 1=1"
    params: list = []
    if status and status in STATUS_TEXT:
        sql += " AND status = ?"
        params.append(status)
    text = str(keyword or "").strip()
    if text:
        sql += " AND (order_id LIKE ? OR user_name LIKE ?)"
        params.extend([f"%{text}%", f"%{text}%"])
    sql += " ORDER BY updated_at DESC, order_id DESC LIMIT ?"
    params.append(max(1, min(int(limit), 500)))

    conn = _connect()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [_row_to_order(row) for row in rows]


def get_order(order_id: str) -> dict | None:
    """按订单号查询订单，不存在返回 None。"""
    target = str(order_id or "").strip()
    if not target:
        return None

    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (target,)).fetchone()
    finally:
        conn.close()
    return _row_to_order(row) if row is not None else None


def next_order_id(conn: sqlite3.Connection) -> str:
    """生成下一个订单号：纯数字订单号最大值 +1，从 2001 起。"""
    row = conn.execute(
        "SELECT MAX(CAST(order_id AS INTEGER)) AS m FROM orders WHERE order_id GLOB '[0-9]*'"
    ).fetchone()
    current = row["m"] if row and row["m"] is not None else 2000
    return str(max(int(current) + 1, 2001))


def create_order(
    order_id: str | None = None,
    user_name: str = "",
    amount: float = 0.0,
    status: str = "paid",
    note: str = "",
) -> dict:
    """创建订单（运营后台或模拟器使用），返回 {"ok", "order"/"error"}。"""
    try:
        value = round(float(amount), 2)
    except (TypeError, ValueError):
        return {"ok": False, "error": "订单金额必须是数字"}
    if value <= 0:
        return {"ok": False, "error": "订单金额必须大于 0"}
    if status not in ORDER_STATUSES:
        return {"ok": False, "error": f"不支持的订单状态：{status}"}

    conn = _connect()
    try:
        target = str(order_id or "").strip() or next_order_id(conn)
        if not target.isdigit():
            return {"ok": False, "error": "订单号必须是纯数字"}
        exists = conn.execute(
            "SELECT 1 FROM orders WHERE order_id = ?", (target,)
        ).fetchone()
        if exists is not None:
            return {"ok": False, "error": f"订单 {target} 已存在"}

        now = _now()
        conn.execute(
            "INSERT INTO orders(order_id, user_name, amount, status, note, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (target, str(user_name or "").strip(), value, status, str(note or ""), now, now),
        )
        order = _row_to_order(
            conn.execute("SELECT * FROM orders WHERE order_id = ?", (target,)).fetchone()
        )
        _add_event(conn, "order_created", {"order": order, "source": "admin"})
        _write_log(conn, "create_order", f"order_id={target}, amount={value}")
        conn.commit()
        return {"ok": True, "order": order}
    except sqlite3.Error as exc:
        return {"ok": False, "error": f"创建订单失败：{exc}"}
    finally:
        conn.close()


def update_order_status(order_id: str, status: str, source: str = "admin", note: str = "") -> dict:
    """更新订单状态并广播事件；状态非法或订单不存在时返回中文错误。"""
    target = str(order_id or "").strip()
    if not target:
        return {"ok": False, "error": "订单号不能为空"}
    if status not in ORDER_STATUSES:
        return {"ok": False, "error": f"不支持的订单状态：{status}"}

    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (target,)).fetchone()
        if row is None:
            return {"ok": False, "error": f"订单 {target} 不存在"}
        if row["status"] == status:
            return {"ok": True, "order": _row_to_order(row), "changed": False}

        conn.execute(
            "UPDATE orders SET status = ?, note = ?, updated_at = ? WHERE order_id = ?",
            (status, str(note or ""), _now(), target),
        )
        order = _row_to_order(
            conn.execute("SELECT * FROM orders WHERE order_id = ?", (target,)).fetchone()
        )
        _add_event(conn, "order_updated", {"order": order, "source": source})
        _write_log(conn, "update_order_status", f"order_id={target}, status={status}, source={source}")
        conn.commit()
        return {"ok": True, "order": order, "changed": True}
    except sqlite3.Error as exc:
        return {"ok": False, "error": f"更新订单失败：{exc}"}
    finally:
        conn.close()


def get_refund_status(order_id: str) -> dict:
    """查询订单最新一条退款申请；没有申请时 has_request=False。"""
    target = str(order_id or "").strip()
    if not target:
        return {"ok": False, "error": "订单号不能为空"}

    conn = _connect()
    try:
        order = conn.execute("SELECT order_id FROM orders WHERE order_id = ?", (target,)).fetchone()
        if order is None:
            return {"ok": False, "error": f"订单 {target} 不存在"}

        row = conn.execute(
            "SELECT * FROM refund_requests WHERE order_id = ? ORDER BY id DESC LIMIT 1",
            (target,),
        ).fetchone()
    except sqlite3.Error as exc:
        return {"ok": False, "error": f"数据库操作失败：{exc}"}
    finally:
        conn.close()

    if row is None:
        return {
            "ok": True,
            "order_id": target,
            "has_request": False,
            "message": f"订单 {target} 暂无退款申请",
        }
    return {"ok": True, "order_id": target, "has_request": True, "refund": _row_to_refund(row)}


def create_refund_request(order_id: str, reason: str) -> dict:
    """创建退款申请；所有校验失败都以中文错误返回，不抛异常。"""
    target = str(order_id or "").strip()
    why = str(reason or "").strip()
    if not target:
        return {"ok": False, "error": "订单号不能为空"}
    if not why:
        return {"ok": False, "error": "退款原因不能为空"}

    conn = _connect()
    try:
        order = conn.execute(
            "SELECT order_id, amount, status FROM orders WHERE order_id = ?", (target,)
        ).fetchone()
        if order is None:
            return {"ok": False, "error": f"订单 {target} 不存在"}
        if order["status"] not in REFUNDABLE_STATUS:
            return {
                "ok": False,
                "error": (
                    f"订单 {target} 当前状态为"
                    f"「{STATUS_TEXT.get(order['status'], order['status'])}」，不支持申请退款"
                ),
            }

        duplicate = conn.execute(
            "SELECT id, status FROM refund_requests "
            "WHERE order_id = ? AND status IN ('pending', 'approved') ORDER BY id DESC LIMIT 1",
            (target,),
        ).fetchone()
        if duplicate is not None:
            return {
                "ok": False,
                "error": (
                    f"订单 {target} 已有状态为"
                    f"「{STATUS_TEXT.get(duplicate['status'], duplicate['status'])}」"
                    "的退款申请，请勿重复提交"
                ),
            }

        now = _now()
        cursor = conn.execute(
            "INSERT INTO refund_requests(order_id, reason, status, created_at, updated_at)"
            " VALUES (?, ?, 'pending', ?, ?)",
            (target, why, now, now),
        )
        refund_id = cursor.lastrowid
        refund = _row_to_refund(
            conn.execute("SELECT * FROM refund_requests WHERE id = ?", (refund_id,)).fetchone()
        )
        _add_event(conn, "refund_created", {"refund": refund})
        _write_log(conn, "create_refund", f"order_id={target}, reason={why}")
        conn.commit()
        return {"ok": True, "refund": refund}
    except sqlite3.Error as exc:
        return {"ok": False, "error": f"退款申请失败：{exc}"}
    finally:
        conn.close()


def list_refunds(status: str | None = None, limit: int = 100) -> list[dict]:
    """退款申请列表，按创建时间倒序。"""
    sql = "SELECT * FROM refund_requests"
    params: list = []
    if status and status in REFUND_STATUSES:
        sql += " WHERE status = ?"
        params.append(status)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(max(1, min(int(limit), 500)))

    conn = _connect()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [_row_to_refund(row) for row in rows]


def decide_refund(refund_id: int, status: str, source: str = "admin") -> dict:
    """审核退款申请：只能把 pending 改为 approved / rejected。"""
    if status not in {"approved", "rejected"}:
        return {"ok": False, "error": "审核结果只能是 approved 或 rejected"}

    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM refund_requests WHERE id = ?", (refund_id,)
        ).fetchone()
        if row is None:
            return {"ok": False, "error": f"退款申请 {refund_id} 不存在"}
        if row["status"] != "pending":
            return {
                "ok": False,
                "error": f"退款申请当前状态为「{STATUS_TEXT.get(row['status'], row['status'])}」，不能重复审核",
            }

        conn.execute(
            "UPDATE refund_requests SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now(), refund_id),
        )
        refund = _row_to_refund(
            conn.execute("SELECT * FROM refund_requests WHERE id = ?", (refund_id,)).fetchone()
        )
        _add_event(conn, "refund_updated", {"refund": refund, "source": source})
        _write_log(conn, "decide_refund", f"refund_id={refund_id}, status={status}")
        conn.commit()
        return {"ok": True, "refund": refund}
    except sqlite3.Error as exc:
        return {"ok": False, "error": f"审核退款失败：{exc}"}
    finally:
        conn.close()


def list_events(after_id: int = 0, limit: int = 50) -> list[dict]:
    """读取 id 大于 after_id 的事件，供 SSE 增量推送。"""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM events WHERE id > ? ORDER BY id ASC LIMIT ?",
            (int(after_id), max(1, min(int(limit), 200))),
        ).fetchall()
    finally:
        conn.close()

    events = []
    for row in rows:
        try:
            payload = json.loads(row["payload"])
        except json.JSONDecodeError:
            payload = {}
        events.append(
            {
                "id": row["id"],
                "type": row["type"],
                "payload": payload,
                "created_at": row["created_at"],
            }
        )
    return events


def latest_event_id() -> int:
    conn = _connect()
    try:
        row = conn.execute("SELECT MAX(id) AS m FROM events").fetchone()
    finally:
        conn.close()
    return int(row["m"] or 0)


def stats() -> dict:
    """运营看板数据：订单状态分布、退款待办、今日新增。"""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT status, COUNT(*) AS c FROM orders GROUP BY status"
        ).fetchall()
        by_status = {row["status"]: row["c"] for row in rows}
        total = sum(by_status.values())
        pending_refunds = conn.execute(
            "SELECT COUNT(*) AS c FROM refund_requests WHERE status = 'pending'"
        ).fetchone()["c"]
        today = datetime.now().strftime("%Y-%m-%d")
        today_orders = conn.execute(
            "SELECT COUNT(*) AS c FROM orders WHERE created_at LIKE ?", (f"{today}%",)
        ).fetchone()["c"]
        amount = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS s FROM orders WHERE status != 'cancelled'"
        ).fetchone()["s"]
    finally:
        conn.close()

    return {
        "total_orders": total,
        "by_status": by_status,
        "pending_refunds": pending_refunds,
        "today_orders": today_orders,
        "active_amount": round(amount, 2),
    }
