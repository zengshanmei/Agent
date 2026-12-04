import json

order = {
    "order_id": "1001",
    "status": "paid",
    "amount": 199,
    "refunded": False,
    "customer":"小明"
}
json_text = json.dumps(order, ensure_ascii=False)
new_order = json.loads(json_text)
print(new_order["customer"])
print(new_order["amount"])
if new_order["status"]=="paid" and new_order["refunded"]==False:
    print("订单符合初步退款条件")
else:
    print("订单不符合初步退款条件")