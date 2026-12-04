import json

order = {
    "order_id": "1001",
    "status": "paid",
    "amount": 199,
    "refunded": False,
    "customer": "小明",
    "product": "机械键盘"
}

# 将订单保存到 JSON 文件
with open("customer_orders.json", "w", encoding="utf-8") as file:
    json.dump(order, file, ensure_ascii=False, indent=4)

# 从 JSON 文件中读取订单
with open("customer_orders.json", "r", encoding="utf-8") as file:
    saved_order = json.load(file)

print(saved_order["customer"])
print(saved_order["amount"])
print(saved_order["order_id"])