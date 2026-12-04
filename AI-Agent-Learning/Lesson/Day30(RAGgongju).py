"""本地笔记知识库 RAG 模块。

对外提供两个函数：
    search(question, k=3)             -> 只检索，不调模型
    answer(question, k=3, min_score=0.05) -> 检索 + 调模型 + 带来源回答
    search_knowledge(question)        -> 工具版，返回纯文本，不抛异常

命令行（必须在项目根目录运行）：
    python -m ecommerce_agent.rag "429 是什么错误"
"""
#把`Lesson/Day29(RAG).py` 从"自己跑的脚本"改成"别人能调用的模块
#从脚本到工具：让别人能 import 你的 RAG

import json
import math
from collections import Counter
from pathlib import Path

import jieba

from ecommerce_agent.llm_client import call_llm

INDEX_PATH = Path(__file__).resolve().parent / "knowledge_base.json"
STOP = set("什么 怎么 为什么 如何 哪些 哪里 多少 时候 可以 需要 一下".split())

_index_cache = None


def load_index(path=INDEX_PATH):
    """读取索引并缓存。文件缺失或损坏时给出可操作的提示。"""
    global _index_cache
    if _index_cache is not None:
        return _index_cache

    path = Path(path)
    if not path.exists():
        raise RuntimeError(f"索引文件不存在：{path}，请先运行建索引脚本")

    try:
        _index_cache = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"索引文件格式损坏：{path}，请重新生成") from exc
    return _index_cache


def reload_index(path=INDEX_PATH):
    """清空缓存后重新读取，供重建索引后调用。"""
    global _index_cache
    _index_cache = None
    return load_index(path)


def _cut(text):
    return [w.lower() for w in jieba.lcut(text) if len(w.strip()) > 1 and w not in STOP]


def _to_vector(words, idf):
    cnt = Counter(words)
    return {w: round(cnt[w] * idf[w], 4) for w in cnt if w in idf}


def _cosine(a, b):
    common = set(a) & set(b)
    dot = sum(a[w] * b[w] for w in common)
    la = math.sqrt(sum(v * v for v in a.values()))
    lb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (la * lb) if la and lb else 0.0


def search(question, k=3):
    """返回按相似度降序的命中块：[{"id", "text", "score"}, ...]。"""
    if k <= 0:
        raise ValueError("k 必须大于 0")
    question = (question or "").strip()
    if not question:
        return []

    store = load_index()
    qv = _to_vector(_cut(question), store["idf"])
    if not qv:
        return []

    ranked = sorted(
        ((_cosine(qv, c["vector"]), c) for c in store["chunks"]),
        key=lambda x: -x[0],
    )
    return [
        {"id": c["id"], "text": c["text"], "score": round(score, 4)}
        for score, c in ranked[:k]
    ]


def answer(question, k=3, min_score=0.05):
    """检索并生成回答。返回 {"answer", "refused", "top_score", "sources"}。"""
    question = (question or "").strip()
    if not question:
        return {
            "answer": "问题不能为空。",
            "refused": True,
            "top_score": 0.0,
            "sources": [],
        }

    hits = search(question, k)
    top_score = hits[0]["score"] if hits else 0.0

    if not hits or top_score < min_score:
        return {
            "answer": "知识库里没有找到相关内容。",
            "refused": True,
            "top_score": top_score,
            "sources": [],
        }

    context = "\n\n".join(f"[资料{i}] {h['text']}" for i, h in enumerate(hits, 1))
    messages = [
        {
            "role": "system",
            "content": (
                "你是学习助手。只能依据【资料】回答，禁止使用资料以外的知识。"
                "如果资料不足以回答，只回答：资料里没有相关内容，不要标注来源。"
                "回答末尾必须用 [来源: 资料N] 的格式标注依据，只标注真正用到的资料。"
            ),
        },
        {"role": "user", "content": f"【资料】\n{context}\n\n【问题】{question}"},
    ]

    text = call_llm(messages, temperature=0.2)
    if not text:
        return {
            "answer": "模型调用失败，请稍后重试。",
            "refused": True,
            "top_score": top_score,
            "sources": hits,
        }

    refused = "资料里没有相关内容" in text
    if refused:
        text = "资料里没有相关内容。"

    return {
        "answer": text,
        "refused": refused,
        "top_score": top_score,
        "sources": [] if refused else hits,
    }


def search_knowledge(question):
    """工具版接口：返回纯文本，任何异常都转成可读提示，不向调用方抛出。"""
    try:
        result = answer(question)
    except Exception as exc:  # 工具层兜底，避免 Agent 主流程被打断
        return f"知识库检索失败：{exc}"

    if result["refused"]:
        return result["answer"]

    lines = [result["answer"]]
    lines.append("来源：")
    for i, hit in enumerate(result["sources"], 1):
        lines.append(f"  [资料{i}] 块#{hit['id']} 分数={hit['score']}")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys

    q = " ".join(sys.argv[1:]).strip()
    if not q:
        print("用法：python -m ecommerce_agent.rag \"你的问题\"")
    else:
        print(search_knowledge(q))
