#问题
# │ 分词 + 查 idf
# ▼
#问题向量
# │ 与 24 块逐一算余弦
# ▼
#Top-3 原文
# │ 拼成【资料】段落(Day24)
# ▼
#messages = [system 规则, user 资料+问题]
# │ call_llm(temperature=0.2)
# ▼
#答案 + [来源: 资料N]

import json
import math
import sys
from collections import Counter
from pathlib import Path

import jieba

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from ecommerce_agent.llm_client import call_llm

#导入资料
store = json.loads((ROOT / "ecommerce_agent" / "knowledge_base.json").read_text(encoding="utf-8"))
idf = store["idf"]
chunks = store["chunks"]

STOP = set("什么 怎么 为什么 如何 哪些 哪里 多少 时候 可以 需要 一下".split())

#给问题分词的函数
def cut(t):
    return [w.lower() for w in jieba.lcut(t) if len(w.strip()) > 1 and w not in STOP]

#计算问题中每一个词的权重，并且拼成向量（字典）
def to_vector(words):
    cnt = Counter(words)
    return {w: round(cnt[w] * idf[w], 4) for w in cnt if w in idf}

#计算问题向量与资料中每一个块向量的余弦相似度，并且取前三个相似度最大的块的资料
def cosine_sim(a, b):
    common = set(a) & set(b)
    dot = sum(a[w] * b[w] for w in common)
    la = math.sqrt(sum(v * v for v in a.values()))
    lb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (la * lb) if la and lb else 0.0

#把问题向量和k个资料向量拼起来，组成k个元组，(分数, 块)
def search(question, k=3):
  
    qv = to_vector(cut(question))
    ranked = sorted(((cosine_sim(qv, c["vector"]), c) for c in chunks), key=lambda x: -x[0]) #降序排序
    ##                   └────── 第 1 项 ──────┘   └2┘
    return ranked[:k] #→ 取前 3 个（切片）

#`for c in chunks:元素本身（整个字典）
# for i, c in enumerate(chunks):序号 + 元素

#设置最小的相似度，如果低于，那就按照没找到资料回答，不可以编造
def ask(question, k=3, min_score=0.05):
    hits = search(question, k)
    if hits[0][0] < min_score:
       #    ↑  ↑
       #    │  └─ 元组第 1 项 = 分数
       #    └──── 列表第 1 项 = 分数最高的那块
        return f"知识库里没有找到相关内容（最高相似度 {hits[0][0]:.4f}）", hits
    #:.4f= 格式化，保留 4 位小数
    #返回的是元组`(字符串, hits)`


#用 两个换行 把 3 段连起来。`join` 的用法：`分隔符.join(列表)`
#把 Top-3 拼成一段资料文本hits（增强）
#`(s, c)` = 再拆一层 →`s` 是分数，c是块字典
    context = "\n\n".join(f"[资料{i}] {c['text']}" for i, (s, c) in enumerate(hits, 1))
    messages = [
        {"role": "system", "content": (
            "你是学习助手。只能依据【资料】回答，禁止使用资料以外的知识。"
            "如果资料不足以回答，只回答：资料里没有相关内容，不要标注来源。"
            "只标注真正支撑答案的资料编号，不要罗列全部资料。"
        )},
        {"role": "user", "content": f"【资料】\n{context}\n\n【问题】{question}"},
    ]
    return call_llm(messages, temperature=0.2), hits
#返回的是`("答案文本", [(分数, 块), (分数, 块), (分数, 块)])`


#批量测试 4 个问题
#第 1 道 min_score  → 省钱的粗筛（明显不相关的不调模型）
#第 2 道 prompt     → 兜底的细筛（词面像但内容不够的，让模型自己判断）
for q in ["429 是什么错误", "messages 为什么是列表", "退款多久到账", "今天食堂吃什么","Day 30 学什么新工具"]:
    print("\n" + "=" * 55) #做分隔线
    print("问题:", q)
    ans, hits = ask(q)#ask(q)是一个元组，里面有两个元素(答案文本, hits)
    for s, c in hits:
        print(f"  {s:.4f}  块#{c['id']}  {c['text'][:35]!r}") #打印每块的分数(保留4位小数）、编号、前 35 字预览。
    print("回答:", ans)
    #`!r` → 用`repr()` 打印， 会保留引号和转义符