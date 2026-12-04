#Day 28｜余弦相似度：从库里挑出最像的 3 块
#拿向量①，挨个和向量②（24 块里的每一块）比一遍，一共算 24 次，取分数最高的 3 块。
#相似度 = 点积 ÷ (向量①的长度 × 向量②的长度)
#eg:问题向量: {'怎么': 2.6094, '防止': 1, '模型': 1.821, '幻觉': 3.5257}
#   长度 = √(2.6094² + 1² + 1.821² + 3.5257²) = √(6.81 + 1 + 3.32 + 12.43) = √23.56 ≈ 4.854
#   点积：两个向量公共词的权重相乘再相加
#用户问题 "怎么防止大模型幻觉"
#    ↓ to_vector（现场算）
#问题向量 ① {'怎么':..., '幻觉':3.5257}
#    ↓ 挨个和 24 块比
#    ↓ 每块算: 公共词乘积之和 ÷ (①长度 × ②长度)
#    ↓
#[第18块 0.219, 第3块 0.051, 第1块 0.050, 第0块 0, ...]
#    ↓ 排序取前 
#最相关的 3 块 → 把它们的 text 拼进 prompt → 调模型回答
import json
import math
from pathlib import Path
from collections import Counter

import jieba #中文分词

ROOT = Path(__file__).parent.parent
store = json.loads((ROOT / "ecommerce_agent" / "knowledge_base.json").read_text(encoding="utf-8"))
idf = store["idf"] #取出已知资料的稀有度表，变成向量(字典)
chunks = store["chunks"] #取出 24 块资料的列表，每块是`{"id", "text", "vector"}`

STOP = set("什么 怎么 为什么 如何 哪些 哪里 多少 时候 可以 需要 一下".split())

#分词函数
def cut(t):
    return [w.lower() for w in jieba.lcut(t) if len(w.strip()) > 1 and w not in STOP ]

#把词列表变成向量(字典)
#words是一个词表
def to_vector(words):
    cnt = Counter(words)
    return {w: round(cnt[w] * idf.get[w], 4) for w in cnt}
#对每个词算`TF × IDF`
#cnt[w]是w这个词表里的词在本块（用户的问题）出现的次数
#idf.get(w, 1.0)= 去idf表里查这个词的稀有度；查不到返回默认 1.0
#`round(..., 4)` = 保留 4 位小数
#输出 ：问题向量`{'怎么': 2.6094, '防止': 1.0, '模型': 1.821, '幻觉': 3.5257}`

#`cosine_sim` 核心，算两个向量的相似度
#a,b是俩个向量，都是字典
#eg: a = {'怎么': 2.6094, '防止': 1.0, '模型': 1.821, '幻觉': 3.5257}
#    a['怎么']=2.6094
def cosine_sim(a, b):  
    common = set(a) & set(b)  # &=集合的"交集"运算，取 两个集合都有的元素
    dot = sum(a[w] * b[w] for w in common)  #w是某一个共公词，a[w]和b[w]分别表示这个词(w)的权重
    #`a[w]` ×`b[w]` （问题权重 × 资料权重）
    #sum相加，求点积
    la = math.sqrt(sum(v * v for v in a.values())) #a向量的长度
    lb = math.sqrt(sum(v * v for v in b.values()))
    if la == 0 or lb == 0:
        return 0.0
    return dot / (la * lb) #返回余弦相似度


问题 = "怎么防止大模型幻觉"
q_vec = to_vector(cut(问题))
#q_vec最后变成一个向量字典
#a = {'怎么': 2.6094, '防止': 1.0, '模型': 1.821, '幻觉': 3.5257}

results = []
for c in chunks:
    score = cosine_sim(q_vec, c["vector"]) #要找出相似度最高的三个块
    results.append((score, c["id"], c["text"]))
    #把结果存成一个 三元组`(分数, 块编号, 原文)`
    #results是24个元组的列表,顺序就是块的原始顺序(0到23)

#按相似度从高到低排序
#`reverse=True` ： 降序 （从大到小）
results.sort(key=lambda x: x[0], reverse=True)

print(f"问题: {问题}")
print(f"问题向量: {q_vec}")
print()
print("=== Top 3 最相关 ===")
for rank, (score, cid, text) in enumerate(results[:3], 1):
    print(f"第{rank}名  块#{cid}  相似度={round(score, 5)}")
    print(f"  内容: {text[:80].replace(chr(10), ' ')}...")

#results[:3] = 取排序后 前 3 个 （切片，你学过）
#enumerate(..., 1) = 一边遍历一边给编号，编号从 1 开始（不是默认的 0），这样打印"第1名"而不是"第0名"
#rank, (score, cid, text) = 解包：`rank` 是名次，括号里把元组拆成三个变量


#问题字符串 (第32行)
#  │ cut 分词 (第33行)
#  ▼
#词列表 ['怎么','防止','模型','幻觉']
#  │ to_vector + idf (第33行)
#  ▼
#问题向量 q_vec (4 维)
#  │  和 24 块各自的 vector 挨个 cosine_sim (第36-38行)
#  ▼
#results: 24 个 (分数, 块号, 原文)
#  │ sort 降序 (第40行)
#  ▼
#取前 3 打印 (第46-48行)