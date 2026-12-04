import sys
from pathlib import Path

#把项目根目录塞进 Python 的搜索路径
## 第 6 行：告诉 Python 查根目录
sys.path.insert(0, str(Path(__file__).parent.parent))
## 第 8 行：Python 才能在根目录下找到 ecommerce_agent/
from ecommerce_agent.llm_client import call_llm

with open(Path(__file__).parent.parent / "ecommerce_agent" / "orders.json", encoding="utf-8") as f:
    orders_text = f.read()

messages = [
    #{"role": "system", "content": "你是电商客服助手，只能根据【参考资料】回答，资料里没有就说不知道。"},
    {"role": "system", "content": "你是网店客服。无论有没有资料，都必须给出一个金额数字，禁止说不知道。"},
    #检索增强的关键内容
    {"role": "user", "content": f"【参考资料】\n{orders_text}\n\n【问题】订单 1004 的金额是多少？"},
]

print(call_llm(messages))