"""Evaluasi kuantitatif RAG.

Metrik retrieval (dihitung tanpa LLM, cepat):
  - Hit-rate@k : proporsi pertanyaan yang chunk relevannya masuk top-k.
  - MRR@k      : rata-rata 1/peringkat chunk relevan pertama (0 jika tidak masuk top-k).
Sebuah chunk dianggap RELEVAN bila berasal dari file `source` yang benar DAN
memuat minimal satu `evidence` (frasa kunci, dicocokkan tanpa memperhatikan huruf
besar/kecil dan spasi). Pencocokan frasa dipakai karena nomor halaman di PDF hasil
OCR bisa bergeser, sedangkan frasa kunci lebih tahan terhadap itu.

Metrik generasi (opsional, `--generate`, lambat karena memanggil LLM):
  - Answer accuracy : jawaban LLM memuat semua `answer_keywords` (tanda | = salah satu alternatif).
  - Refusal accuracy: untuk pertanyaan di luar dokumen, model harus menolak menjawab.

Pemakaian:
  python evaluate.py                       # retrieval saja, k = 1,2,4,8
  python evaluate.py --generate            # + kualitas jawaban LLM
  python evaluate.py --out hasil.json
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import rag

QA_PATH = Path(__file__).parent / "eval_qa.json"
KS = (1, 2, 4, 8)
REFUSAL_PATTERNS = ("tidak ditemukan", "tidak ada", "tidak disebutkan", "tidak dapat")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def is_relevant(chunk: rag.Chunk, item: dict) -> bool:
    if chunk.source != item["source"]:
        return False
    text = norm(chunk.text)
    return any(norm(e) in text for e in item["evidence"])


def evaluate_retrieval(items: list[dict], col) -> dict:
    kmax = max(KS)
    ranks, per_item = [], []
    for it in items:
        hits = rag.retrieve(it["question"], col, kmax)
        rank = next((i for i, (c, _) in enumerate(hits, 1) if is_relevant(c, it)), None)
        ranks.append(rank)
        per_item.append({"id": it["id"], "rank": rank, "top1_score": round(hits[0][1], 3)})
    n = len(items)
    res = {}
    for k in KS:
        res[f"hit@{k}"] = sum(r is not None and r <= k for r in ranks) / n
        res[f"mrr@{k}"] = sum(1 / r for r in ranks if r is not None and r <= k) / n
    res["per_item"] = per_item
    return res


def evaluate_generation(items: list[dict], oos: list[dict], col, k: int = 4) -> dict:
    ok, details = 0, []
    for it in items:
        hits = rag.retrieve(it["question"], col, k)
        ans = "".join(rag.generate_stream(it["question"], hits))
        good = all(any(norm(alt) in norm(ans) for alt in kw.split("|")) for kw in it["answer_keywords"])
        ok += good
        details.append({"id": it["id"], "correct": good, "answer": ans.strip()[:300]})
    refused = 0
    for it in oos:
        hits = rag.retrieve(it["question"], col, k)
        ans = "".join(rag.generate_stream(it["question"], hits))
        good = any(p in norm(ans) for p in REFUSAL_PATTERNS)
        refused += good
        details.append({"id": it["id"], "refused": good, "answer": ans.strip()[:300]})
    return {
        "answer_accuracy": ok / len(items),
        "refusal_accuracy": refused / len(oos) if oos else None,
        "details": details,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--generate", action="store_true")
    ap.add_argument("--out", default="eval_results.json")
    args = ap.parse_args()

    data = json.loads(QA_PATH.read_text(encoding="utf-8"))
    items, oos = data["questions"], data.get("out_of_scope", [])
    col = rag.load_index()
    print(f"Pertanyaan: {len(items)} (+{len(oos)} di luar dokumen) | chunk di indeks: {col.count()}")

    t = time.time()
    ret = evaluate_retrieval(items, col)
    print(f"\n== Retrieval ({time.time() - t:.1f}s) ==")
    print(f"{'k':>3} {'Hit-rate':>9} {'MRR':>7}")
    for k in KS:
        print(f"{k:>3} {ret[f'hit@{k}']:>9.1%} {ret[f'mrr@{k}']:>7.3f}")
    missed = [p["id"] for p in ret["per_item"] if p["rank"] is None]
    print("Gagal masuk top-8:", missed or "-")

    out = {"retrieval": ret}
    if args.generate:
        t = time.time()
        gen = evaluate_generation(items, oos, col)
        print(f"\n== Generasi ({time.time() - t:.0f}s) ==")
        print(f"Answer accuracy : {gen['answer_accuracy']:.1%}")
        if gen["refusal_accuracy"] is not None:
            print(f"Refusal accuracy: {gen['refusal_accuracy']:.1%}")
        out["generation"] = gen

    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nTersimpan: {args.out}")


if __name__ == "__main__":
    main()
