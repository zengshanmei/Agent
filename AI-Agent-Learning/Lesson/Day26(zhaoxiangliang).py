vocab = ["订单", "金额", "多少", "退款", "退货", "发货"]
## 对词表里每个词，数它在 text 里出现几次
def embed(text):
    return [text.count(w) for w in vocab]

sentences = [
    "订单 1002 的金额是 299",
    "订单 1003 多少钱",
    "我要申请退款退货",
    "请问这笔订单能退款吗",
]

for s in sentences:
    print(s, "->", embed(s))

print("今天天气真好 ->", embed("今天天气真好"))