import json

# 在这里定义 search_order() 函数
def search_order(orders,target_id):
    for order in orders:
        if order["order_id"]==target_id:
             return order
    return None

try:
    with open(
        r"D:\AI\AI-Agent-Learning\notes\orders.json",
        "r",
        encoding="utf-8"
    ) as file:
        orders = json.load(file)
except FileNotFoundError:
    print("订单文件不存在")
except json.JSONDecodeError:
    print("JSON 文件格式错误")

else:
        
    # 在这里接收用户输入

    target_id = input("请输入订单编号：")

    # 在这里调用函数，并判断查询结果
    result=search_order(orders,target_id)
    if result is not None:
        print("订单金额：", result["amount"])
        print("订单状态：", result["status"])
    else:
        print("订单不存在")