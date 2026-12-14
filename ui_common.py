"""Fungsi dan state yang dipakai bersama oleh semua halaman UI."""
import time
from datetime import datetime
from pathlib import Path

import streamlit as st

import rag

DEFAULTS = {
    "k": 4,               # jumlah chunk konteks
    "min_score": 0.0,     # ambang skor (0 = nonaktif)
    "only": "(semua dokumen)",
    "temperature": 0.2,
    "show_think": True,
    "chunk_size": 800,
    "overlap": 150,
}


def cfg() -> dict:
    """Pengaturan aktif. Disimpan di session_state agar bertahan antar halaman
    (widget yang tidak sedang tampil di halaman lain akan hilang nilainya)."""
    if "cfg" not in st.session_state:
        st.session_state.cfg = dict(DEFAULTS)
    return st.session_state.cfg


@st.cache_resource(show_spinner="Memuat indeks ChromaDB...")
def get_index():
    return rag.load_index()


def list_sources() -> list[str]:
    return sorted(p.name for p in rag.DATA_DIR.glob("**/*")
                  if p.suffix.lower() in {".pdf", ".txt", ".md", ".docx"})


def show_sources(hits):
    for i, (c, s) in enumerate(hits, 1):
        page = f" · hal. {c.page}" if c.page else ""
        st.markdown(f"**[{i}] {c.source}**{page} · skor `{s:.3f}`")
        st.caption(c.text[:600] + ("..." if len(c.text) > 600 else ""))


def stream_answer(q, hits, temperature, show_think) -> tuple[str, str]:
    """Tampilkan proses berpikir (langsung, saat model memuat) lalu jawaban akhir.
    Mengembalikan (jawaban, teks_berpikir)."""
    think_box = st.status("Model sedang memproses konteks...", expanded=True) if show_think else None
    think_area = think_box.empty() if think_box else None
    answer_area = st.empty()
    thinking, answer, t0 = "", "", time.time()
    for kind, piece in rag.generate_events(q, hits, temperature=temperature,
                                           think=None if show_think else False):
        if kind == "thinking":
            thinking += piece
            if think_area is not None:
                think_box.update(label="Model sedang berpikir...", state="running")
                think_area.markdown(thinking + " ▌")
        else:
            if think_box is not None and not answer:
                think_area.markdown(thinking or "_(tidak ada proses berpikir)_")
                think_box.update(label=f"Selesai berpikir ({time.time() - t0:.0f} dtk)",
                                 state="complete", expanded=False)
            answer += piece
            answer_area.markdown(answer + " ▌")
    answer_area.markdown(answer)
    if think_box is not None and not answer:
        think_box.update(label="Model tidak menghasilkan jawaban", state="error")
    return answer, thinking


def inject_css() -> None:
    css = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def greeting() -> str:
    h = datetime.now().hour
    return ("Selamat pagi" if 4 <= h < 11 else "Selamat siang" if h < 15
            else "Selamat sore" if h < 18 else "Selamat malam")
