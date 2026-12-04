"""售后Agent-Pro 验收脚本：数据层、工具、实时事件、Web API、真实对话。

运行方式：
    .venv\\Scripts\\python.exe 售后Agent-Pro\\tests\\acceptance.py
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import requests

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
os.chdir(PROJECT_DIR)

import db  # noqa: E402
import simulator  # noqa: E402
import tools  # noqa: E402

BASE = "http://127.0.0.1:8765"
results: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    results.append((name, bool(condition), detail))
    print(("✅" if condition else "❌"), name, f"- {detail}" if detail else "")


def collect_sse(url: str, method: str = "GET", payload: dict | None = None, max_seconds: int = 30, stop_on_done: bool = False):
    """读取 SSE 流，返回事件列表。"""
    events: list[dict] = []
    current = "message"
    start = time.time()

    with requests.request(method, url, json=payload, stream=True, timeout=(5, max_seconds + 10)) as response:
        response.raise_for_status()
        for raw in response.iter_lines(decode_unicode=True):
            if time.time() - start > max_seconds:
                break
            line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
            line = (line or "").strip()
            if not line or line.startswith(":"):
                continue
            if line.startswith("event:"):
                current = line[6:].strip()
            elif line.startswith("data:"):
                try:
                    data = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
                events.append({"event": current, "data": data})
                if stop_on_done and (current == "done" or data.get("type") == "error"):
                    return events
    return events


def wait_for_server(deadline_seconds: int = 40) -> bool:
    start = time.time()
    while time.time() - start < deadline_seconds:
        try:
            response = requests.get(f"{BASE}/api/health", timeout=2)
            if response.status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(0.5)
    return False


def main() -> int:
    print("=" * 68)
    print("售后Agent-Pro 验收开始")
    print("=" * 68)

    # ---------------------------------------------------- 数据层
    info = db.init_db(reset=True)
    check("C1 数据库初始化并写入示例订单", info["orders"] >= 5, f"orders={info['orders']}")

    order = db.get_order("1001")
    check("C2 订单可查询", bool(order) and order["status"] == "paid", str(order))

    before_event = db.latest_event_id()
    simulator.tick()
    check(
        "C3 后台模拟器推进订单并写入事件",
        db.latest_event_id() > before_event,
        f"events {before_event} -> {db.latest_event_id()}",
    )

    db.update_order_status("1001", "shipped", source="test")
    during = tools.call_tool("search_order", {"order_id": "1001"})
    check(
        "C4 工具读取实时状态（无缓存）",
        during.get("ok") and during["order"]["status"] == "shipped",
        during.get("order", {}).get("status_text", ""),
    )

    missing = tools.call_tool("search_order", {"order_id": "9999"})
    check("C5 订单不存在时返回中文错误", missing.get("ok") is False and "不存在" in missing.get("error", ""))

    # ---------------------------------------------------- 退款流程
    refund = tools.call_tool("create_refund", {"order_id": "1002", "reason": "拍错了"})
    check("C6 提交退款申请", refund.get("ok") is True, str(refund.get("refund", {}).get("status_text", "")))

    duplicate = tools.call_tool("create_refund", {"order_id": "1002", "reason": "再试一次"})
    check("C7 拦截重复退款", duplicate.get("ok") is False, duplicate.get("error", ""))

    blocked = tools.call_tool("create_refund", {"order_id": "1003", "reason": "已完成订单"})
    check("C8 拦截不可退款状态", blocked.get("ok") is False, blocked.get("error", ""))

    refund_id = refund["refund"]["id"]
    status = tools.call_tool("get_refund_status", {"order_id": "1002"})
    check("C9 查询退款进度", status.get("ok") and status["refund"]["status"] == "pending")

    decided = db.decide_refund(refund_id, "approved")
    check("C10 运营审核退款", decided.get("ok") is True, decided.get("refund", {}).get("status_text", ""))

    # ---------------------------------------------------- 政策检索
    policy_hit = tools.call_tool("search_policy", {"question": "退款多久能到账"})
    texts = " ".join(item["text"] for item in policy_hit.get("results", []))
    check("C11 政策检索命中到账时效", policy_hit.get("found") is True and "工作日" in texts)

    # ---------------------------------------------------- 启动服务
    env = os.environ.copy()
    env["SIMULATE_INTERVAL"] = "3600"  # 验收期间关闭自动模拟，避免干扰断言
    env["PYTHONIOENCODING"] = "utf-8"

    log_path = PROJECT_DIR / "tests" / "server.log"
    log_file = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", "8765", "--log-level", "warning"],
        cwd=PROJECT_DIR,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    try:
        if not wait_for_server():
            log_file.flush()
            print(log_path.read_text(encoding="utf-8", errors="ignore")[-2000:])
            check("C12 服务启动", False, "健康检查超时")
            return 1

        health = requests.get(f"{BASE}/api/health", timeout=5).json()
        check("C12 服务健康检查", health.get("ok") is True and health.get("simulator_running") is True)

        page = requests.get(f"{BASE}/", timeout=5).text
        check("C13 用户聊天页面可访问", "售后助手" in page and "/static/app.js" in page)

        admin_page = requests.get(f"{BASE}/admin", timeout=5).text
        check("C14 运营控制台可访问", "售后运营控制台" in admin_page)

        orders = requests.get(f"{BASE}/api/orders", timeout=5).json()
        check("C15 订单列表接口", orders.get("ok") and orders.get("count", 0) >= 5, f"count={orders.get('count')}")

        # 实时事件：先取最新 id，再手动模拟，随后从该 id 读取事件流
        stats = requests.get(f"{BASE}/api/stats", timeout=5).json()["stats"]
        last_id = stats["latest_event_id"]
        requests.post(f"{BASE}/api/admin/simulate", timeout=10)
        stream_events = collect_sse(f"{BASE}/api/events/stream?last_id={last_id}", max_seconds=8)
        order_events = [
            item for item in stream_events if item["data"].get("type") in {"order_created", "order_updated"}
        ]
        check("C16 SSE 实时推送订单变化", bool(order_events), f"收到 {len(order_events)} 条订单事件")

        # 后台改状态 -> 用户端立即读到
        patch = requests.patch(
            f"{BASE}/api/admin/orders/1001", json={"status": "completed"}, timeout=5
        )
        detail = requests.get(f"{BASE}/api/orders/1001", timeout=5).json()
        check(
            "C17 运营改状态后用户端立即生效",
            patch.status_code == 200 and detail["order"]["status"] == "completed",
            detail.get("order", {}).get("status_text", ""),
        )

        # 退款事件：新建一笔待审核退款，再审核，SSE 应收到 refund_updated
        created = db.create_refund_request("1004", "验收测试退款")
        last_id = db.latest_event_id()
        decide = requests.post(
            f"{BASE}/api/admin/refunds/{created['refund']['id']}/decide",
            json={"status": "rejected"},
            timeout=5,
        )
        refund_events = collect_sse(f"{BASE}/api/events/stream?last_id={last_id}", max_seconds=8)
        check(
            "C18 退款审核实时推送",
            decide.status_code == 200
            and any(item["data"].get("type") == "refund_updated" for item in refund_events),
        )

        # ---------------------------------------------------- 真实对话
        chat_events = collect_sse(
            f"{BASE}/api/chat",
            method="POST",
            payload={
                "session_id": "acceptance-session",
                "message": "帮我查一下订单 1001 现在是什么状态？",
            },
            max_seconds=90,
            stop_on_done=True,
        )
        tools_used = [item["data"] for item in chat_events if item["event"] == "tool_end"]
        answers = [item["data"] for item in chat_events if item["event"] == "answer"]
        search_result = next((item for item in tools_used if item["tool"] == "search_order"), None)

        check(
            "C19 对话调用 search_order",
            search_result is not None and search_result.get("ok") is True,
            search_result.get("summary", "") if search_result else "未调用",
        )
        check(
            "C20 Agent 使用最新订单状态作答",
            bool(search_result)
            and (search_result.get("result", {}).get("order") or {}).get("status") == "completed",
            (search_result or {}).get("summary", ""),
        )
        check("C21 返回中文回答", bool(answers) and len(answers[0].get("content", "")) >= 5,
              (answers[0].get("content", "")[:60] if answers else "无回答"))

        print("-" * 68)
        if answers:
            print("对话回答：", answers[0].get("content", "")[:300])
        print("-" * 68)

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_file.close()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n验收结果：{passed}/{total} 通过")
    if passed != total:
        print("未通过项：")
        for name, ok, detail in results:
            if not ok:
                print(f"  - {name} {detail}")
        return 1
    print("全部通过 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
