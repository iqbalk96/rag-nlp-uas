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
    st.markdown('<div class="brand">Tanya Pasal</div>', unsafe_allow_html=True)
    if st.button("Percakapan baru", width="stretch", type="primary"):
        st.session_state.chat_id = None
        st.switch_page("views/chat.py")
    st.page_link("views/settings.py", label="Pengaturan")
    st.page_link("views/evaluation.py", label="Evaluasi")

    chats = chat_store.list_chats()
    st.caption("Riwayat" if chats else "Belum ada riwayat")
    for ch in chats:
        active = ch["id"] == st.session_state.chat_id
        if st.button(ch["title"], key=f"hist_{ch['id']}", width="stretch",
                     type="primary" if active else "secondary", disabled=active):
            st.session_state.chat_id = ch["id"]
            st.switch_page("views/chat.py")

nav.run()
