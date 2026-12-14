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


# Mendeteksi tema aktif dari warna teks aplikasi lalu menandai <html data-theme="light|dark">,
# sehingga variabel warna di style.css ikut berganti saat pengguna mengubah tema.
# Skrip yang sama menandai menu sidebar yang aktif (data-active="1").
# (st.context.theme tidak diperbarui saat tema diganti dari menu, lihat streamlit#11920.)
_THEME_WATCH = """<span class="theme-probe"></span><script>
(function () {
  if (window.__tpThemeWatch) return;
  window.__tpThemeWatch = true;
  const sync = () => {
    const app = document.querySelector('.stApp');
    if (!app) return;
    // Baca warna TEKS tema (tidak pernah ditimpa style.css). Jangan baca warna latar:
    // latar .stApp diwarnai oleh style.css sendiri sehingga deteksi bisa terkunci di mode lama.
    const m = getComputedStyle(app).color.match(/\\d+/g);
    if (!m) return;
    const lum = 0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2];
    const t = lum < 128 ? 'light' : 'dark';   // teks gelap = tema terang
    if (document.documentElement.dataset.theme !== t) document.documentElement.dataset.theme = t;
    // tandai menu sidebar untuk halaman yang sedang dibuka (Streamlit tidak memberi penanda)
    const here = location.pathname.replace(/\/+$/, '').split('/').pop();
    document.querySelectorAll('[data-testid="stPageLink-NavLink"]').forEach(a => {
      const on = (a.getAttribute('href') || '') === here ? '1' : '0';
      if (a.dataset.active !== on) a.dataset.active = on;
    });
  };
  sync();
  setInterval(sync, 400);
})();
</script>"""


def inject_css() -> None:
    css = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    st.html(_THEME_WATCH, unsafe_allow_javascript=True)


def greeting() -> str:
    h = datetime.now().hour
    return ("Selamat pagi" if 4 <= h < 11 else "Selamat siang" if h < 15
            else "Selamat sore" if h < 18 else "Selamat malam")
