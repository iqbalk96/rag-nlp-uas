"""Pipeline RAG: load dokumen -> chunking -> embedding -> ChromaDB -> retrieval -> generasi (Ollama).

Kenapa ChromaDB (bukan file numpy / FAISS)?
1. Persisten: koleksi tersimpan di disk (index/chroma), tidak perlu dihitung ulang tiap start.
2. Menyimpan vektor + teks + metadata (sumber, halaman) dalam satu tempat, sehingga
   sitasi sumber tidak perlu dikelola manual.
3. Mendukung filter metadata (mis. hanya cari di satu peraturan) dan upsert/hapus
   per dokumen, jadi dokumen baru bisa ditambah tanpa membangun ulang semuanya.
4. Indeks HNSW bawaan: pencarian tetap cepat saat korpus membesar.
5. Embedded (tanpa server), mudah dipasang di Windows, dan memenuhi komponen
   "vector database" pada arsitektur RAG.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import requests

DATA_DIR = Path(__file__).parent / "data"
INDEX_DIR = Path(__file__).parent / "index" / "chroma"
COLLECTION = "dokumen"
EMBED_MODEL = "intfloat/multilingual-e5-small"  # mendukung Bahasa Indonesia
LLM_MODEL = "aisingapore/Gemma-SEA-LION-v4.5-E2B-IT"
OLLAMA_URL = "http://localhost:11434"

SYSTEM_PROMPT = (
    "Kamu adalah asisten yang menjawab pertanyaan HANYA berdasarkan konteks yang diberikan. "
    "Jawab dalam bahasa yang sama dengan pertanyaan. Sebutkan sumber dengan format [n]. "
    "Jika jawabannya tidak ada di konteks, katakan bahwa informasi tidak ditemukan "
    "dalam dokumen; jangan mengarang."
)


@dataclass
class Chunk:
    text: str
    source: str
    page: int | None = None


# ---------- 1. Load dokumen ----------
def load_documents(data_dir: Path = DATA_DIR) -> list[tuple[str, int | None, str]]:
    """Return list of (source, page, text)."""
    docs = []
    for path in sorted(data_dir.glob("**/*")):
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            from pypdf import PdfReader

            for i, page in enumerate(PdfReader(str(path)).pages, 1):
                docs.append((path.name, i, page.extract_text() or ""))
        elif suffix in {".txt", ".md"}:
            docs.append((path.name, None, path.read_text(encoding="utf-8", errors="ignore")))
        elif suffix == ".docx":
            import docx

            text = "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
            docs.append((path.name, None, text))
    return docs


# ---------- 2. Chunking ----------
def chunk_text(text: str, size: int = 800, overlap: int = 150) -> list[str]:
    """Chunk berbasis kalimat dengan overlap (karakter)."""
    text = re.sub(r"\s+", " ", text).strip()
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) > size:
            chunks.append(cur.strip())
            cur = cur[-overlap:] + " " + s
        else:
            cur = f"{cur} {s}" if cur else s
    if cur.strip():
        chunks.append(cur.strip())
    return chunks


def build_chunks(size: int = 800, overlap: int = 150) -> list[Chunk]:
    out = []
    for source, page, text in load_documents():
        for c in chunk_text(text, size, overlap):
            if len(c) > 40:
                out.append(Chunk(c, source, page))
    return out


# ---------- 3. Embedding + index ----------
_embedder = None


def get_embedder():
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer

        _embedder = SentenceTransformer(EMBED_MODEL)
    return _embedder


def embed(texts: list[str], prefix: str) -> np.ndarray:
    # e5 mewajibkan prefix "passage: " / "query: "
    vecs = get_embedder().encode(
        [prefix + t for t in texts], normalize_embeddings=True, show_progress_bar=False
    )
    return np.asarray(vecs, dtype="float32")


def get_collection(reset: bool = False):
    import chromadb

    client = chromadb.PersistentClient(path=str(INDEX_DIR))
    if reset:
        try:
            client.delete_collection(COLLECTION)
        except Exception:
            pass
    # cosine, karena embedding e5 dinormalisasi
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def build_index(size: int = 800, overlap: int = 150) -> int:
    chunks = build_chunks(size, overlap)
    if not chunks:
        raise RuntimeError(f"Tidak ada dokumen di {DATA_DIR}. Letakkan PDF/TXT/DOCX di sana.")
    col = get_collection(reset=True)
    B = 128
    for i in range(0, len(chunks), B):
        part = chunks[i : i + B]
        col.add(
            ids=[f"c{i + j}" for j in range(len(part))],
            embeddings=embed([c.text for c in part], "passage: ").tolist(),
            documents=[c.text for c in part],
            metadatas=[{"source": c.source, "page": c.page or 0} for c in part],
        )
    return len(chunks)


def load_index():
    col = get_collection()
    if col.count() == 0:
        raise FileNotFoundError("Indeks kosong")
    return col


# ---------- 4. Retrieval ----------
def retrieve(query: str, col, k: int = 4, source: str | None = None):
    res = col.query(
        query_embeddings=embed([query], "query: ").tolist(),
        n_results=k,
        where={"source": source} if source else None,
    )
    return [
        (Chunk(doc, meta["source"], meta["page"] or None), 1 - dist)  # skor = cosine similarity
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
    ]


# ---------- 5. Generasi ----------
def build_prompt(query: str, hits) -> str:
    ctx = "\n\n".join(
        f"[{i}] ({c.source}{', hal. ' + str(c.page) if c.page else ''})\n{c.text}"
        for i, (c, _) in enumerate(hits, 1)
    )
    return f"Konteks:\n{ctx}\n\nPertanyaan: {query}\n\nJawaban:"


def generate_events(query: str, hits, model: str = LLM_MODEL, temperature: float = 0.2,
                    think: bool | None = None):
    """Stream dari Ollama sebagai tuple (jenis, teks); jenis = "thinking" atau "content".

    think=None  -> ikuti default model; True/False -> paksa hidup/mati.
    """
    payload = {
        "model": model,
        "stream": True,
        "options": {"temperature": temperature},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_prompt(query, hits)},
        ],
    }
    if think is not None:
        payload["think"] = think
    with requests.post(f"{OLLAMA_URL}/api/chat", json=payload, stream=True, timeout=600) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            msg = json.loads(line).get("message", {})
            if msg.get("thinking"):
                yield "thinking", msg["thinking"]
            if msg.get("content"):
                yield "content", msg["content"]


def generate_stream(query: str, hits, model: str = LLM_MODEL, temperature: float = 0.2):
    """Hanya teks jawaban (tanpa proses berpikir)."""
    for kind, text in generate_events(query, hits, model, temperature):
        if kind == "content":
            yield text


def answer(query: str, k: int = 4) -> tuple[str, list]:
    hits = retrieve(query, load_index(), k)
    return "".join(generate_stream(query, hits)), hits


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "index":
        print(f"Terindeks {build_index()} chunk")
    else:
        q = " ".join(sys.argv[1:]) or input("Pertanyaan: ")
        a, hits = answer(q)
        print(a)
        for i, (c, s) in enumerate(hits, 1):
            print(f"  [{i}] {c.source} hal.{c.page} (skor {s:.3f})")
