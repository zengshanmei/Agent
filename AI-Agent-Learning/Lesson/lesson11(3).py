orders = [
    {"order_id": "1001", "amount": 199, "status": "paid"},
    {"order_id": "1002", "amount": 299, "status": "shipped"},
    {"order_id": "1003", "amount": 399, "status": "paid"}
]

target_id = input("请输入订单编号：")
found = False

for order in orders:
    if order["order_id"] == target_id:
        print("找到订单：", order["order_id"])
        print("订单金额：", order["amount"])
        print("订单状态：", order["status"])
        found = True
        break

if not found:
    print("订单不存在")