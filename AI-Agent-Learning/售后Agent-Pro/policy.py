"""售后政策检索：jieba 分词 + TF-IDF + 余弦相似度，返回 top-3 片段。"""

import json
import math
from collections import Counter
from pathlib import Path

import jieba

PROJECT_DIR = Path(__file__).resolve().parent
DOCS_DIR = PROJECT_DIR / "data" / "policy_docs"
INDEX_PATH = PROJECT_DIR / "index" / "policy_kb.json"

CHUNK_SIZE = 300
OVERLAP = 50
TOP_K = 3
MIN_SCORE = 0.05
STOP_WORDS = set("什么 怎么 为什么 如何 哪些 哪里 多少 时候 可以 需要 一下".split())

_index_cache: dict | None = None


def _cut(text: str) -> list[str]:
    """jieba 分词并转小写，丢弃长度小于 2 的词。"""
    return [word.lower() for word in jieba.lcut(text) if len(word.strip()) > 1]


def build_index(
    docs_dir: str | Path = DOCS_DIR,
    out_path: str | Path = INDEX_PATH,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = OVERLAP,
) -> dict:
    """读取政策文档，按 300/50 切块并建立 TF-IDF 索引。"""
    docs_dir = Path(docs_dir)
    out_path = Path(out_path)

    if not docs_dir.exists() or not docs_dir.is_dir():
        raise RuntimeError(f"政策目录不存在：{docs_dir}")
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap 必须大于等于 0，且小于 chunk_size")

    files = sorted(
        (p for p in docs_dir.iterdir() if p.is_file() and p.suffix.lower() in {".txt", ".md"}),
        key=lambda p: p.name,
    )
    if not files:
        raise RuntimeError(f"政策目录中没有 .txt 或 .md 文件：{docs_dir}")

    step = chunk_size - overlap
    raw_chunks: list[tuple[str, str]] = []
    for file in files:
        text = file.read_text(encoding="utf-8")
        for start in range(0, len(text), step):
            piece = text[start:start + chunk_size]
            if piece.strip():
                raw_chunks.append((file.name, piece))
    if not raw_chunks:
        raise RuntimeError("政策内容为空，无法建立索引")

    docs = [_cut(text) for _, text in raw_chunks]
    total = len(docs)
    df: Counter = Counter()
    for words in docs:
        df.update(set(words))
    idf = {
        word: round(math.log((total + 1) / (count + 1)) + 1, 4)
        for word, count in df.items()
    }

    chunks: list[dict] = []
    for cid, ((source, text), words) in enumerate(zip(raw_chunks, docs)):
        counter = Counter(words)
        vector = {word: round(counter[word] * idf[word], 4) for word in counter}
        chunks.append({"id": cid, "source": source, "text": text, "vector": vector})

    index = {
        "version": 1,
        "dim": len(idf),
        "chunk_size": chunk_size,
        "overlap": overlap,
        "idf": idf,
        "chunks": chunks,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")

    global _index_cache
    _index_cache = None
    return {"files": len(files), "chunks": len(chunks), "dim": len(idf), "path": str(out_path)}


def _get_index() -> dict:
    """懒加载索引；索引不存在时先构建。"""
    global _index_cache
    if _index_cache is not None:
        return _index_cache

    if not INDEX_PATH.exists():
        build_index()
    try:
        _index_cache = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError("政策索引损坏，请删除 index/policy_kb.json 后重试") from exc
    return _index_cache


def _query_vector(question: str) -> dict[str, float]:
    index = _get_index()
    words = [
        word
        for word in _cut(question.strip())
        if word not in STOP_WORDS and word in index["idf"]
    ]
    counter = Counter(words)
    return {word: round(counter[word] * index["idf"][word], 4) for word in counter}


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    common = set(a) & set(b)
    dot = sum(a[word] * b[word] for word in common)
    len_a = math.sqrt(sum(value * value for value in a.values()))
    len_b = math.sqrt(sum(value * value for value in b.values()))
    if len_a == 0 or len_b == 0:
        return 0.0
    return dot / (len_a * len_b)


def search_policy(question: str, k: int = TOP_K) -> list[dict]:
    """检索政策 top-k，返回 [{"id", "source", "text", "score"}]，分数降序。"""
    if k <= 0:
        raise ValueError("k 必须大于 0")

    text = str(question or "").strip()
    if not text:
        return []

    index = _get_index()
    q_vec = _query_vector(text)
    if not q_vec:
        return []

    scored = [
        {
            "id": chunk["id"],
            "source": chunk["source"],
            "text": chunk["text"],
            "score": round(_cosine(q_vec, chunk["vector"]), 4),
        }
        for chunk in index["chunks"]
    ]
    scored.sort(key=lambda item: (-item["score"], item["id"]))
    return [item for item in scored[:k] if item["score"] > 0]
