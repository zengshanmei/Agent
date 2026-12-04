import json
from pathlib import Path

def search_order(orders, target_id):
    target_id = target_id.strip()      # 先清理，只调用一次

    if not target_id:                  # 空字符串是"假值"，not "" 为 True
        #print("订单编号不能为空")
        return None


    #订单号不为空，可以正常查询订单
    #print("开始查询订单")，search_order()是工具，不负责跟用户对话

    for order in orders:
        if order["order_id"] == target_id:
            return order

    return None

def load_orders():
    # __file__ 是当前 .py 文件的路径
    # parent 取它所在的文件夹（即 ecommerce_agent/）
    
    orders_path = Path(__file__).parent / "orders.json"
    try:
        with open(orders_path, "r", encoding="utf-8") as file:
            orders = json.load(file)
    except FileNotFoundError:
        print("订单文件不存在", orders_path)   # 顺便打印实际路径，方便排查
        return None
    except json.JSONDecodeError:
        print("JSON 文件格式错误")
        return None
    return orders

if __name__ == "__main__":
    print("我是 order_tools.py，我正在独立运行")