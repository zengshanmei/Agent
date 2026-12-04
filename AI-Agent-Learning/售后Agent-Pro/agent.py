"""Agent 执行循环：模型决策 -> 执行工具 -> 回填结果 -> 生成回答。

run_agent_stream 以生成器形式逐条产出事件，供服务端转成 SSE：
- status     阶段提示
- tool_start 工具开始执行
- tool_end   工具执行完成（含中文摘要，前端可渲染卡片）
- answer     最终回答
- error      异常提示
"""

import json

from llm_client import call_llm_raw
from tools import TOOL_LABELS, TOOL_SCHEMAS, call_tool

MAX_ROUNDS = 6
MAX_TOKENS = 800

SYSTEM_PROMPT = """你是电商平台「安心购」的售后客服助手小安，可以调用工具完成订单查询、政策检索、退款申请和进度查询。

必须遵守：
1. 用户询问订单金额或状态时，先调用 search_order，只依据工具返回结果回答，禁止编造。
2. 订单状态会实时变化，同一会话里用户再次询问时也必须重新调用 search_order，不能沿用历史结论。
3. 涉及退款规则、到账时间、运费、退货条件时，先调用 search_policy，只依据检索到的政策回答。
4. 提交退款前必须同时确认订单号和退款原因；缺少任何一项就先用中文向用户询问，不要调用 create_refund。
5. 用户询问退款进度时调用 get_refund_status。
6. 工具返回 ok=false 时，把中文错误原因转述给用户，不要重复调用同一个失败工具。
7. 回答使用简洁中文，语气友好专业，不展示工具调用细节，不编造政策或订单信息。
8. 不要承诺工具结果之外的处理结果或赔付方案。"""


def _summarize(tool: str, result: dict) -> str:
    """把工具结果压缩成一句中文，用于前端工具进度条。"""
    if not result.get("ok"):
        return result.get("error") or "执行失败"

    if tool == "search_order":
        order = result.get("order") or {}
        return f"订单 {order.get('order_id')}：{order.get('status_text')}，¥{order.get('amount')}"
    if tool == "search_policy":
        if not result.get("found"):
            return "未命中相关政策条款"
        return f"检索到 {len(result.get('results') or [])} 条相关政策"
    if tool == "create_refund":
        refund = result.get("refund") or {}
        return f"退款申请已提交，当前状态：{refund.get('status_text', '待审核')}"
    if tool == "get_refund_status":
        if not result.get("has_request"):
            return "暂无退款申请"
        return f"退款状态：{(result.get('refund') or {}).get('status_text', '未知')}"
    return "执行完成"


def run_agent_stream(user_text: str, history: list[dict] | None = None):
    """运行 Agent 并逐条 yield 事件；异常统一转成 error 事件。"""
    text = str(user_text or "").strip()
    if not text:
        yield {"type": "answer", "content": "请输入您的问题。"}
        return

    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in history or []:
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": text})

    yield {"type": "status", "message": "正在理解您的问题…"}

    for _round in range(1, MAX_ROUNDS + 1):
        message = call_llm_raw(
            messages,
            tools=TOOL_SCHEMAS,
            temperature=0.2,
            max_tokens=MAX_TOKENS,
        )
        if message is None:
            yield {"type": "error", "message": "模型服务暂时不可用，请稍后重试。"}
            return

        tool_calls = message.get("tool_calls") or []
        content = (message.get("content") or "").strip()

        if not tool_calls:
            yield {
                "type": "answer",
                "content": content or "抱歉，我暂时没有生成有效回答，请换一种说法试试。",
            }
            return

        messages.append(
            {
                "role": "assistant",
                "content": message.get("content"),
                "tool_calls": tool_calls,
            }
        )

        for call in tool_calls:
            function = call.get("function") or {}
            name = function.get("name") or ""
            raw_args = function.get("arguments") or "{}"

            parse_error = None
            if isinstance(raw_args, dict):
                args = raw_args
            else:
                try:
                    args = json.loads(raw_args)
                except (json.JSONDecodeError, TypeError):
                    args = {}
                    parse_error = "工具参数不是合法 JSON"

            yield {
                "type": "tool_start",
                "tool": name,
                "label": TOOL_LABELS.get(name, name),
                "args": args,
            }

            if parse_error:
                result = {"ok": False, "error": parse_error}
            else:
                result = call_tool(name, args)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

            yield {
                "type": "tool_end",
                "tool": name,
                "label": TOOL_LABELS.get(name, name),
                "ok": bool(result.get("ok")),
                "summary": _summarize(name, result),
                "result": result,
            }

    yield {"type": "error", "message": "工具调用次数过多，已停止，请稍后重试。"}
