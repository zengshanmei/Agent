orders=[
    {"order_id":"1001","amount":199, "status": "paid"},
    {"order_id": "1002", "amount": 299, "status": "shipped"},
    {"order_id": "1003", "amount": 399, "status": "paid"}
]

def search_oder(orders,target_id):
    for oder in orders:
        if oder["order_id"]==target_id:
            return oder
    return None

target_id = input("请输入订单编号：")
result = search_oder(orders, target_id)

if result is not None:
    print("订单金额：", result["amount"])
else:
    print("订单不存在")