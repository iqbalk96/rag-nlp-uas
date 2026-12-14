import streamlit as st

import rag
from ui_common import cfg, list_sources

c = cfg()
sources = list_sources()

st.title("Pengaturan")
st.caption("Perubahan tersimpan otomatis dan langsung dipakai di halaman Tanya jawab.")

# ---------------------------------------------------------------- pencarian
st.subheader("Pencarian (retrieval)")
c["k"] = st.slider("Top-k konteks", 1, 8, c["k"],
                   help="Jumlah chunk yang dikirim ke LLM. Lebih besar = lebih lengkap tetapi lebih lambat.")
c["min_score"] = st.slider(
    "Ambang skor minimal", 0.0, 1.0, c["min_score"], 0.01,
    help="Jika skor chunk terbaik di bawah ambang, LLM tidak dipanggil. 0 = nonaktif. "
         "Skor model e5 cenderung rapat (sekitar 0,78 sampai 0,92), jadi ambang kecil saja sudah berpengaruh.")
options = ["(semua dokumen)"] + sources
if c["only"] not in options:
    c["only"] = options[0]
c["only"] = st.selectbox("Batasi pencarian ke dokumen", options, index=options.index(c["only"]))

# ----------------------------------------------------------------- generasi
st.subheader("Generasi jawaban (LLM)")
c["temperature"] = st.slider("Temperature", 0.0, 1.0, c["temperature"], 0.05,
                             help="Rendah = jawaban lebih konsisten dan setia pada konteks.")
c["show_think"] = st.toggle(
    "Tampilkan proses berpikir", value=c["show_think"],
    help="Menampilkan proses berpikir model secara langsung saat memuat. "
         "Jika dimatikan, mode thinking model juga dinonaktifkan sehingga jawaban lebih cepat.")

# ------------------------------------------------------------------ dokumen
st.subheader("Dokumen dan indeks")
st.caption(f"{len(sources)} file di folder `data/`")
with st.expander("Daftar dokumen"):
    st.write("\n".join(f"- {s}" for s in sources) or "Belum ada dokumen.")

uploads = st.file_uploader("Tambah dokumen (PDF, TXT, MD, DOCX)", accept_multiple_files=True,
                           type=["pdf", "txt", "md", "docx"])
left, right = st.columns(2)
c["chunk_size"] = left.slider("Ukuran chunk (karakter)", 300, 1500, c["chunk_size"], 50)
c["overlap"] = right.slider("Overlap (karakter)", 0, 400, c["overlap"], 10)
st.warning("Ukuran chunk dan overlap hanya berlaku setelah indeks dibangun ulang. Pembangunan ulang "
           "memproses SEMUA dokumen dan bisa memakan belasan menit di CPU.")

if st.button("Bangun ulang indeks", type="primary"):
    rag.DATA_DIR.mkdir(exist_ok=True)
    for f in uploads or []:
        (rag.DATA_DIR / f.name).write_bytes(f.getvalue())
    with st.spinner("Membangun indeks..."):
        try:
            n = rag.build_index(c["chunk_size"], c["overlap"])
            st.cache_resource.clear()
            st.success(f"Selesai: {n} chunk")
        except RuntimeError as e:
            st.error(str(e))

st.divider()
if st.button("Kembalikan ke pengaturan awal"):
    from ui_common import DEFAULTS
    st.session_state.cfg = dict(DEFAULTS)
    st.rerun()
