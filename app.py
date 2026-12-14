"""Titik masuk UI: sidebar (merek, navigasi, riwayat percakapan) + halaman.
Jalankan dengan `streamlit run app.py`."""
import streamlit as st

import chat_store
from ui_common import inject_css

st.set_page_config(page_title="Tanya Pasal", layout="wide")
inject_css()

pages = [
    st.Page("views/chat.py", title="Tanya jawab", default=True),
    st.Page("views/settings.py", title="Pengaturan"),
    st.Page("views/evaluation.py", title="Evaluasi"),
]
nav = st.navigation(pages, position="hidden")  # navigasi dibuat manual di sidebar

st.session_state.setdefault("chat_id", None)  # None = percakapan baru (belum disimpan)

with st.sidebar:
    st.markdown(
        '<div class="brand">'
        '<div class="brand-emblem">⚖</div>'
        '<div class="brand-text"><div class="brand-name">Tanya Pasal</div>'
        '<div class="brand-sub">Asisten Peraturan Perundang-undangan</div></div>'
        '</div>', unsafe_allow_html=True)
    if st.button("Percakapan baru", key="new_chat", icon=":material/edit_square:",
                 width="stretch", type="primary"):
        st.session_state.chat_id = None
        st.switch_page("views/chat.py")

    st.markdown('<div class="side-label">Menu</div>', unsafe_allow_html=True)
    st.page_link("views/settings.py", label="Pengaturan", icon=":material/tune:")
    st.page_link("views/evaluation.py", label="Evaluasi", icon=":material/fact_check:")

    chats = chat_store.list_chats()
    st.markdown(f'<div class="side-label">{"Riwayat" if chats else "Belum ada riwayat"}</div>',
                unsafe_allow_html=True)
    for ch in chats:
        active = ch["id"] == st.session_state.chat_id
        if st.button(ch["title"], key=f"hist_{ch['id']}", width="stretch",
                     type="tertiary" if active else "secondary", disabled=active):
            st.session_state.chat_id = ch["id"]
            st.switch_page("views/chat.py")

    st.markdown('<div class="side-foot">Jawaban bersumber dari dokumen peraturan yang diindeks. '
                'Selalu periksa pasal aslinya.</div>', unsafe_allow_html=True)

nav.run()
