"""四个售后工具：订单查询、政策检索、提交退款、退款进度。

所有工具统一返回可 JSON 序列化的 dict，中文错误信息，不向 Agent 抛异常。
订单类工具每次都直接读 SQLite，保证使用的是后台最新数据。
"""

import db
import policy

TOOL_LABELS = {
    "search_order": "查询订单",
    "search_policy": "检索售后政策",
    "create_refund": "提交退款申请",
    "get_refund_status": "查询退款进度",
}

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "search_order",
            "description": "按订单号查询订单的最新金额和状态，回答订单事实前必须先调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "订单号，例如 1001"},
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_policy",
            "description": "检索售后政策库，回答退款规则、到账时间、运费、退货条件前必须调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "要检索的政策问题"},
                },
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_refund",
            "description": "为已支付或已发货的订单提交退款申请，需要订单号和退款原因。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "订单号，例如 1001"},
                    "reason": {"type": "string", "description": "退款原因，例如 拍错了"},
                },
                "required": ["order_id", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_refund_status",
            "description": "按订单号查询退款申请的当前进度。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "订单号，例如 1001"},
                },
                "required": ["order_id"],
            },
        },
    },
]


def search_order(order_id: str) -> dict:
    """查询订单；不存在或参数为空时返回 ok=False。"""
    try:
        order = db.get_order(order_id)
    except Exception as exc:
        return {"ok": False, "error": f"订单查询失败：{exc}"}

    if order is None:
        return {"ok": False, "error": f"订单 {str(order_id or '').strip() or '（空）'} 不存在"}
    return {"ok": True, "order": order}


def search_policy(question: str) -> dict:
    """检索政策库；无命中时明确告知，避免模型编造。"""
    text = str(question or "").strip()
    if not text:
        return {"ok": False, "error": "政策检索问题不能为空"}

    try:
        hits = policy.search_policy(text)
    except Exception as exc:
        return {"ok": False, "error": f"政策检索失败：{exc}"}

    if not hits or hits[0]["score"] < policy.MIN_SCORE:
        return {"ok": True, "found": False, "message": "政策库里没有找到相关条款", "results": []}

    return {
        "ok": True,
        "found": True,
        "results": [
            {"source": hit["source"], "score": hit["score"], "text": hit["text"]}
            for hit in hits
            if hit["score"] >= policy.MIN_SCORE
        ],
    }


def create_refund(order_id: str, reason: str) -> dict:
    """提交退款申请，所有校验失败都以中文错误返回。"""
    try:
        return db.create_refund_request(order_id, reason)
    except Exception as exc:
        return {"ok": False, "error": f"退款申请失败：{exc}"}


def get_refund_status(order_id: str) -> dict:
    """查询退款进度。"""
    try:
        return db.get_refund_status(order_id)
    except Exception as exc:
        return {"ok": False, "error": f"退款进度查询失败：{exc}"}


TOOL_FUNCTIONS = {
    "search_order": search_order,
    "search_policy": search_policy,
    "create_refund": create_refund,
    "get_refund_status": get_refund_status,
}


def call_tool(name: str, arguments: dict) -> dict:
    """按名称分发工具调用；未知工具或参数异常都转成中文错误。"""
    func = TOOL_FUNCTIONS.get(name)
    if func is None:
        return {"ok": False, "error": f"未知工具：{name}"}
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "工具参数必须是 JSON 对象"}

    try:
        return func(**arguments)
    except TypeError as exc:
        return {"ok": False, "error": f"工具参数不正确：{exc}"}
    except Exception as exc:
        return {"ok": False, "error": f"工具执行失败：{exc}"}
