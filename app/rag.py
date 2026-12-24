# search in the site safety rules (same approach as my rag-assistant project:
# sentence-transformers embeddings + FAISS), files are read from data/rules/
# without torch installed (small demo server) it falls back to a keyword search

import hashlib
import json
import re

import numpy as np

from app.config import INDEX_DIR, RULES_DIR

EMBED_MODEL = "all-MiniLM-L6-v2"
INDEX_PATH = INDEX_DIR / "rules.faiss"
META_PATH = INDEX_DIR / "rules.json"

_model = None
_index = None
_chunks = None


def _embed(texts):
    # same model as sentence-transformers' all-MiniLM-L6-v2 (mean pooling + normalize),
    # loaded with transformers only, which keeps the install small
    global _model
    import torch

    if _model is None:
        from transformers import AutoModel, AutoTokenizer

        name = f"sentence-transformers/{EMBED_MODEL}"
        _model = (AutoTokenizer.from_pretrained(name), AutoModel.from_pretrained(name).eval())
    tokenizer, model = _model
    batch = tokenizer(texts, padding=True, truncation=True, max_length=256, return_tensors="pt")
    with torch.no_grad():
        tokens = model(**batch).last_hidden_state
    mask = batch["attention_mask"].unsqueeze(-1).float()
    vectors = (tokens * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
    vectors = torch.nn.functional.normalize(vectors, dim=1)
    return vectors.numpy().astype("float32")


def read_file(path):
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    return path.read_text(encoding="utf-8")


def split_markdown(text, source, max_chars=700):
    # one chunk per numbered rule, with its section title, so the agent can cite "rule 3.1"
    chunks = []
    section = ""
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        if block.startswith("#"):
            section = block.lstrip("#").strip()
            continue
        for start in range(0, len(block), max_chars):
            chunks.append({"source": source, "section": section, "text": block[start:start + max_chars]})
    return chunks


def rule_files():
    return sorted(p for p in RULES_DIR.glob("*") if p.suffix.lower() in {".md", ".txt", ".pdf"})


def _fingerprint(files):
    h = hashlib.sha1()
    for p in files:
        h.update(p.name.encode())
        h.update(str(p.stat().st_mtime_ns).encode())
    return h.hexdigest()


def build_index(force=False):
    import faiss

    global _index, _chunks
    files = rule_files()
    fingerprint = _fingerprint(files)

    if not force and INDEX_PATH.exists() and META_PATH.exists():
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
        if meta.get("fingerprint") == fingerprint:
            _index, _chunks = faiss.read_index(str(INDEX_PATH)), meta["chunks"]
            return len(_chunks)

    chunks = []
    for path in files:
        chunks += split_markdown(read_file(path), path.name)

    index = faiss.IndexFlatIP(384)  # vectors are normalized, so inner product = cosine
    if chunks:
        index.add(_embed([f"{c['section']}: {c['text']}" for c in chunks]))
    faiss.write_index(index, str(INDEX_PATH))
    META_PATH.write_text(json.dumps({"fingerprint": fingerprint, "chunks": chunks}), encoding="utf-8")
    _index, _chunks = index, chunks
    return len(chunks)


def _words(text):
    return re.findall(r"[a-zà-ÿ0-9]+", text.lower())


def keyword_search(query, top_k=3):
    # light fallback for small servers without torch: TF-IDF on words
    chunks = [c for path in rule_files() for c in split_markdown(read_file(path), path.name)]
    if not chunks:
        return []
    docs = [_words(f"{c['section']} {c['text']}") for c in chunks]
    df = {}
    for doc in docs:
        for w in set(doc):
            df[w] = df.get(w, 0) + 1
    q = set(_words(query))
    scores = []
    for doc in docs:
        n = len(doc) or 1
        scores.append(sum(doc.count(w) / n * np.log(1 + len(docs) / df[w]) for w in q if w in df))
    best = np.argsort(scores)[::-1][:top_k]
    return [{**chunks[i], "score": round(float(scores[i]), 3)} for i in best if scores[i] > 0]


def search_rules(query, top_k=3):
    try:
        import faiss  # noqa: F401
        import torch  # noqa: F401
    except ImportError:
        return keyword_search(query, top_k)
    if _index is None:
        build_index()
    if not _chunks:
        return []
    scores, ids = _index.search(_embed([query]), min(top_k, len(_chunks)))
    return [{**_chunks[i], "score": round(float(s), 3)} for s, i in zip(scores[0], ids[0]) if i != -1]
