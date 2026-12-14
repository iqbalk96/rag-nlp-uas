import streamlit as st

import chat_store
import rag
from ui_common import cfg, get_index, greeting, show_sources, stream_answer

c = cfg()

try:
    col = get_index()
except FileNotFoundError:
    col = None
    st.error("Indeks belum ada. Bangun indeks di halaman Pengaturan.")
    st.page_link("views/settings.py", label="Buka Pengaturan")

cid = st.session_state.get("chat_id")
messages = chat_store.get_messages(cid) if cid else []
scope = "semua dokumen" if c["only"].startswith("(") else c["only"]
q = None

if not messages:
    # ---- halaman kosong: sapaan + kolom input di tengah
    empty = st.empty()
    with empty.container():
        st.markdown(f'<div class="greet">{greeting()}<small>Tanyakan apa saja tentang peraturan '
                    f'dalam dokumen Anda.</small></div>', unsafe_allow_html=True)
        with st.form("ask", clear_on_submit=True, border=False):
            left, right = st.columns([8, 1.3], vertical_alignment="center")
            txt = left.text_input("Pertanyaan", placeholder="Tanyakan sesuatu tentang peraturan...",
                                  label_visibility="collapsed", disabled=col is None)
            sent = right.form_submit_button("Kirim", type="primary", width="stretch", disabled=col is None)
        n = f"{col.count()} chunk" if col is not None else "indeks belum ada"
        st.markdown(f'<div class="meta-row"><span>Cakupan: {scope}</span>'
                    f'<span>{n} · top-k {c["k"]}</span></div>', unsafe_allow_html=True)
    if sent and txt.strip():
        q = txt.strip()
        empty.empty()          # sembunyikan sapaan begitu pertanyaan dikirim
else:
    # ---- percakapan berjalan
    head, action = st.columns([6, 1.4], vertical_alignment="center")
    head.markdown(f"**{chat_store.get_title(cid)}**")
    if action.button("Hapus", width="stretch", help="Hapus percakapan ini"):
        chat_store.delete_chat(cid)
        st.session_state.chat_id = None
        st.rerun()
    for m in messages:
        with st.chat_message(m["role"]):
            if m.get("thinking"):
                with st.expander("Proses berpikir"):
                    st.markdown(m["thinking"])
            st.markdown(m["text"])
            if m.get("hits"):
                with st.expander("Sumber"):
                    show_sources([(rag.Chunk(h["text"], h["source"], h["page"]), h["score"])
                                  for h in m["hits"]])
    q = st.chat_input("Tanyakan sesuatu tentang peraturan...", disabled=col is None)

if q:
    if not st.session_state.get("chat_id"):
        st.session_state.chat_id = chat_store.new_chat(q)
    cid = st.session_state.chat_id
    chat_store.add_message(cid, "user", q)
    with st.chat_message("user"):
        st.markdown(q)

    src = None if c["only"].startswith("(") else c["only"]
    with st.chat_message("assistant"):
        with st.spinner("Mencari dokumen yang relevan..."):
            hits = rag.retrieve(q, col, c["k"], source=src)

        thinking = ""
        if not hits or hits[0][1] < c["min_score"]:
            text = (f"Informasi tidak ditemukan dalam dokumen "
                    f"(skor tertinggi {hits[0][1]:.2f} < ambang {c['min_score']:.2f})." if hits
                    else "Tidak ada dokumen yang cocok.")
            st.markdown(text)
        else:
            text, thinking = stream_answer(q, hits, c["temperature"], c["show_think"])
        with st.expander("Sumber", expanded=False):
            show_sources(hits)
    chat_store.add_message(cid, "assistant", text, hits, thinking)
    st.rerun()  # segarkan sidebar agar judul percakapan baru langsung muncul
