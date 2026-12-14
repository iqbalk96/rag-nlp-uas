import json
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
FULL, RET = ROOT / "eval_results_full.json", ROOT / "eval_results.json"

st.title("Evaluasi")
path = FULL if FULL.exists() else RET
if not path.exists():
    st.info("Belum ada hasil evaluasi. Jalankan `python evaluate.py --generate`.")
    st.stop()

res = json.loads(path.read_text(encoding="utf-8"))
ret = res["retrieval"]
st.subheader("Retrieval")
cols = st.columns(4)
for col, kk in zip(cols, (1, 2, 4, 8)):
    col.metric(f"Hit-rate@{kk}", f"{ret[f'hit@{kk}']:.1%}", f"MRR {ret[f'mrr@{kk}']:.3f}", delta_color="off")
st.bar_chart({f"@{kk}": ret[f"hit@{kk}"] for kk in (1, 2, 4, 8)}, y_label="Hit-rate")
failed = [p["id"] for p in ret["per_item"] if p["rank"] is None]
st.caption(f"Soal yang gagal masuk top-8: {', '.join(failed) or '-'}")

if "generation" in res:
    g = res["generation"]
    st.subheader("Generasi")
    a, b = st.columns(2)
    a.metric("Akurasi jawaban", f"{g['answer_accuracy']:.1%}")
    if g.get("refusal_accuracy") is not None:
        b.metric("Menolak pertanyaan di luar dokumen", f"{g['refusal_accuracy']:.1%}")
    with st.expander("Detail jawaban per soal"):
        st.dataframe(g["details"], width="stretch")
st.caption(f"Sumber data: {path.name}")
