import sys
from pathlib import Path

# 把项目根目录加入模块搜索路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from ecommerce_agent.llm_client import call_llm

messages = [
    {"role": "system", "content": "你是一个简洁的助手，回答不超过 30 字。"},
    {"role": "user", "content": "我叫小明，请记住我的名字。"}
]

# 第一轮
answer1 = call_llm(messages)
print("模型：", answer1)

# 把模型的回答也存进历史（关键步骤！）
messages.append({"role": "assistant", "content": answer1})

# 第二轮：追加新问题
messages.append({"role": "user", "content": "我叫什么名字？"})

answer2 = call_llm(messages)
print("模型：", answer2)
messages.append({"role": "assistant", "content": answer2})

# 看看现在的历史长什么样
print("\n完整对话历史：")
for msg in messages:
    print(f"  [{msg['role']}] {msg['content']}")
    #用 f-string 逐条打印
    #遍历messages