##算资料向量权重，并存储向量
import json
import math
from collections import Counter
from pathlib import Path
#分词器`jieba` 是第三方库
#它把`怎么防止大模型说假话` 
# 切成了`['怎么', '防止', '大', '模型', '说', '假话']`
import jieba

ROOT = Path(__file__).parent.parent
text = (ROOT / "学习备忘录" / "2.txt").read_text(encoding="utf-8")

#资料分块
chunk_size, overlap = 300, 50
#range(起点, 终点, 步长) 依次取 0,250,500...
#i就是每一块的起点索引值
#text[i:i + chunk_size]就是每一个块的具体内容
chunks = [text[i:i + chunk_size] for i in range(0, len(text), chunk_size - overlap)]
#while start < len(text):
#    chunks.append(text[start:start + chunk_size])
#    start += step

#分词函数
#jieba.lcut(t)分词
#len(w.strip()) > 1，再过滤 len > 1  的词
#[ w.lower()   for w in jieba.lcut(t)   if len(w.strip()) > 1 ]
#  └─①做什么─┘  └────②从哪来────┘       └────③筛谁────┘
#这个函数把一段文字，变成一串"干净的词
def cut(t):
    return [w.lower() for w in jieba.lcut(t) if len(w.strip()) > 1]

#把每一块分词,变成词列表
docs = [cut(c) for c in chunks]
N = len(docs)

#给词表里每个词打一个"稀有度分数"（IDF）
# 这个词越稀有，分数越高；越常见，分数越低。
#TF-IDF 给每个词打一个"重要性分数"，由两部分相乘：
#- TF（词频） ：这个词在这一块里出现几次 → 出现越多越重要。
#- IDF（逆文档频率） ：这个词在多少块里出现过 → 越常见越不值钱 。
df = Counter() #数每个词出现几次,Counter是Python自带的计数器，
#遍历整个资料的每一个词列表，数"每个词出现在多少块"
#df是一个Counter（计数器）。它的update方法做的事：
#把参数里的每一个元素,在计数里加 1
for d in docs:
    df.update(set(d)) #set()就是去重，一块里无论出现几次，只贡献 1
idf = {w: round(math.log((N + 1) / (c + 1)) + 1, 4) for w, c in df.items()}
#对df里每个(词 w,块数 c),算出分数,存成{词: 分数}
#c(就是df)=这个词出现在几块,N=总块数=24
#round(..., 4)保留4位小数

#注意区分idf里面对应的权重和vector里面对应的权重是不一样的
#一个是全局（固定不变），一个是针对块内的
#vector=这块的 TF(这块里这个词出现的次数) × 全局 idf
#idf=log((N + 1) / (c + 1)) + 1      N是全文的总块数，c是这个词出现在几块

#to_vector把"词列表"变成"词→权重"的字典
#Counter负责数频,乘以 IDF 就是最终权重。
#输入words= 一个词列表
#输出=一个字典,{词:权重}（这个权重是一块内的权重，因为这个不像上面的函数，有循环，遍历整个资料）
def to_vector(words):
    #Counter(words)并不需要"知道你要查哪个词"
    #它一次就把所有词都数完了 ，存成一张表。
    cnt = Counter(words) #把一块内所有的词，出现的次数都记录下来
    return {w: round(cnt[w] * idf[w], 4) for w in cnt}
    #                  └TF┘   └IDF┘
store = {
    "dim": len(idf),    #词表维度，告诉后面的人/程序：这个向量空间有多大
    "idf": idf,         ## 553 个词的稀有度
    "chunks": [         #c是每块的原文300字
        {"id": i, "text": c, "vector": to_vector(d)}
        for i, (c, d) in enumerate(zip(chunks, docs))
    ],
}
#`zip(chunks, docs)` —— 拉链
#`enumerate(...)` —— 加编号\
#### for i, (c, d) in ... —— 解包
#把`(0, ("原文", [词...]))` 拆成三个变量：
#- `i` = 0（编号）
#- `c` = "第0块原文"（ c hunk 原文）
#- `d` = ["ai","agent",...]（ d oc 词列表）


#out = D:\AI\AI-Agent-Learning\ecommerce_agent\knowledge_base.json
out = ROOT / "ecommerce_agent" / "knowledge_base.json"
out.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")

print("块数:", len(store["chunks"]), "| 词表大小:", store["dim"], "| 文件:", out.stat().st_size, "字节")
#层级          范围          "学习"的次数       对应代码                用途 
# ① 块内  第 0 块那 300 字       3          Counter(docs[0])            TF 
# ② 全文  整篇 5951 字          11          text.count("学习")          一般不用 
# ③ 块数  24 块里几块有          7          df["学习"]                   DF → IDF
                                          #df.update(set(d))